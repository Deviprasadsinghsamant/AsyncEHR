"""Match numbered downtime slips to charts without replaying clinical or billing events."""

import re
from datetime import datetime

from backend.auth.staff import digest
from backend.clinical.records import check, require, string
from backend.scheduling.queue import IST

from .identity import person

OPEN = "registration-outage-open"


def slip(data, now):
    key = string(data.get("reference"), 48).upper()
    require(
        re.fullmatch(r"[A-Z0-9][A-Z0-9/-]{2,47}", key),
        "Enter the full numbered paper reference.",
    )
    try:
        when = datetime.strptime(
            string(data.get("time"), 16), "%Y-%m-%dT%H:%M"
        ).replace(tzinfo=IST)
    except ValueError:
        require(False, "Enter the original time in IST.")
    require(when.year >= 1900, "Check the original date.")
    require(when <= now, "The original time must not be in the future.")
    return key, when.isoformat()


def save(tx, data, actor, now, pid, ticket=""):
    key, when = slip(data, now)
    address = "registration-outage-" + digest(key)
    previous = tx.get(address)
    check(
        not previous
        or (
            previous.get("state") == "Returned"
            and previous["by"] == actor["id"]
            and not ticket
            and (not previous.get("ticket") or previous["patient"] == pid)
        ),
        "Paper reference already recorded. Check the reconciliation list.",
    )
    if previous:
        ticket = previous["ticket"]
        check(
            not ticket or previous["time"] == when,
            "A queue slip must retain the original arrival time.",
        )
    p = person(tx, pid)
    check(not p.get("duplicateOf"), "Resolve the chart identity first.")
    opened = tx.get(OPEN, {})
    check(
        key in opened or len(opened) < 150, "Verify earlier slips before adding more."
    )
    note = string(data.get("note", ""), 180, bool(ticket))
    row = {
        "reference": key,
        "time": when,
        "patient": p["id"],
        "name": p["name"],
        "by": actor["id"],
        "operator": actor["name"],
        "at": now.isoformat(),
        "state": "Pending",
        "ticket": ticket,
        "note": note,
        "revision": (previous or {}).get("revision", 0) + 1,
    }
    opened[key] = row
    tx.put(OPEN, opened)
    tx.put(address, row)
    tx.put(address + "-" + str(row["revision"]), row)
    return {"reference": key, "time": when}


def review(tx, d, actor, now):
    key = string(d.get("reference"), 48)
    address = "registration-outage-" + digest(key)
    opened = tx.get(OPEN, {})
    row = opened.get(key)
    check(
        row and row["revision"] == d.get("revision"), "Slip changed. Reload the list."
    )
    check(row["state"] == "Pending", "Wait for the operator to resubmit the slip.")
    check(
        row["by"] != actor["id"], "A different staff member must verify this slip.", 403
    )
    decision = d.get("state")
    require(decision in ("Verified", "Returned"), "Select a decision.")
    require(
        string(d.get("identity"), 6).upper() == row["patient"][-6:].upper(),
        "Check the chart code against the paper record.",
    )
    row.update(
        checkedBy=actor["id"],
        checkedAt=now.isoformat(),
        state=decision,
        reason=string(d.get("reason"), 180),
        revision=row["revision"] + 1,
    )
    if decision == "Verified":
        del opened[key]
    tx.put(OPEN, opened)
    tx.put(address, row)
    tx.put(address + "-" + str(row["revision"]), row)
    return {"reference": key}
