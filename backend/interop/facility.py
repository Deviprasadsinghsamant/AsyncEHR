"""Two-way exchange of one reviewed summary and its amendments per permission."""

from backend.clinical.records import (
    check,
    find,
    integer,
    issue,
    record_key,
    require,
    string,
)
from backend.expansion.common import identify
from backend.features import policy
from backend.interop import partners

STEPS = {
    "Authorised": ["import", "export"],
    "Prepared": ["ack", "outage"],
    "Interrupted": ["retry"],
    "Staged": ["file", "reject"],
    "Filed": ["import"],
    "Acknowledged": ["amend"],
}


def menu(c):
    if c["status"] == "Revoked":
        return []
    return [*STEPS.get(c["status"], []), "renew-permission", "revoke"]


def present(tx, c, view, actions, now):
    if c["status"] == "Revoked" or not partners.active(tx, c["link"], now):
        view["unavailable"] = True
        actions = [a for a in actions if a in ("revoke", "renew-permission")]
    if not policy.enabled(
        tx.get("live", {}), "hospital.exchange", now, c["link"]["site"]
    ):
        view["unavailable"] = True
        actions = [
            a for a in actions if a not in ("import", "export", "amend", "retry")
        ]
    if view.get("unavailable") or c["status"] not in ("Prepared", "Filed"):
        view.pop("packet", None)
    return actions


def apply(tx, c, a, d, u, now, site):
    if a == "create":
        link = partners.consent(tx, site, c["patient"], d, "Facility", now)
        c.update(link=link, title=link["name"], status="Authorised", sequence=0)
        return
    link = c["link"]
    check(link["site"] == site, "Exchange belongs to a different facility.", 403)
    if a == "renew-permission":
        identify(c, d)
        partners.renew(tx, link, c["id"], d, u, now)
        return
    if a == "revoke":
        c.update(status="Revoked", reason=string(d.get("reason"), 500))
        link["revoked"] = now.isoformat()
        return
    check(
        partners.active(tx, link, now),
        "Permission has expired or this partner is paused.",
        403,
    )
    if a in ("export", "amend", "import", "file", "retry"):
        identify(c, d)
    if a in ("export", "amend"):
        packet = dict(
            partners.envelope(link, "summary.v2"),
            version=c["sequence"] + 1,
            summary=string(d.get("summary"), 1500),
            replaces=c.get("last", ""),
            reason=string(d.get("reason"), 300) if a == "amend" else "",
        )
        c.update(packet=packet, attempts=1, status="Prepared")
    elif a == "outage":
        c.update(outage=string(d.get("reason"), 300), status="Interrupted")
    elif a == "retry":
        c.update(status="Prepared", attempts=c["attempts"] + 1)
    elif a == "ack":
        msg = partners.decode(d.get("payload"))
        partners.validate(msg, link, "summary-ack.v2", {"reference"})
        check(
            msg["reference"] == c["packet"]["id"],
            "Acknowledgement does not match this summary.",
        )
        check(
            partners.receive(tx, link, msg, c["id"], now),
            "Acknowledgement already recorded.",
        )
        c.update(
            status="Acknowledged",
            last=msg["reference"],
            received=msg["id"],
            sequence=c["sequence"] + 1,
        )
    elif a == "import":
        msg = partners.decode(d.get("payload"))
        partners.validate(
            msg, link, "summary.v2", {"version", "replaces", "summary", "reason"}
        )
        check(
            partners.receive(tx, link, msg, c["id"], now),
            "Already received. Check the previous decision.",
        )
        number = integer(msg["version"], 1000)
        check(
            number == c["sequence"] + 1 and msg["replaces"] == c.get("last", ""),
            "Incorrect original reference or revision gap.",
        )
        c.update(
            status="Staged",
            external=msg["id"],
            summary=string(msg["summary"], 1500),
            amendment=string(msg["reason"], 300, number == 1),
        )
    elif a == "reject":
        c.update(
            status="Filed" if c["sequence"] else "Authorised",
            rejection=string(d.get("reason"), 300),
        )
        for field in ("external", "summary", "amendment"):
            c.pop(field, None)
    elif a == "file":
        p = tx.get(record_key(c["patient"]))
        content = {
            "source": link["name"],
            "reference": c["external"],
            "summary": c["summary"],
            "review": string(d.get("review"), 500),
            "version": c["sequence"] + 1,
        }
        if c.get("document"):
            previous = find(p["timeline"], c["document"])
            previous.update(status="Superseded", released=False)
            content.update(supersedes=previous["id"], reason=c["amendment"])
        meta = issue(tx, p, "Imported summary", content, u, now)
        if c.get("document"):
            previous["correction"] = meta["id"]
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
        c.update(
            status="Filed",
            document=meta["id"],
            last=c["external"],
            sequence=c["sequence"] + 1,
            packet=dict(
                partners.envelope(link, "summary-ack.v2"), reference=c["external"]
            ),
        )
    else:
        require(False, "Invalid exchange step.")
