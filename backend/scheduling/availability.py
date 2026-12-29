"""Explicitly opened slots for a single shared chair. Times are IST."""

from datetime import timedelta

from backend.clinical.records import as_date, check, integer, require, string
from backend.scheduling.queue import (
    Command,
    day_key,
    empty_day,
    empty_live,
    execute,
    minutes,
)


def date_for(value, now):
    day = as_date(value)
    require(
        now.date() <= day <= now.date() + timedelta(days=365),
        "Use a date within the next year.",
    )
    return day


def free(record, day, now):
    occupied = [
        (minutes(a["time"]), a["duration"])
        for a in record["appointments"]
        if a["status"] != "Cancelled"
    ]
    slots = []
    for slot in record.get("online", []):
        start = minutes(slot["time"])
        if day == now.date() and start <= now.hour * 60 + now.minute:
            continue
        if all(
            start + slot["duration"] <= other or other + length <= start
            for other, length in occupied
        ):
            slots.append(slot)
    return slots


def availability(tx, data, actor, now):
    day = date_for(data.get("day"), now)
    if tx.get("live", {}).get("outpatientV2"):
        from backend.scheduling import calendar

        return calendar.slots(tx, day, actor, now)
    record = tx.get(day_key(day), empty_day())
    result = {"day": str(day), "slots": free(record, day, now)}
    if actor["role"] == "Patient":
        check(actor["scope"] == "Patient", "Patient account required.", 403)
    else:
        result.update(
            published=record.get("online", []), revision=record.get("publication", 0)
        )
    return result


def publish(tx, data, actor, now):
    day = date_for(data.get("day"), now)
    live = tx.get("live", {})
    if live.get("outpatientV2"):
        from backend.scheduling import calendar

        check(not live.get("pausedCare"), "Outpatient changes paused.")
        return calendar.publish(tx, day, data, actor, now)
    record = tx.get(day_key(day), empty_day())
    revision = record.get("publication", 0)
    check(
        data.get("revision") == revision,
        "Availability has changed. Refresh and try again.",
    )
    slots = record.get("online", [])
    if data.get("withdraw"):
        at = string(data["withdraw"], 5)
        check(any(s["time"] == at for s in slots), "Slot is no longer published.")
        slots = [s for s in slots if s["time"] != at]
    else:
        dentist = string(data.get("dentist"), 80)
        duration = integer(data.get("duration"), 90)
        require(duration in (15, 30, 45, 60, 90), "Choose a visit length.")
        start = minutes(string(data.get("time"), 5))
        end = minutes(string(data.get("end"), 5))
        require(
            start < end and (end - start) % duration == 0,
            "Use a complete block of visits on one day.",
        )
        require(
            day != now.date() or start > now.hour * 60 + now.minute,
            "Choose a future time.",
        )
        for t in range(start, end, duration):
            check(
                all(
                    t + duration <= minutes(s["time"])
                    or minutes(s["time"]) + s["duration"] <= t
                    for s in slots
                ),
                "Overlaps another published slot.",
            )
            slots.append(
                {
                    "time": f"{t // 60:02}:{t % 60:02}",
                    "duration": duration,
                    "dentist": dentist,
                }
            )
    record.update(
        online=sorted(slots, key=lambda s: s["time"]), publication=revision + 1
    )
    tx.put(day_key(day), record)
    return {}


def reserve(tx, p, cmd, actor, now):
    check(actor["scope"] == "Patient", "Use the patient's own account.", 403)
    day = date_for(cmd.data.get("day"), now)
    live = tx.get("live", {})
    if live.get("outpatientV2"):
        from backend.admin.subscription import check_intake
        from backend.notifications.reminders import notify
        from backend.scheduling import calendar

        check(not live.get("pausedCare"), "Outpatient changes paused.")
        check_intake(live, now.date())
        a = calendar.reserve(tx, p, cmd, actor, day, now)
        notify(tx, "staff-" + a["providerId"], "incoming", now)
        return a["id"]
    schedule = tx.get(day_key(day), empty_day())
    slot = next(
        (s for s in free(schedule, day, now) if s["time"] == cmd.data.get("time")), None
    )
    check(
        slot
        and slot["dentist"] == cmd.data.get("dentist")
        and slot["duration"] == cmd.data.get("duration"),
        "That time is no longer available. Refresh the schedule.",
    )
    check(
        not any(
            a["day"] == str(day) and a["status"] in ("Scheduled", "Checked in")
            for a in p["appointments"].values()
        ),
        "You have a visit that day. Request a change instead.",
    )
    live = tx.get("live", empty_live())
    booking = Command(
        action="book",
        request_id=cmd.request_id,
        version=live["version"],
        day=day,
        time=slot["time"],
        duration=slot["duration"],
        name=p["name"],
        phone=p["phone"],
        visit="Consultation",
    )
    receipt = execute(tx.get, tx.put, booking, actor, now, patient=p["id"])
    appointment = next(
        a for a in schedule["appointments"] if a["id"] == receipt["record"]
    )
    appointment["dentist"] = slot["dentist"]
    p["appointments"][appointment["id"]]["dentist"] = slot["dentist"]
    return receipt["record"]
