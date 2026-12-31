"""Approved counterparties, pseudonymous links, consent and delivery receipts."""

import json
import re

from backend.auth.staff import digest
from backend.clinical.records import as_date, check, require, string, uid
from backend.infrastructure.tenants import OWNERS, key


def token(raw):
    value = string(raw, 64)
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}", value),
        "Use a code of 2–64 letters, digits, dots, dashes or underscores.",
    )
    return value


def manage(tx, actor, d, now):
    from backend.admin.pilot import location

    code, _, sites = location(tx, d)
    site = d.get("facility")
    check(
        site in [s["id"] for s in sites] and site != "clinic",
        "Choose an active facility.",
        403,
    )
    address = key(code, "partners-" + site)
    registry = tx.get(address, {"revision": 0, "items": {}})
    if d["action"] == "partners-list":
        return registry
    check(
        registry["revision"] == d.get("revision"),
        "Partner settings changed. Reload first.",
    )
    partner = token(d.get("partner")).upper()
    reason = token(d.get("evidence"))
    record = registry["items"].get(partner)
    if d["action"] == "partners-add":
        require(
            d.get("kind") in ("Lab", "Facility") and d.get("confirmed") is True,
            "Confirm the agreed partner and file route.",
        )
        check(
            not record and len(registry["items"]) < 40,
            "Duplicate partner or directory full.",
        )
        local = token(d.get("local")).upper()
        require(local != partner, "Use different sender and partner codes.")
        check(
            all(v["local"] == local for v in registry["items"].values()),
            "Use this facility’s existing sender code.",
        )
        record = {
            "kind": d["kind"],
            "local": local,
            "partner": partner,
            "name": string(d.get("name"), 80),
            "active": True,
        }
    else:
        require(
            d["action"] == "partners-status"
            and record
            and type(d.get("active")) is bool,
            "Choose a valid partner.",
        )
        record["active"] = d["active"]
    record.update(evidence=reason, at=now.isoformat())
    registry["items"][partner] = record
    registry["revision"] += 1
    tx.put(address, registry)
    tx.put(
        key(OWNERS, "partner-change-" + uid()),
        dict(
            record,
            facility=site,
            clinic=code,
            actor=actor["id"],
            revision=registry["revision"],
        ),
    )
    return registry


def options(tx, site, kind):
    return [
        {"value": k, "label": v["name"] + " · " + k}
        for k, v in tx.get("partners-" + site, {}).get("items", {}).items()
        if v["active"] and v["kind"] == kind
    ]


def active(tx, link, now):
    return (
        not link.get("revoked")
        and str(now.date()) <= link["expires"]
        and tx.get("partners-" + link["site"], {})
        .get("items", {})
        .get(link["partner"], {})
        .get("active", False)
    )


def consent(tx, site, pid, d, kind, now):
    partner = token(d.get("partner"))
    row = tx.get("partners-" + site, {}).get("items", {}).get(partner)
    check(
        row and row["active"] and row["kind"] == kind,
        "Choose an approved partner.",
        403,
    )
    expires = as_date(d.get("expires"))
    require(expires >= now.date(), "Permission already expired.")
    subject = token(d.get("subject"))
    require(
        subject != pid and not re.fullmatch(r"(?:91)?[6-9][0-9]{9}", subject),
        "Use the agreed patient alias, separate from phone and chart number.",
    )
    # Both endpoints must agree on this subject before exchanging clinical data.
    address = "partner-match-" + digest(json.dumps([site, partner, subject.casefold()]))
    prior = tx.get(address)
    check(
        not prior or prior["patient"] == pid,
        "Partner alias is already linked to another chart. Reconcile identity first.",
    )
    if not prior:
        tx.put(address, {"patient": pid, "at": now.isoformat()})
    return {
        "site": site,
        "local": row["local"],
        "partner": partner,
        "name": row["name"],
        "subject": subject,
        "expires": str(expires),
        "permission": token(d.get("authority")),
        "at": now.isoformat(),
    }


def renew(tx, link, case, d, actor, now):
    require(not link.get("revoked"), "Revoked permission cannot be renewed.")
    record = (
        tx.get("partners-" + link["site"], {}).get("items", {}).get(link["partner"], {})
    )
    check(record.get("active"), "Partner paused.", 403)
    expires = as_date(d.get("expires"))
    permission = token(d.get("authority"))
    require(
        expires >= now.date()
        and str(expires) > link["expires"]
        and permission != link["permission"],
        "Provide a new permission reference and later expiry.",
    )
    tx.put(
        "partner-renewal-" + uid(),
        {
            "case": case,
            "actor": actor["id"],
            "before": dict(link),
            "at": now.isoformat(),
            "permission": permission,
            "expires": str(expires),
        },
    )
    link.update(permission=permission, expires=str(expires), at=now.isoformat())


def decode(raw):
    def strict(pairs):
        require(len(dict(pairs)) == len(pairs), "Duplicate JSON key.")
        return dict(pairs)

    try:
        msg = json.loads(string(raw, 12000), object_pairs_hook=strict)
    except (ValueError, RecursionError):
        require(False, "Choose a valid JSON packet.")
    require(isinstance(msg, dict), "Expected an object.")
    return msg


def validate(msg, link, schema, fields):
    require(
        set(msg) == {"schema", "id", "from", "to", "subject", *fields}
        and msg["schema"] == schema,
        "Check schema and fields.",
    )
    token(msg["id"])
    check(
        msg["from"] == link["partner"]
        and msg["to"] == link["local"]
        and msg["subject"] == link["subject"],
        "Sender, destination or patient alias mismatch. No message applied.",
    )


def receive(tx, link, msg, case, now):
    address = "partner-message-" + digest(
        json.dumps([link["site"], link["partner"], msg["id"]])
    )
    content = digest(json.dumps(msg, sort_keys=True))
    prior = tx.get(address)
    if prior:
        check(
            prior["case"] == case and prior["digest"] == content,
            "Message ID already used for different content or case.",
        )
        return False
    tx.put(address, {"case": case, "digest": content, "at": now.isoformat()})
    return True


def envelope(link, schema):
    return {
        "schema": schema,
        "id": uid(),
        "from": link["local"],
        "to": link["partner"],
        "subject": link["subject"],
    }
