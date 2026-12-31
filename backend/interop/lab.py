"""External orders keep the clinic's existing verification, follow-up and release path."""

from datetime import datetime

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import as_date, check, integer, require, string
from backend.features import policy
from backend.interop import partners

WAIT = ("Queued", "Awaiting acknowledgement", "Transport interrupted")
RESULT_FIELDS = {
    "order",
    "test",
    "version",
    "replaces",
    "reason",
    "accession",
    "performed",
    "author",
    "urgent",
    "observations",
    "narrative",
}


def available(tx, r, now, actions):
    if r["destination"] != "External" or r["category"] != "Laboratory":
        return actions
    link = r.get("partnerLink")
    if not link:
        if (
            "request-file" in actions
            and policy.enabled(
                tx.get("live", {}), "diagnostics.order", now, r["facility"]
            )
            and partners.options(tx, r["facility"], "Lab")
        ):
            actions.append("partner-prepare")
        return actions
    if link.get("revoked"):
        return actions
    actions = [
        x
        for x in actions
        if x not in ("link-file", "request-file", "review-file", "cancel")
    ]
    actions.extend(["partner-revoke", "partner-renew"])
    if partners.active(tx, link, now):
        if r["partnerState"] in WAIT and policy.enabled(
            tx.get("live", {}), "diagnostics.order", now, r["facility"]
        ):
            actions.append("partner-send")
            if r["partnerState"] != "Transport interrupted":
                actions.append("partner-outage")
        if r.get("sentAt"):
            actions.append("partner-receive")
    return actions


def present(tx, r, result, actor, now):
    result.pop("dispatch", None)
    if "partner-prepare" in result["actions"]:
        result["labPartners"] = partners.options(tx, r["facility"], "Lab")
    if not r.get("partnerLink"):
        return
    if actor["role"] not in CLINICIANS:
        result.pop("partnerLink", None)
    elif (
        "partner-send" in result["actions"]
        and r["partnerState"] == "Awaiting acknowledgement"
    ):
        result["dispatch"] = r["dispatch"]


def change(tx, r, p, actor, now, action, d):
    from backend.operations.diagnostics import alert, proposed

    ts = now.isoformat()
    if action in (
        "partner-prepare",
        "partner-receive",
        "partner-send",
        "partner-renew",
    ):
        check(
            d.get("patient") == p["id"]
            and string(d.get("identity"), 6).upper() == p["id"][-6:].upper(),
            "Confirm the original chart code.",
        )
    if action == "partner-prepare":
        check(
            not any(
                x.get("order") == r["id"]
                and x["status"] in ("Requested", "Submitted", "Reviewed")
                for x in p.get("reports", [])
            ),
            "Resolve the existing upload request first.",
        )
        link = partners.consent(tx, r["facility"], p["id"], d, "Lab", now)
        due = as_date(d.get("expected"))
        require(
            str(now.date()) <= str(due) <= link["expires"],
            "Set the expected result within the permission period.",
        )
        r.update(
            partnerLink=link,
            partnerState="Queued",
            partnerDue=str(due),
            dispatch=dict(
                partners.envelope(link, "lab-order.v1"),
                test=r["name"],
                ordered=r["ordered"],
                priority=r["priority"],
            ),
        )
    elif action == "partner-send":
        r.update(
            partnerState="Awaiting acknowledgement",
            sentAt=ts,
            attempts=r.get("attempts", 0) + 1,
        )
    elif action == "partner-outage":
        r.update(
            partnerState="Transport interrupted", outage=string(d.get("reason"), 300)
        )
    elif action == "partner-renew":
        partners.renew(tx, r["partnerLink"], r["id"], d, actor, now)
        return "Permission renewed"
    elif action == "partner-revoke":
        r["partnerLink"].update(revoked=ts, reason=string(d.get("reason"), 300))
        r["partnerState"] = "Permission withdrawn"
        r.pop("partnerDue", None)
    else:
        link = r["partnerLink"]
        msg = partners.decode(d.get("payload"))
        ack = msg.get("schema") == "lab-ack.v1"
        partners.validate(
            msg,
            link,
            "lab-ack.v1" if ack else "lab-result.v1",
            {"order"} if ack else RESULT_FIELDS,
        )
        check(msg["order"] == r["dispatch"]["id"], "Reply belongs to another order.")
        if not partners.receive(tx, link, msg, r["id"], now):
            return "Duplicate ignored"
        if ack:
            check(not r.get("partnerAck"), "Already acknowledged.")
            r.update(partnerAck=msg["id"], partnerState="Awaiting result")
            return "Acknowledgement matched"
        check(r.get("partnerAck"), "Match the acknowledgement first.")
        check(
            r["status"] in ("External", "Final"),
            "Verify or return the current result first.",
        )
        require(
            msg["test"] == r["name"] and type(msg["urgent"]) is bool,
            "Check the ordered test and urgency.",
        )
        number = integer(msg["version"], 1000)
        check(
            number == len(r["versions"]) + 1
            and msg["replaces"] == r.get("partnerResult", ""),
            "Version gap or incorrect original reference.",
        )
        correction = string(msg["reason"], 500, number == 1)
        accession = partners.token(msg["accession"])
        check(
            r.get("partnerAccession", accession) == accession,
            "Specimen accession changed.",
        )
        try:
            performed = datetime.fromisoformat(string(msg["performed"], 45))
        except ValueError:
            require(False, "Expected an ISO timestamp with timezone.")
        require(
            performed.tzinfo
            and datetime.fromisoformat(r["ordered"]) <= performed <= now,
            "Check the test time and timezone.",
        )
        for item in (
            msg["observations"] if isinstance(msg["observations"], list) else []
        ):
            require(
                isinstance(item, dict)
                and set(item) <= {"name", "value", "unit", "reference"},
                "Unsupported observation field.",
            )
        preliminary = proposed(msg, actor, now)
        preliminary.update(
            authoredBy=string(msg["author"], 80),
            partner=link["name"],
            message=msg["id"],
            performed=performed.isoformat(),
            accession=accession,
            importedBy=actor["name"],
        )
        if number > 1:
            r["correction"] = correction
            preliminary["correction"] = correction
        r.pop("returned", None)
        r.update(
            status="Preliminary",
            partnerState="Awaiting independent verification",
            preliminary=preliminary,
        )
        tx.put("preliminary-" + r["id"] + "-" + str(r["revision"]), preliminary)
        if preliminary["urgent"]:
            r.update(urgent=True, review="Awaiting verification")
            alert(tx, r, now)
        return "Result staged"
    return r["partnerState"]


def verified(r, report, content):
    r.update(
        partnerState="Permission withdrawn"
        if r["partnerLink"].get("revoked")
        else "Verified",
        partnerResult=report["message"],
        partnerAccession=report["accession"],
    )
    r.pop("partnerDue", None)
    content.update(
        accession=report["accession"],
        partner=report["partner"],
        externalReference=report["message"],
        importedBy=report["importedBy"],
        importedAt=report["at"],
    )
