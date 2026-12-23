"""Clinical tasks."""

from uuid import uuid4

from backend.clinical.records import (
    as_date,
    check,
    find,
    ref,
    require,
    string,
)
from backend.notifications.reminders import notify
from backend.scheduling.queue import empty_live


def task(tx, p, d, actor, now):
    kind = d.get("kind")
    require(
        kind
        in (
            "Report received",
            "Recall",
            "Reschedule",
            "Refill",
            "Correction",
            "New visit",
            "Shared history",
            "Cancel",
        ),
        "Choose a request type.",
    )
    if actor["role"] == "Patient":
        allowed = {
            "Scheduling": ("Reschedule", "New visit", "Cancel"),
            "Billing": ("Correction",),
        }
        require(
            kind
            in allowed.get(
                actor["scope"],
                (
                    "Reschedule",
                    "Refill",
                    "Correction",
                    "New visit",
                    "Shared history",
                    "Cancel",
                ),
            ),
            "Request unavailable.",
        )
    date = as_date(d.get("due", str(now.date())))
    require(date >= now.date(), "Use today or a future date.")
    item = dict(
        id=uuid4().hex,
        patient=p["id"],
        name=p["name"],
        kind=kind,
        text=string(d.get("text"), 2000),
        due=str(date),
        author=actor["id"],
        state="Open",
        at=now.isoformat(),
    )
    inbox = tx.get("inbox", {"items": []})
    inbox["items"].append(item)
    tx.put("inbox", inbox)
    sync_reminders(tx, inbox)
    if actor["role"] == "Patient":
        key = "requests-" + actor["id"]
        req = tx.get(key, {"items": []})
        req["items"].insert(0, item)
        tx.put(key, req)
    return item


def sync_reminders(tx, inbox):
    live = tx.get("live", empty_live())
    live["reminders"] = [x["due"] for x in inbox["items"] if x["state"] == "Open"]
    live["version"] += 1
    tx.put("live", live)


def resolve_task(tx, d, actor, now, review=False):
    inbox = tx.get("inbox", {"items": []})
    item = find(inbox["items"], ref(d.get("id")))
    check(
        review or item["kind"] != "Report received", "Review the report in the chart."
    )
    status = d.get("state")
    require(status in ("Acknowledged", "Closed"), "Choose a status.")
    item.update(
        state=status,
        reply=string(d.get("reply")),
        updated=now.isoformat(),
        by=actor["id"],
    )
    if status == "Closed":
        inbox["items"].remove(item)
    tx.put("inbox", inbox)
    sync_reminders(tx, inbox)
    tx.put("task-" + item["id"], item)
    key = "requests-" + item["author"]
    req = tx.get(key) if item["kind"] != "Report received" else None
    if req:
        find(req["items"], item["id"]).update(item)
        tx.put(key, req)
    if req:
        notify(tx, item["patient"], "update", now)
    return item["patient"]
