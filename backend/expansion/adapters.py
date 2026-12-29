"""Strict local fixture envelopes. No network calls and no arbitrary chart writes."""

import json

from backend.clinical.intake import append
from backend.clinical.records import check, issue, record_key, uid
from backend.expansion.common import D, M, field, identify, staff, stay, unique
from backend.wards import admissions, care, directory
from backend.wards.medicines import point


def decode(tx, c, d, kind, keys):
    try:
        packet = json.loads(field(d, "payload", 6000))
    except (ValueError, RecursionError):
        check(False, "Invalid JSON.", 422)
    check(
        isinstance(packet, dict)
        and set(packet) == {"schema", "id", "patient", *keys}
        and packet["schema"] == kind
        and packet["patient"] == c["patient"],
        "Check the schema, patient ID and message fields.",
        422,
    )
    unique(tx, kind, field(packet, "id", 100), c["id"])
    return packet


def device(tx, c, a, d, u, now, settings):
    if a == "reject":
        c.update(status="Rejected", reason=field(d, "reason"))
        return
    r = stay(tx, c, u, now)
    if a == "create":
        msg = decode(
            tx, c, d, "observation.v1", ("device", "code", "unit", "value", "observed")
        )
        observed = point(msg["observed"], now).isoformat()
        check(
            observed >= r["admitted"]
            and field(msg, "device", 60) == settings.get("resource", "DEMO-MONITOR"),
            "Use a reading from this stay and the registered device.",
        )
        msg["observed"] = observed
        append({"values": []}, [msg], u, now)
        c.update(title=msg["code"], reading=msg, status="Staged", ward=r["ward"])
        return
    identify(c, d)
    check(c["ward"] == r["ward"], "Reject this reading and review the new location.")
    row = care.chart(tx, r, u, c["reading"], "observe", now)
    r["stage"] = "Review plan" if r.get("plan") else r.get("stage", "Admitted")
    ad = admissions.record(tx, r, u, "device-reading", now, dict(row, source=c["id"]))
    w = directory.ward(tx, r["ward"])
    w["queue"][ad["id"]] = admissions.snapshot(r, tx.get(record_key(r["patient"])))
    directory.save(tx, w, now)
    c.update(status="Filed", entry=row["id"])


def exchange(tx, c, a, d, u, now, settings):
    p = tx.get(record_key(c["patient"]))
    if a == "create":
        c.update(
            title=field(d, "partner", 100),
            authority=field(d, "authority"),
            status="Authorised",
        )
    elif a == "import":
        msg = decode(tx, c, d, "summary.v1", ("source", "summary"))
        check(
            field(msg, "source", 100) == c["title"],
            "The source differs from the authorised partner.",
        )
        c.update(
            status="Staged",
            external=field(msg, "id", 100),
            source=field(msg, "source", 100),
            summary=field(msg, "summary", 1500),
        )
    elif a == "file":
        identify(c, d)
        meta = issue(
            tx,
            p,
            "Imported summary",
            dict(
                source=c["source"],
                reference=c["external"],
                summary=c["summary"],
                review=field(d, "review"),
            ),
            u,
            now,
        )
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
        c.update(status="Filed", document=meta["id"])
    elif a == "export":
        identify(c, d)
        c.update(
            status="Prepared",
            packet=dict(
                schema="summary.v1",
                id=uid(),
                patient=c["patient"],
                source=settings.get("resource", "Riverside demo"),
                summary=field(d, "summary", 1500),
            ),
        )
    elif a == "ack":
        check(
            field(d, "reference", 100) == c["packet"]["id"],
            "Acknowledgement ID does not match.",
        )
        c.update(status="Acknowledged", received=field(d, "received"))
    else:
        c.update(status="Revoked", reason=field(d, "reason"))


def network(tx, c, a, d, u, now, config):
    if a in ("create", "redirect"):
        recipient = d.get("receiver")
        check(
            isinstance(recipient, str) and recipient != u["id"],
            "Choose another clinician.",
        )
        role = config["modules"]["network"]["grants"].get(recipient)
        check(role in (D, M), "Choose an authorised clinician.")
        receiver = staff(tx, config, "network", recipient, role)
    if a == "create":
        c.update(
            title=field(d, "partner", 100),
            owner=u["id"],
            receiver=receiver,
            authority=field(d, "authority"),
            request=field(d, "request"),
            status="Requested",
        )
        due = point(d.get("due"), now)
        check(due > now, "Choose a future deadline.")
        c["due"] = due.isoformat()
    elif a == "accept":
        c.update(status="Accepted", accepted=now.isoformat())
    elif a == "decline":
        c.update(status="Declined", decline=field(d, "reason"))
    elif a == "return":
        c.update(status="Returned", report=field(d, "report", 1500))
    elif a == "redirect":
        c.update(
            title=field(d, "partner", 100),
            receiver=receiver,
            authority=field(d, "authority"),
            status="Requested",
        )
    elif a == "cancel":
        c.update(status="Cancelled", reason=field(d, "reason"))
    else:
        identify(c, d)
        p = tx.get(record_key(c["patient"]))
        meta = issue(
            tx,
            p,
            "Referral outcome",
            dict(
                partner=c["title"],
                request=c["request"],
                report=c.get("report", c.get("decline")),
                review=field(d, "review"),
            ),
            u,
            now,
        )
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
        c.update(status="Closed", document=meta["id"], review=d["review"])
