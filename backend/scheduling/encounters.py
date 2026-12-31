"""Exclusive face-to-face occupancy and private encounter draft lifecycle."""

from backend.clinical.records import check, ref
from backend.facilities.directory import DIRECTORY_KEY
from backend.scheduling.roster import roster


def current(tx, actor):
    claim = tx.get("occupant-providerId-" + actor["id"], {})
    if not claim:
        return []
    return [
        t
        for t in tx.get("lane-" + claim["assignment"], {}).get("active", [])
        if t["id"] == claim["id"]
    ]


def choices(tx, actor, site):
    """The clinician's open and unfinished visits at one facility, to pick from."""
    rows = {
        t["id"]: t
        for t in [
            *current(tx, actor),
            *tx.get("unfinished-" + actor["id"], {}).values(),
        ]
        if t.get("facility", site) == site
    }
    return [dict(value=k, label=t["name"]) for k, t in rows.items()]


def owned(tx, actor, uid, now, patient=None):
    row = tx.get("encounter-" + ref(uid))
    check(
        row
        and row["owner"] == actor["id"]
        and (not patient or row["patient"] == patient),
        "Encounter unavailable.",
        403,
    )
    lane = roster(tx, now.date(), actor).get(row["assignment"])
    check(
        lane
        and lane["providerId"] == actor["id"]
        and lane["service"] == row["service"]
        and lane["state"] not in ("Unavailable", "Inactive"),
        "Assignment unavailable.",
        403,
    )
    return row


def store_note(tx, row):
    tx.put("encounter-" + row["id"], row)
    if row["status"] in ("Completed", "Left"):
        key = "unfinished-" + row["owner"]
        tasks = tx.get(key, {})
        if row.get("draft"):
            tasks[row["id"]] = {
                k: row[k]
                for k in (
                    "id",
                    "patient",
                    "name",
                    "day",
                    "dental",
                    "serviceName",
                    "assignment",
                )
            }
        else:
            tasks.pop(row["id"], None)
        tx.put(key, tasks)


def occupancy(tx, ticket, action, actor, now):
    uid = ticket["id"]
    if action == "start" and tx.get(DIRECTORY_KEY, {}).get("wardPilot"):
        check(
            not tx.get("unit-lock-theatre-" + actor["id"])
            and not tx.get("unit-lock-theatre-patient-" + ticket["patient"])
            and not tx.get("unit-lock-emergency-" + ticket["patient"]),
            "Emergency or operating theatre care in progress.",
        )
        check(
            not tx.get("admission-claim-" + ticket["patient"], {}).get("stay"),
            "Patient is currently admitted. Check the ward first.",
        )
    keys = [
        "occupant-" + k + "-" + ticket[k] for k in ("providerId", "room", "patient")
    ]
    keys.extend("occupant-room-" + uid for uid in ticket.get("equipment", []))
    tx.prefetch(keys + ["encounter-" + uid])
    for key in keys:
        claim = tx.get(key, {})
        if action == "start":
            check(not claim, "The clinician, patient or room is already in a visit.")
            tx.put(key, dict(id=uid, assignment=ticket["assignment"]))
        else:
            check(
                claim.get("id") == uid, "Visit assignment changed. Refresh the queue."
            )
            tx.put(key, {})
    row = tx.get("encounter-" + uid)
    if not row:
        check(action == "start", "Missing encounter.")
        from backend.clinical.forms import pin

        row = dict(ticket, owner=actor["id"], draft=None, revision=0)
        pin(tx, row)
        intake = tx.get("intake-" + uid)
        if intake:
            check(
                intake["patient"] == ticket["patient"],
                "Intake belongs to another patient.",
            )
            row["intake"] = uid
    check(row["owner"] == actor["id"], "Another clinician owns this encounter.", 403)
    row.update(status=ticket["status"], updated=now.isoformat())
    ticket["encounter"] = uid
    store_note(tx, row)
