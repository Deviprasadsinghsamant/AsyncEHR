"""Scan rooms, machines and lab counters with a daily limit.

One day document per room holds its bookings, keyed by order. A small load document
holds only the counts, so full days are skipped without reading them.
"""

import re
from datetime import datetime, timedelta

from backend.auth.staff import digest
from backend.clinical.records import (
    as_date,
    check,
    record_key,
    ref,
    require,
    string,
    uid,
)
from backend.operations.common import book

TYPES = ("Imaging", "Laboratory")
HORIZON = 90
STRIP = 14
QUESTIONS = {
    "pregnancy": "Could the patient be pregnant?",
    "implant": "Pacemaker, implant, clip or metal in the body?",
    "contrast": "Kidney disease, or a past reaction to contrast dye?",
}
# Clinical defaults. A clinic must confirm them before use.
MODALITIES = {
    "MRI": ("implant", "pregnancy", "contrast"),
    "CT": ("pregnancy", "contrast"),
    "X-ray": ("pregnancy",),
    "Mammography": ("pregnancy",),
    "Fluoroscopy": ("pregnancy", "contrast"),
    "Nuclear medicine": ("pregnancy",),
    "Bone density": ("pregnancy",),
    "Ultrasound": (),
    "Heart tests": (),
    "Other imaging": ("pregnancy",),
    "Laboratory": (),
}
ANSWERS = ("No", "Yes", "Not sure")
# How a test's name shows which machine it needs.
MACHINES = {
    "MRI": r"\b(mri|mra|mrcp|mrv|magnetic resonance)\b",
    "CT": r"\b(ct|cect|hrct|ncct|cbct|tomography)\b",
    "Mammography": r"\bmammogra",
    "Heart tests": r"\b(ecg|ekg|echo\w*|holter|treadmill|tmt)\b",
    "Ultrasound": r"\b(usg|ultrasound|ultrasonogra\w*|sonogra\w*|doppler)\b",
    "Bone density": r"\b(dexa|bone density|densitometry)\b",
    "Nuclear medicine": r"\b(pet|nuclear|bone scan|scintigra\w*|spect)\b",
    "Fluoroscopy": r"\b(fluoroscop\w*|barium|hsg|ivp|urogra\w*)\b",
    "X-ray": r"x-?ray|radiograph|\bopg\b",
}


def machines(name):
    return {k for k, p in MACHINES.items() if re.search(p, name, re.IGNORECASE)}


def clock(value):
    require(
        isinstance(value, str)
        and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][05]", value),
        "Choose a time in steps of five minutes.",
    )
    return int(value[:2]) * 60 + int(value[3:])


def stamp(day, minute):
    return f"{day}T{minute // 60:02}:{minute % 60:02}:00"


def rooms(tx, site):
    return tx.get("rooms-" + site, {"revision": 0, "items": {}, "order": []})


def listed(plan):
    return [plan["items"][k] for k in plan["order"]]


def asked(modality, row):
    """Questions for the room and for the test itself, in case they differ."""
    kinds = {modality}
    if row["category"] == "Imaging":
        kinds |= machines(row["name"])
    needed = {q for kind in kinds for q in MODALITIES[kind]}
    return tuple(q for q in QUESTIONS if q in needed)


def matches(room, row):
    if not room["active"] or room["category"] != row["category"]:
        return False
    if room["services"]:
        return row.get("code") in room["services"]
    # The safety questions follow the room, so an MRI must never go to another one.
    wanted = machines(row["name"]) if row["category"] == "Imaging" else set()
    return not wanted or room["modality"] in wanted


def choices(tx, row):
    if row["destination"] != "In-house":
        return []
    return [r for r in listed(rooms(tx, row["facility"])) if matches(r, row)]


def spans(room):
    a, b = clock(room["opens"]), clock(room["closes"])
    if not room["pause"]:
        return [(a, b)]
    c, d = (clock(x) for x in room["pause"])
    return [(a, c), (d, b)]


def capacity(room):
    return sum((b - a) // room["minutes"] for a, b in spans(room))


def is_open(room, day):
    return (
        room["active"]
        and day.weekday() in room["weekdays"]
        and str(day) not in room["closed"]
    )


def day_doc(site, room, day):
    # Same address as the earlier typed-in resource names, so both see each other.
    return f"scan-{site}-{day}-{room['key']}"


def places(room, total, urgent, wants_urgent):
    """Places left today. Routine bookings never use the places kept for urgent ones."""
    held = 0 if wants_urgent else max(0, room["urgent"] - urgent)
    return max(0, room["limit"] - total - held)


def tally(entries):
    return len(entries), sum(bool(x.get("urgent")) for x in entries.values())


def starts(room, day, entries, now, length, urgent):
    if not is_open(room, day) or not places(room, *tally(entries), urgent):
        return []
    soonest = now.hour * 60 + now.minute if day == now.date() else -1
    found = []
    for a, b in spans(room):
        for t in range(a, b - length + 1, room["minutes"]):
            if t < soonest:
                continue
            start, end = stamp(day, t), stamp(day, t + length)
            if not any(x["start"] < end and start < x["end"] for x in entries.values()):
                found.append(start)
    return found


def record(tx, site, room, day, entries, now):
    tx.put(day_doc(site, room, day), entries)
    key = "scan-load-" + site
    load = tx.get(key, {})
    total, urgent = tally(entries)
    used = sum(
        (
            datetime.fromisoformat(x["end"]) - datetime.fromisoformat(x["start"])
        ).total_seconds()
        // 60
        for x in entries.values()
    )
    counts = load.setdefault(str(day), {})
    if total:
        counts[room["id"]] = dict(total=total, urgent=urgent, used=int(used))
    else:
        counts.pop(room["id"], None)
    tx.put(key, {d: v for d, v in load.items() if v and d >= str(now.date())})


def glance(room, day, load, urgent):
    """Booked count and places left from the counts alone."""
    counts = load.get(str(day), {}).get(room["id"], {})
    total = counts.get("total", 0)
    left = places(room, total, counts.get("urgent", 0), urgent)
    time = sum(b - a for a, b in spans(room)) - counts.get("used", 0)
    return total, min(left, max(0, time // room["minutes"]))


def strip(options, first, load, urgent):
    result = []
    for i in range(STRIP):
        day = first + timedelta(days=i)
        working = [r for r in options if is_open(r, day)]
        rows = [glance(r, day, load, urgent) for r in working]
        booked, left = sum(r[0] for r in rows), sum(r[1] for r in rows)
        result.append(
            dict(
                day=str(day),
                booked=booked,
                limit=sum(r["limit"] for r in working),
                left=left,
                state="Closed" if not working else "Open" if left else "Full",
            )
        )
    return result


def length_for(room, value=None):
    if value is None:
        return room["minutes"]
    require(
        type(value) is int and 5 <= value <= 480 and value % 5 == 0,
        "Enter a duration in steps of five minutes.",
    )
    return value


def times(tx, site, options, day, now, length, urgent, skip=""):
    tx.prefetch([day_doc(site, r, day) for r in options if is_open(r, day)])
    found = []
    for r in options:
        if is_open(r, day):
            entries = {
                k: v for k, v in tx.get(day_doc(site, r, day), {}).items() if k != skip
            }
            found += [
                dict(room=r["id"], name=r["name"], start=s)
                for s in starts(r, day, entries, now, length_for(r, length), urgent)
            ]
    return sorted(found, key=lambda x: (x["start"], x["name"]))


def offer(tx, site, row, options, now, d):
    """The earliest time that fits, what each coming day looks like, and one day's times."""
    urgent = row["priority"] == "Urgent"
    length = d.get("minutes")
    if d.get("room"):
        options = [r for r in options if r["id"] == ref(d["room"])]
    check(options, "No room is set up for this test.", 404)
    first = max(as_date(d["from"]), now.date()) if d.get("from") else now.date()
    require(
        first <= now.date() + timedelta(days=HORIZON), "Choose a date within 90 days."
    )
    load = tx.get("scan-load-" + site, {})
    earliest = None
    for i in range(HORIZON + 1):
        day = first + timedelta(days=i)
        likely = [r for r in options if glance(r, day, load, urgent)[1]]
        found = times(tx, site, likely, day, now, length, urgent, row["id"])
        if found:
            earliest = found[0]
            break
    chosen = as_date(d["day"]) if d.get("day") else None
    if not chosen and earliest:
        chosen = as_date(earliest["start"][:10])
    days = strip(options, first, load, urgent)
    if first == now.date():
        # Hours already gone today cannot be offered.
        today = times(tx, site, options, first, now, length, urgent, row["id"])
        if days[0]["state"] == "Open" and not today:
            days[0].update(state="Finished", left=0)
    return dict(
        earliest=earliest,
        days=days,
        day=str(chosen) if chosen else "",
        times=times(tx, site, options, chosen, now, length, urgent, row["id"])
        if chosen
        else [],
    )


def hold(tx, site, row, room, day, start, end, now, **extra):
    entries = tx.get(day_doc(site, room, day), {})
    entries[row["id"]] = dict(
        start=start,
        end=end,
        urgent=row["priority"] == "Urgent",
        label=row["label"],
        name=row["name"],
        requester=row["requester"],
        ward=row.get("ward", ""),
        state="Booked",
        **extra,
    )
    record(tx, site, room, day, entries, now)


def held(tx, row):
    """The booked place of an order: its room, day and the day's bookings."""
    booking = row["booking"]
    room = rooms(tx, row["facility"])["items"].get(booking.get("room", ""))
    entries = tx.get(booking["key"], {})
    return room, booking["start"][:10], entries


def release(tx, row, now):
    room, day, entries = held(tx, row)
    entries.pop(row["id"], None)
    if room:
        record(tx, row["facility"], room, day, entries, now)
    else:
        tx.put(row["booking"]["key"], entries)
    row.pop("booking")


def mark(tx, row, **fields):
    entries = tx.get(row["booking"]["key"], {})
    if row["id"] in entries:
        entries[row["id"]].update(fields)
        tx.put(row["booking"]["key"], entries)


def waiting(entries):
    """Arrived patients in the order they go in: urgent first, then by booked time."""
    return sorted(
        (k for k, x in entries.items() if x.get("state") == "Arrived"),
        key=lambda k: (not entries[k].get("urgent"), entries[k]["start"]),
    )


def slip(tx, row, patient, details=None):
    """The patient's copy of a booked time, and the day list used for reminders."""
    slips = patient.setdefault("testSlots", {})
    old = slips.pop(row["id"], None)
    if not (old or details):
        return
    for day in {x["start"][:10] for x in (old, details) if x}:
        key = "test-reminders-" + day
        due = tx.get(key, {})
        due.pop(row["id"], None)
        if details and details["start"][:10] == day:
            due[row["id"]] = dict(patient=patient["id"], start=details["start"])
        tx.put(key, due)
    if details:
        slips[row["id"]] = details
    tx.put(record_key(patient["id"]), patient)


def upcoming(tx, patient, now, live):
    """Booked tests for the portal, with the patient's own place once they arrive."""
    today = str(now.date())
    result = []
    for key, slip in patient.get("testSlots", {}).items():
        if slip["start"][:10] < today:
            continue
        line = {k: v for k, v in slip.items() if k != "list"}
        if live and slip.get("list") and slip["start"][:10] == today:
            entries = tx.get(slip["list"], {})
            queue = waiting(entries)
            line["arrived"] = key in queue
            if key in queue:
                line["position"] = queue.index(key) + 1
        result.append(line)
    return sorted(result, key=lambda x: x["start"])


def questions(row):
    modality = (row.get("booking") or {}).get("modality")
    return asked(modality, row) if modality in MODALITIES else ()


def concerns(row):
    """Safety answers that a doctor must clear before this patient is scanned."""
    safety = row.get("safety") or {}
    if safety.get("cleared"):
        return []
    answers = safety.get("answers", {})
    return [q for q in questions(row) if answers.get(q) in ("Yes", "Not sure")]


def ready(row):
    """Refuse an unsafe scan at the last step, whoever booked it."""
    if not (row.get("booking") or {}).get("room"):
        return
    answers = (row.get("safety") or {}).get("answers", {})
    check(
        all(answers.get(q) for q in questions(row)),
        "Ask and record the safety questions first.",
    )
    check(
        not concerns(row),
        "A doctor must clear the safety answers before this test.",
    )


def sync(tx, row, now):
    """Keep the list of tests that still need a time. Called whenever an order is saved."""
    site = row["facility"]
    unsafe = bool(row.get("booking") and concerns(row))
    if unsafe or "safetyHold" in row:
        row["safetyHold"] = unsafe
    if not rooms(tx, site)["items"]:
        return
    key = "test-wait-" + site
    waiting = tx.get(key, {})
    if (
        row["status"] in ("Ordered", "Accepted")
        and not row.get("booking")
        and not row.get("refused")
        and choices(tx, row)
    ):
        waiting[row["id"]] = summary(row)
        oldest = str((now - timedelta(days=180)).date())
        waiting = {k: v for k, v in waiting.items() if v["ordered"][:10] >= oldest}
    elif row["id"] in waiting:
        waiting.pop(row["id"])
    else:
        return
    tx.put(key, waiting)


def summary(row):
    return dict(
        {
            k: row[k]
            for k in (
                "id",
                "label",
                "name",
                "category",
                "priority",
                "requestedBy",
                "requester",
                "ordered",
                "revision",
            )
        },
        code=row.get("code", ""),
        missed=row.get("missed", 0),
        callBack=row.get("callBack", ""),
        note=row.get("callNote", ""),
        ward=row.get("ward", ""),
    )


def save(tx, site, d, now):
    """Add or change a room. Existing bookings stay where they are."""
    plan = rooms(tx, site)
    check(plan["revision"] == d.get("revision"), "Rooms changed. Refresh first.")
    key = ref(d["id"]) if d.get("id") else uid()
    old = plan["items"].get(key)
    check(old or not d.get("id"), "Room unavailable.", 404)
    name = string(d.get("name"), 60)
    category, modality = d.get("category"), d.get("modality")
    require(
        category in TYPES
        and modality in MODALITIES
        and (category == "Laboratory") == (modality == "Laboratory"),
        "Choose the type of test.",
    )
    check(
        not old or old["category"] == category,
        "Add a new room to change between scans and lab tests.",
    )
    check(
        not any(
            r["name"].casefold() == name.casefold() and k != key
            for k, r in plan["items"].items()
        ),
        "Another room already uses this name.",
    )
    weekdays = d.get("weekdays")
    require(
        isinstance(weekdays, list)
        and weekdays
        and all(type(x) is int and 0 <= x <= 6 for x in weekdays),
        "Choose the working days.",
    )
    a, b = clock(d.get("opens")), clock(d.get("closes"))
    require(a < b, "Closing time must be after opening time.")
    pause = d.get("pause") or []
    if pause:
        require(isinstance(pause, list) and len(pause) == 2, "Check the break times.")
        require(
            a < clock(pause[0]) < clock(pause[1]) < b,
            "The break must be inside the working hours.",
        )
    services = d.get("services") or []
    codes = {
        k
        for k, r in book(tx, site)["items"].items()
        if r["active"] and r["category"] == category
    }
    require(
        isinstance(services, list) and set(services) <= codes,
        "Choose tests from the service book.",
    )
    minutes, limit, urgent = (d.get(k) for k in ("minutes", "limit", "urgent"))
    require(
        type(minutes) is int and 5 <= minutes <= 240 and minutes % 5 == 0,
        "Enter the minutes for one test, in steps of five.",
    )
    require(type(limit) is int and 1 <= limit <= 300, "Enter the daily limit.")
    require(
        type(urgent) is int and 0 <= urgent < limit,
        "Keep fewer urgent places than the daily limit.",
    )
    room = dict(
        id=key,
        key=old["key"] if old else digest(name.casefold()),
        name=name,
        category=category,
        modality=modality,
        weekdays=sorted(set(weekdays)),
        opens=d["opens"],
        closes=d["closes"],
        pause=pause,
        minutes=minutes,
        limit=limit,
        urgent=urgent,
        services=sorted(set(services)),
        preparation=string(d.get("preparation", ""), 500, True),
        closed=old["closed"] if old else {},
        active=d.get("active", True) is True,
    )
    require(
        limit <= capacity(room),
        f"Only {capacity(room)} tests of {minutes} minutes fit in these hours. "
        "Lower the limit or change the hours.",
    )
    check(
        old or not any(r["key"] == room["key"] for r in plan["items"].values()),
        "An earlier room used this name. Choose another.",
    )
    plan["items"][key] = room
    if not old:
        check(len(plan["order"]) < 60, "Room list full.")
        plan["order"].append(key)
    commit(tx, site, plan)
    return room


def commit(tx, site, plan):
    plan["revision"] += 1
    tx.put("rooms-" + site, plan)


def close(tx, site, d, now, allowed):
    """Close a room for some days, for example for a breakdown. Bookings must then move."""
    plan = rooms(tx, site)
    room = plan["items"].get(ref(d.get("room")))
    check(room and allowed(room), "Room unavailable.", 403)
    first, last = as_date(d.get("from")), as_date(d.get("to") or d.get("from"))
    require(
        now.date() <= first <= last <= first + timedelta(days=HORIZON),
        "Choose up to 90 days, starting today or later.",
    )
    reason = None if d.get("open") else string(d.get("reason"), 200)
    for i in range((last - first).days + 1):
        day = str(first + timedelta(days=i))
        if reason:
            room["closed"][day] = reason
        else:
            room["closed"].pop(day, None)
    room["closed"] = {k: v for k, v in room["closed"].items() if k >= str(now.date())}
    commit(tx, site, plan)
    return room


def displaced(tx, site, now, allowed):
    """Booked patients whose room has since been closed or removed."""
    load = tx.get("scan-load-" + site, {})
    pairs = [
        (room, day)
        for room in listed(rooms(tx, site))
        if allowed(room)
        for day, counts in load.items()
        if room["id"] in counts
        and day >= str(now.date())
        and (day in room["closed"] or not room["active"])
    ][:40]
    tx.prefetch([day_doc(site, r, day) for r, day in pairs])
    return sorted(
        (
            dict(
                x,
                id=k,
                room=r["name"],
                reason=r["closed"].get(day, "Room no longer in use"),
            )
            for r, day in pairs
            for k, x in tx.get(day_doc(site, r, day), {}).items()
            if x.get("state") != "Done"
        ),
        key=lambda x: x["start"],
    )
