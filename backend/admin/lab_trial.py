"""Isolated, synthetic lab exchange. No chart, order, clinical result or network access."""

from copy import deepcopy

from backend.clinical.records import check, require, uid
from backend.infrastructure.tenants import OWNERS, key

STEPS = (
    "Mismatch rejected",
    "Acknowledged",
    "Result staged",
    "Duplicate ignored",
    "Amendment staged",
    "Outage recovered",
)


def packet(row):
    return {
        "schema": "pilot-lab.v1",
        "partner": row["partner"],
        "order": "DEMO-" + row["id"],
        "subject": "FICTIONAL-01",
        "test": "DEMO-TEST",
    }


def samples(row):
    base = packet(row)
    ack = dict(base, message="ACK-01", type="ack")
    result = dict(
        base, message="RESULT-01", type="result", value="SAMPLE-A", revision=1
    )
    return [
        dict(ack, subject="FICTIONAL-02"),
        ack,
        result,
        result,
        dict(
            base,
            message="RESULT-02",
            type="amend",
            value="SAMPLE-B",
            revision=2,
            replaces="RESULT-01",
        ),
    ]


def receive(row, msg):
    require(isinstance(msg, dict), "Use a synthetic JSON message.")
    base = packet(row)
    require(
        msg.get("schema") == base["schema"] and msg.get("partner") == base["partner"],
        "Check the schema and partner.",
    )
    if msg.get("subject") != base["subject"] or msg.get("order") != base["order"]:
        require(
            msg.get("subject") and msg.get("order"), "Missing synthetic identifiers."
        )
        return STEPS[0]
    matches = samples(row)
    require(
        msg in matches[1:] and ("revision" not in msg or type(msg["revision"]) is int),
        "Unsupported message or conflicting payload. Use the agreed synthetic values.",
    )
    if msg["message"] in row["received"]:
        return STEPS[3]
    if msg["type"] == "result":
        check("ACK-01" in row["received"], "Acknowledge the order first.")
    if msg["type"] == "amend":
        check("RESULT-01" in row["received"], "The original result has not arrived.")
    row["received"].append(msg["message"])
    return {"ack": STEPS[1], "result": STEPS[2], "amend": STEPS[4]}[msg["type"]]


def view(row):
    if not row:
        return {"revision": 0}
    return dict(
        row,
        packet=packet(row),
        samples=samples(row),
        missing=[s for s in STEPS if s not in row["checks"]],
    )


def run(tx, actor, d, now, code, site):
    from backend.admin.pilot import reference

    action = d["action"].removeprefix("pilot-lab-")
    address = key(OWNERS, "pilot-lab-" + code + "-" + site)
    old = tx.get(address, {"revision": 0})
    if action == "read":
        return view(old if old["revision"] else None)
    check(d.get("revision") == old["revision"], "The rehearsal changed. Reload first.")
    if action == "begin":
        check(
            not old["revision"] or old["state"] in ("Closed", "Abandoned"),
            "Finish or abandon the previous run.",
        )
        row = {
            "id": uid(),
            "partner": reference(d.get("partner")),
            "state": "Ready",
            "received": [],
            "checks": [],
            "events": [],
            "attempts": 0,
        }
        result = "Synthetic order prepared"
    else:
        check(
            old["revision"] and old["state"] not in ("Closed", "Abandoned"),
            "Start a new rehearsal.",
        )
        row = deepcopy(old)
        if action == "abandon":
            row["state"] = "Abandoned"
            result = "Abandoned"
        elif action == "outage":
            check(row["state"] == "Ready", "Queue the order before sending.")
            row["state"] = "Queued"
            result = "Transport unavailable"
        elif action == "send":
            check(
                row["state"] in ("Ready", "Queued", "Sent"),
                "The order has already been acknowledged.",
            )
            row["attempts"] += 1
            result = (
                STEPS[5]
                if row["state"] == "Queued"
                else "Retry"
                if row["attempts"] > 1
                else "Prepared for transport"
            )
            row["state"] = "Sent"
        elif action == "receive":
            check(
                row["state"]
                in ("Sent", "Acknowledged", "Result staged", "Amendment staged"),
                "Release the queued order first.",
            )
            result = receive(row, d.get("message"))
            if result in (STEPS[1], STEPS[2], STEPS[4]):
                row["state"] = result
        elif action == "close":
            check(
                set(STEPS) <= set(row["checks"]),
                "Complete all reconciliation steps first.",
            )
            require(
                d.get("reviewed") is True,
                "Review the original and amended result together.",
            )
            row["state"] = "Closed"
            row["partnerReference"] = (
                reference(d["evidence"]) if d.get("evidence") else ""
            )
            result = (
                "Partner evidence recorded"
                if row["partnerReference"]
                else "Local rehearsal complete"
            )
        else:
            require(False, "Unknown rehearsal action.")
    if result in STEPS and result not in row["checks"]:
        row["checks"].append(result)
    row["revision"] = old["revision"] + 1
    at = now.isoformat()
    row["events"] = [{"at": at, "result": result}, *row["events"][:11]]
    tx.put(address, row)
    tx.put(
        key(OWNERS, "pilot-lab-log-" + row["id"] + "-" + str(row["revision"])),
        {
            "at": at,
            "actor": actor["id"],
            "clinic": code,
            "facility": site,
            "result": result,
            "action": action,
        },
    )
    if row["state"] in ("Closed", "Abandoned"):
        tx.put(
            key(OWNERS, "pilot-lab-run-" + row["id"]),
            dict(row, clinic=code, facility=site),
        )
    return view(row)
