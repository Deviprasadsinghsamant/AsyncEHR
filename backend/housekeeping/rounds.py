"""Cleaning rounds, requests for cleaning, regular jobs and beds that patients have left.

One record per day holds every round, so a supervisor can record a whole floor with
one write.
"""

from datetime import datetime, timedelta

from backend.clinical.records import as_date, check, integer, ref, require, string, uid
from backend.housekeeping.places import find, name_for, ordered, planned
from backend.operations.common import listing, publish
from backend.wards import directory, occupancy

# A round can be recorded this many minutes early, and is late after the second figure.
EARLY = 120
LATE = 60
AGAIN = "Clean again"
KINDS = (
    "Spill",
    "Blood or body fluid spill",
    "Toilet",
    "Room after a patient",
    "Isolation room",
    "Between procedures",
    "Bin full",
    "Pests",
    "Other",
)
# These can hurt someone while they wait.
URGENT = KINDS[:2]


def day_key(site, day):
    return f"house-day-{site}-{day}"


def tally(tx, site, now):
    """Counts for the monthly report, kept so that it does not read every request."""
    key = f"house-tally-{site}-{str(now.date())[:7]}"
    book = tx.get(key) or dict(
        done=0,
        within=0,
        minutes=0,
        extra=0,
        linen=dict(bought={}, lost={}, discarded={}, fewer={}, more={}),
    )
    tx.put(key, book)
    return book


def passed(day, slot, now):
    """Minutes since a round was due. Negative before it."""
    due = datetime.fromisoformat(f"{day}T{slot}")
    return int((now.replace(tzinfo=None) - due).total_seconds() // 60)


def state(day, slot, entry, now):
    if entry:
        return "Done late" if entry["late"] else "Done"
    gap = passed(day, slot, now)
    if gap < -EARLY:
        return "Later"
    if gap <= LATE:
        return "Due"
    return "Overdue" if day == str(now.date()) else "Missed"


def recent(value, now):
    day = as_date(value)
    require(
        0 <= (now.date() - day).days <= 1, "Rounds can be recorded today or yesterday."
    )
    return str(day)


def doer(house, actor, value):
    """The person who did the work, from the list of cleaning staff."""
    if not value:
        return actor["name"]
    row = find(house["workers"], value, "Name")
    check(row["active"], "Choose someone who still works here.")
    return row["name"]


def chosen(house, book, day, d):
    picked = d.get("rounds")
    require(isinstance(picked, list) and 0 < len(picked) <= 60, "Choose the rounds.")
    found = []
    for x in picked:
        require(isinstance(x, dict), "Choose the rounds.")
        area = find(house["areas"], x.get("area"), "Place")
        done = book.setdefault("rounds", {}).setdefault(area["id"], {})
        slot = x.get("slot")
        require(
            isinstance(slot, str) and (slot in planned(area, day) or slot in done),
            f"{area['name']} has no round at this time.",
        )
        found.append((area, slot, done))
    require(
        len({(a["id"], s) for a, s, _ in found}) == len(found),
        "Choose each round once.",
    )
    return found


def record(tx, actor, site, house, now, d):
    day = recent(d.get("day"), now)
    key = day_key(site, day)
    book = tx.get(key, {})
    picked = chosen(house, book, day, d)
    missed = d.get("missed", [])
    require(
        isinstance(missed, list)
        and (
            not missed
            or len(picked) == 1
            and len(set(missed)) == len(missed)
            and all(x in picked[0][0]["steps"] for x in missed)
        ),
        "Choose the steps that were left out.",
    )
    before = day != str(now.date())
    note = string(d.get("note", ""), 300, True)
    require(note or not missed, "Write why something was left out.")
    require(note or not before, "Write why this round is recorded late.")
    worker = doer(house, actor, d.get("worker"))
    result = []
    for area, slot, done in picked:
        check(
            slot not in done,
            f"{area['name']} {slot} was already recorded. Refresh the page.",
        )
        gap = passed(day, slot, now)
        check(
            gap >= -EARLY,
            f"{area['name']} is due at {slot}. Record it when it has been cleaned.",
        )
        done[slot] = dict(
            at=now.isoformat(),
            by=actor["name"],
            actor=actor["id"],
            worker=worker,
            missed=missed,
            note=note,
            late=gap > LATE,
        )
        result.append(dict(area=area["id"], slot=slot, entry=shown(done[slot], actor)))
    tx.put(key, book)
    return dict(rounds=result)


def shown(entry, actor):
    row = {k: v for k, v in entry.items() if k != "actor"}
    return dict(row, mine=entry["actor"] == actor["id"])


def review(tx, actor, site, house, now, d):
    """A second person looks at the place. What is not clean goes back as a request."""
    day = recent(d.get("day"), now)
    key = day_key(site, day)
    book = tx.get(key, {})
    picked = chosen(house, book, day, d)
    good = d.get("ok") is True
    require(good or len(picked) == 1, "Send back one place at a time.")
    note = string(d.get("note", ""), 300, good)
    result, job = [], None
    for area, slot, done in picked:
        entry = done.get(slot)
        check(entry, f"{area['name']} {slot} has not been recorded yet.")
        check(not entry.get("check"), f"{area['name']} {slot} was already checked.")
        check(
            entry["actor"] != actor["id"]
            and entry["worker"].casefold() != actor["name"].casefold(),
            f"You cleaned or recorded {area['name']} {slot}. "
            "Someone else must check it.",
            403,
        )
        entry["check"] = dict(ok=good, note=note, by=actor["name"], at=now.isoformat())
        result.append(dict(area=area["id"], slot=slot, entry=shown(entry, actor)))
        if not good:
            job = start(tx, actor, site, house, now, AGAIN, area, "", True, note)
    tx.put(key, book)
    return dict(rounds=result, **({"job": job} if job else {}))


def undo(tx, actor, site, house, now, d, held):
    """Take back a round recorded by mistake. The day keeps a note of it."""
    day = recent(d.get("day"), now)
    key = day_key(site, day)
    book = tx.get(key, {})
    picked = chosen(house, book, day, d)
    require(len(picked) == 1, "Take back one round at a time.")
    area, slot, done = picked[0]
    entry = done.get(slot)
    check(entry, f"{area['name']} {slot} has not been recorded yet.")
    check(not entry.get("check"), "This round was already checked.")
    check(
        "lead" in held or entry["actor"] == actor["id"],
        "Only the person who recorded it, or a supervisor, can take it back.",
        403,
    )
    removed = book.setdefault("removed", [])
    check(len(removed) < 100, "Too many rounds were taken back today.")
    removed.append(
        dict(
            area=area["id"],
            slot=slot,
            entry=entry,
            by=actor["name"],
            at=now.isoformat(),
            reason=string(d.get("note"), 300),
        )
    )
    del done[slot]
    tx.put(key, book)
    return {}


# Requests


def waiting(tx, site):
    return tx.get("house-open-" + site, {})


def keep(tx, site, job):
    publish(tx, "house-jobs-" + site, job, dict(job))
    book = waiting(tx, site)
    if job["status"] in ("Open", "Started"):
        book[job["id"]] = job
    else:
        book.pop(job["id"], None)
    tx.put("house-open-" + site, book)
    return brief(job)


def brief(job, actor=None):
    row = {k: v for k, v in job.items() if k not in ("asker", "page", "slot")}
    if actor:
        row["mine"] = job["asker"] == actor["id"]
    return row


def start(tx, actor, site, house, now, kind, area, place, urgent, note):
    check(
        len(waiting(tx, site)) < 150,
        "Too many requests are open. Finish or cancel some first.",
    )
    urgent = urgent or kind in URGENT
    key = uid()
    minutes = house["targets"]["urgent" if urgent else "other"]
    return keep(
        tx,
        site,
        dict(
            id=key,
            number="CL-" + key[:6].upper(),
            kind=kind,
            area=area["id"] if area else "",
            place=area["name"] if area else place,
            urgent=urgent,
            note=note,
            at=now.isoformat(),
            due=(now + timedelta(minutes=minutes)).isoformat(),
            by=actor["name"],
            asker=actor["id"],
            status="Open",
        ),
    )


def ask(tx, actor, site, house, now, d):
    require(d.get("kind") in KINDS, "Choose what is needed.")
    area = find(house["areas"], d["area"], "Place") if d.get("area") else None
    place = "" if area else string(d.get("place"), 80)
    note = string(d.get("note", ""), 300, d["kind"] != "Other")
    return dict(
        job=start(
            tx,
            actor,
            site,
            house,
            now,
            d["kind"],
            area,
            place,
            d.get("urgent") is True,
            note,
        )
    )


def extra(tx, actor, site, house, now, d):
    """Cleaning that nobody asked for, such as between two operations."""
    job = ask(tx, actor, site, house, now, dict(d, urgent=False))["job"]
    row = waiting(tx, site)[job["id"]]
    row.update(
        status="Done",
        worker=doer(house, actor, d.get("worker")),
        doneAt=now.isoformat(),
        doneBy=actor["name"],
        extra=True,
    )
    tally(tx, site, now)["extra"] += 1
    return dict(job=keep(tx, site, row))


def job_for(tx, site, d):
    row = waiting(tx, site).get(ref(d.get("id")))
    check(row, "This request is already finished. Refresh the page.")
    return row


def begin(tx, actor, site, house, now, d):
    row = job_for(tx, site, d)
    check(row["status"] == "Open", "Someone has already started this.")
    row.update(
        status="Started",
        startedAt=now.isoformat(),
        worker=doer(house, actor, d.get("worker")),
    )
    return dict(job=keep(tx, site, row))


def finish(tx, actor, site, house, now, d):
    row = job_for(tx, site, d)
    asked = datetime.fromisoformat(row["at"])
    minutes = max(0, int((now - asked).total_seconds() // 60))
    row.update(
        status="Done",
        worker=doer(house, actor, d.get("worker"))
        if d.get("worker") or not row.get("worker")
        else row["worker"],
        result=string(d.get("note", ""), 300, True),
        doneAt=now.isoformat(),
        doneBy=actor["name"],
        minutes=minutes,
    )
    book = tally(tx, site, now)
    book["done"] += 1
    book["minutes"] += minutes
    book["within"] += row["doneAt"] <= row["due"]
    return dict(job=keep(tx, site, row))


def cancel(tx, actor, site, house, now, d, held):
    row = job_for(tx, site, d)
    check(
        "work" in held or row["asker"] == actor["id"],
        "Only the person who asked, or housekeeping, can cancel this.",
        403,
    )
    row.update(
        status="Cancelled",
        result=string(d.get("note"), 300),
        doneAt=now.isoformat(),
        doneBy=actor["name"],
    )
    return dict(job=keep(tx, site, row))


# Regular jobs, such as pest control or washing curtains


def tasks_key(site):
    return "house-tasks-" + site


def task(tx, actor, site, house, now, d):
    group = tx.get(tasks_key(site), {})
    old = find(group, d["id"], "Job") if d.get("id") else None
    key = old["id"] if old else uid()
    check(old or len(group) < 100, "A facility can have up to 100 regular jobs.")
    due = as_date(d.get("next"))
    active = d.get("retire") is not True
    require(
        not active or due >= now.date() or old and old["next"] == str(due),
        "Choose the next date from today.",
    )
    group[key] = dict(
        id=key,
        name=name_for(group, key, d.get("name"), "regular job"),
        every=integer(d.get("every"), 730),
        next=str(due),
        last=old["last"] if old else "",
        active=active,
    )
    tx.put(tasks_key(site), group)
    return dict(task=group[key])


def task_done(tx, actor, site, house, now, d):
    group = tx.get(tasks_key(site), {})
    row = find(group, d.get("id"), "Job")
    today = str(now.date())
    check(row["active"] and row["last"] != today, "This job was already recorded.")
    row.update(last=today, next=str(now.date() + timedelta(days=row["every"])))
    tx.put(tasks_key(site), group)
    book = tx.get(day_key(site, today), {})
    book.setdefault("tasks", {})[row["id"]] = dict(
        name=row["name"],
        at=now.isoformat(),
        by=actor["name"],
        worker=string(d.get("worker", ""), 80, True) or actor["name"],
        note=string(d.get("note", ""), 300, True),
    )
    tx.put(day_key(site, today), book)
    return dict(task=row)


# Beds


def beds(tx, plan, site, now):
    """Beds that wait for cleaning. Patients are never named here."""
    book = tx.get(directory.KEY)
    if not (plan.get("wardPilot") and book and book["facility"] == site):
        return []
    tx.prefetch(["ward-" + k for k in book["wards"]])
    found = []
    for wid in book["wards"]:
        w = directory.ward(tx, wid)
        for b in w["beds"].values():
            if occupancy.state(b, now) == "Cleaning":
                found.append(
                    dict(
                        id=b["id"],
                        ward=wid,
                        version=b["version"],
                        name=w["name"] + " · Bed " + b["name"],
                        since=b["since"],
                        isolation="isolation" in b.get("reason", ""),
                        cleaned=b.get("cleaned"),
                        again=b.get("again", ""),
                    )
                )
    return sorted(found, key=lambda x: (occupancy.label(x["name"]), x["id"]))


def bed(tx, actor, plan, site, house, now, d):
    """The nurse still looks at the bed before the next patient gets it."""
    book = tx.get(directory.KEY)
    wid = ref(d.get("ward"))
    check(
        plan.get("wardPilot")
        and book
        and book["facility"] == site
        and wid in book["wards"],
        "Ward unavailable.",
        404,
    )
    w = directory.ward(tx, wid)
    b = w["beds"].get(ref(d.get("id")))
    check(
        b
        and b["version"] == d.get("version")
        and b["state"] == "Cleaning"
        and not b.get("cleaned"),
        "This bed changed. Refresh the page.",
    )
    b.pop("again", None)
    b["cleaned"] = dict(
        by=doer(house, actor, d.get("worker")),
        at=now.isoformat(),
        note=string(d.get("note", ""), 200, True),
    )
    directory.save(tx, w, now)
    return dict(bed=dict(id=b["id"], cleaned=b["cleaned"]))


# What the page shows


def day_rows(house, book, day, now, actor):
    rows = []
    for area in ordered(house["areas"], True):
        done = book.get("rounds", {}).get(area["id"], {})
        slots = sorted({*planned(area, day), *done})
        if not slots:
            continue
        rows.append(
            dict(
                {k: area[k] for k in ("id", "name", "risk", "steps")},
                slots=[
                    dict(
                        slot=s,
                        state=state(day, s, done.get(s), now),
                        entry=shown(done[s], actor) if s in done else None,
                    )
                    for s in slots
                ],
            )
        )
    return rows


def today(tx, actor, plan, site, house, now, d, wards):
    day = recent(d.get("day") or str(now.date()), now)
    tx.prefetch([day_key(site, day), "house-open-" + site, tasks_key(site)])
    result = dict(
        day=day,
        rows=day_rows(house, tx.get(day_key(site, day), {}), day, now, actor),
    )
    if day != str(now.date()):
        return result
    return dict(
        result,
        jobs=jobs(tx, site, actor),
        tasks=sorted(
            (x for x in tx.get(tasks_key(site), {}).values() if x["active"]),
            key=lambda x: (x["next"], x["name"], x["id"]),
        ),
        beds=beds(tx, plan, site, now) if wards else [],
    )


def jobs(tx, site, actor=None):
    return sorted(
        (brief(x, actor) for x in waiting(tx, site).values()),
        key=lambda x: (not x["urgent"], x["at"], x["id"]),
    )


def history(tx, site, d):
    found = listing(tx, "house-jobs-" + site, integer(d.get("page", -1), 100000, -1))
    found["items"] = [brief(x) for x in found["items"]]
    return found


ACTIONS = {
    "round": record,
    "check": review,
    "ask": ask,
    "extra": extra,
    "start": begin,
    "finish": finish,
    "task": task,
    "task-done": task_done,
}
