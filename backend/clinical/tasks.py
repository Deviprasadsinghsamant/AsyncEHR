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
            "Billing correction",
            "New visit",
            "Shared history",
            "Cancel",
        ),
        "Choose a request type.",
    )
    if actor["role"] == "Patient":
        allowed = {
            "Scheduling": ("Reschedule", "New visit", "Cancel"),
            "Billing": ("Correction", "Billing correction"),
        }
        require(
            kind
            in allowed.get(
                actor["scope"],
                (
                    "Reschedule",
                    "Refill",
                    "Correction",
                    "Billing correction",
                    "New visit",
                    "Shared history",
                    "Cancel",
                ),
            ),
            "Request unavailable.",
        )
    if actor.get("scope") == "Billing":
        kind = "Billing correction"
    date = (
        now.date()
        if actor["role"] == "Patient"
        else as_date(d.get("due", str(now.date())))
    )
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
    from backend.actions.routing import route

    managed = route(tx, item, d, actor, now)
    inbox = tx.get("inbox", {})
    inbox.setdefault("items", []).append(item)
    tx.put("inbox", inbox)
    sync_reminders(tx, inbox)
    if actor["role"] == "Patient":
        if not managed:
            notify(tx, "doctor", "incoming", now)
        key = "requests-" + actor["id"]
        req = tx.get(key, {"items": []})
        req["items"].insert(0, public_request(item))
        tx.put(key, req)
    return item


def sync_reminders(tx, inbox):
    live = tx.get("live", empty_live())
    live["reminders"] = [x["due"] for x in inbox["items"] if x["state"] == "Open"]
    live["version"] += 1
    tx.put("live", live)


def public_request(item):
    return {
        k: item[k]
        for k in ("id", "kind", "text", "due", "state", "at", "updated", "reply")
        if k in item
    }


def resolve_task(tx, d, actor, now, review=False, routed=False):
    inbox = tx.get("inbox", {"items": []})
    item = find(inbox["items"], ref(d.get("id")))
    check(
        routed or review or not tx.get("live", {}).get("outpatientV2"),
        "Open Pending actions to handle this request.",
        403,
    )
    check(
        review or item["kind"] != "Report received", "Review the report in the chart."
    )
    status = d.get("state")
    require(status in ("Acknowledged", "Closed"), "Choose a status.")
    item.update(
        state=status,
        reply=string(d.get("reply"), 500),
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
        find(req["items"], item["id"]).update(public_request(item))
        tx.put(key, req)
    if req:
        notify(tx, item["patient"], "update", now)
    return item["patient"]
