"""When people came and went. Nobody is called absent until a lead says so.

Times count from midnight of the day a duty began, in minutes. A night shift that
ends the next morning therefore ends after 1440, and stays with the day it began.
"""

from datetime import timedelta

from backend.clinical.records import as_date, check, require, string
from backend.rota import rules, setup, weeks

EARLY = 120
LONGEST = 20 * 60
BACK = 62
TURNS = 4


def day_key(site, day):
    return f"rota-day-{site}-{day}"


def planned(tx, site, days):
    """Published duties by day and person, with the leave of each day."""
    keys = {x: str(rules.monday(as_date(x))) for x in days}
    tx.prefetch([weeks.week_key(site, x) for x in sorted(set(keys.values()))])
    live = {x: weeks.published(weeks.load(tx, site, x)) for x in set(keys.values())}
    leave = weeks.away(tx, site, days)
    return {
        day: {
            pid: dict(
                id=pid,
                name=x["name"],
                post=x["post"],
                team=x["team"],
                cell=x["cells"][as_date(day).weekday()],
                shifts=x["shifts"],
            )
            for pid, x in live[week].items()
        }
        for day, week in keys.items()
    }, leave


def clock(n):
    return f"{n // 60 % 24:02}:{n % 60:02}"


def judge(cell, shifts, away, entry, day, now, limits):
    """One day of one person, in plain words."""
    duty = [x for x in rules.spans([cell], shifts) if not x[3]["call"]]
    minute = (now.date() - as_date(day)).days * rules.DAY + now.hour * 60 + now.minute
    times = entry["times"]
    grace = limits["grace"]
    row = dict(
        plan=[
            dict(
                code=x[3]["code"],
                name=x[3]["name"],
                starts=x[3]["starts"],
                ends=x[3]["ends"],
                began=x[0] <= minute,
                over=x[1] <= minute,
            )
            for x in duty
        ],
        planned=sum(rules.work(x[3]) for x in duty),
        times=[
            dict(start=clock(a), end=clock(b) if b is not None else "")
            for a, b in times
        ],
        worked=0,
        over=0,
        late=0,
        early=0,
        night=False,
        ended=bool(duty) and max(x[1] for x in duty) <= minute,
    )
    off = weeks.whole(away)
    if times:
        closed = [(a, b) for a, b in times if b is not None]
        total = sum(b - a for a, b in closed)
        # A planned break is not working time. Short stays have no break.
        rest = sum(x[3]["rest"] for x in duty) if total > 5 * 60 else 0
        row["worked"] = max(0, total - rest)
        row["over"] = max(0, row["worked"] - limits["day"])
        row["night"] = any(
            a < turn + 300 and b > turn for a, b in closed for turn in (0, rules.DAY)
        )
        open_ = times[-1][1] is None
        if duty and not off:
            row["late"] = max(0, times[0][0] - duty[0][0])
            row["late"] = row["late"] if row["late"] > grace else 0
            if not open_:
                row["early"] = max(0, max(x[1] for x in duty) - times[-1][1])
                row["early"] = row["early"] if row["early"] > grace else 0
        if open_:
            state = "On duty" if minute - times[-1][0] <= LONGEST else "No sign-out"
        elif row["late"]:
            state = "Late"
        elif row["early"]:
            state = "Left early"
        else:
            state = "Present" if duty and not off else "Extra duty"
    elif off:
        state = "On leave"
    elif entry.get("absent"):
        state = "Absent"
    elif not duty:
        on_call = bool(rules.parts(cell))
        state = "On call" if on_call else "Day off" if cell == rules.OFF else "No duty"
    elif minute <= duty[0][0] + grace:
        state = "Expected"
    else:
        state = "Not recorded"
    return dict(row, state=state)


def days_around(now):
    today = now.date()
    return [str(today + timedelta(days=i)) for i in (-1, 0, 1)]


def entry_of(tx, site, day, pid):
    entry = tx.get(day_key(site, day), {}).get(pid) or dict(times=[], by="", log=[])
    return dict(entry, times=[list(pair(x)) for x in entry["times"]])


def running(tx, site, pid, now):
    """The day and entry of a duty that has no end yet."""
    yesterday, today, _ = days_around(now)
    tx.prefetch([day_key(site, x) for x in (yesterday, today)])
    minute = now.hour * 60 + now.minute
    for day, shift in ((today, 0), (yesterday, rules.DAY)):
        entry = entry_of(tx, site, day, pid)
        if entry["times"] and entry["times"][-1][1] is None:
            if minute + shift - entry["times"][-1][0] <= LONGEST:
                return day, entry, minute + shift
    return None, None, minute


def begins(tx, site, pid, now):
    """The day a sign-in belongs to. People come early, and late for a night shift."""
    yesterday, today, tomorrow = days_around(now)
    minute = now.hour * 60 + now.minute
    wanted = [yesterday, today]
    if minute >= rules.DAY - EARLY:
        wanted.append(tomorrow)
    plan, leave = planned(tx, site, wanted)
    found = {}
    for day, shift in ((today, 0), (yesterday, rules.DAY), (tomorrow, -rules.DAY)):
        row = plan.get(day, {}).get(pid)
        if row and not weeks.whole(leave.get(pid, {}).get(day)):
            for start, end, _, x in rules.spans([row["cell"]], row["shifts"]):
                if start - EARLY <= minute + shift < end and not x["call"]:
                    found.setdefault(day, minute + shift)
    for day in (today, yesterday, tomorrow):
        if day in found:
            return day, found[day]
    check(
        not weeks.whole(leave.get(pid, {}).get(today)),
        "You are on leave today. Ask your roster lead if you came to work.",
    )
    return today, minute


def save(tx, site, day, pid, entry):
    book = tx.get(day_key(site, day), {})
    book[pid] = entry
    tx.put(day_key(site, day), book)


def on_roster(tx, book, actor):
    row = book["people"].get(actor["id"])
    check(row and row["active"], "You are not on this roster.", 403)
    check(
        book["rules"]["sign"],
        "Your roster lead records attendance at this clinic.",
        403,
    )


def sign_in(tx, actor, plan, site, book, now, mine, held, d):
    on_roster(tx, book, actor)
    day, _, _ = running(tx, site, actor["id"], now)
    check(not day, "You have already signed in.")
    day, minute = begins(tx, site, actor["id"], now)
    entry = entry_of(tx, site, day, actor["id"])
    times = entry["times"]
    check(
        len(times) < TURNS and (not times or times[-1][1] is not None),
        "Ask your roster lead to correct this day first.",
    )
    check(
        not times or times[-1][1] <= minute, "Ask your roster lead to correct this day."
    )
    entry["times"] = [*times, [minute, None]]
    entry["absent"] = False
    save(tx, site, day, actor["id"], packed(entry))
    return dict(day=day, at=clock(minute))


def sign_out(tx, actor, plan, site, book, now, mine, held, d):
    on_roster(tx, book, actor)
    day, entry, minute = running(tx, site, actor["id"], now)
    check(day, "You are not signed in. Ask your roster lead to correct the time.")
    entry["times"][-1][1] = minute
    save(tx, site, day, actor["id"], packed(entry))
    return dict(day=day, at=clock(minute))


def packed(entry):
    """Firestore cannot hold a list inside a list, so each turn is a small record."""
    return dict(entry, times=[dict(a=a, b=b) for a, b in entry["times"]])


def pair(x):
    return x["a"], x["b"]


def turns(value, day, now):
    """Times typed by a lead. An end before its start belongs to the next day."""
    require(
        isinstance(value, list) and 0 < len(value) <= TURNS,
        "Enter when the duty began.",
    )
    limit = (now.date() - as_date(day)).days * rules.DAY + now.hour * 60 + now.minute
    found = []
    for i, x in enumerate(value):
        require(isinstance(x, dict), "Check the times.")
        start = rules.minutes(setup.clock(x.get("start")))
        end = rules.minutes(setup.clock(x["end"])) if x.get("end") else None
        require(
            end is not None or i == len(value) - 1, "Only the last time can be open."
        )
        if end is not None and end <= start:
            end += rules.DAY
        require(
            not found or start >= found[-1][1],
            "Enter the times in order, without overlap.",
        )
        require(
            start <= limit and (end is None or end <= limit),
            "This time has not come yet.",
        )
        found.append([start, end])
    return found


def led(tx, book, mine, held, actor, key):
    person = setup.member(tx, setup.find(book["people"], key, "Person"))
    check(setup.leads(mine, person["team"]), "You do not lead this team.", 403)
    check(
        person["id"] != actor["id"] or "manage" in held,
        "Another lead or a facility manager corrects your own attendance.",
        403,
    )
    return person


def past(d, now):
    day = as_date(d.get("date"))
    require(
        0 <= (now.date() - day).days <= BACK, "Choose a day in the last two months."
    )
    return str(day)


def words(entry):
    if entry.get("absent"):
        return "Absent"
    return (
        ", ".join(
            f"{clock(a)}–{clock(b) if b is not None else ''}" for a, b in entry["times"]
        )
        or "Nothing"
    )


def mark(tx, actor, plan, site, book, now, mine, held, d):
    """A lead records or corrects one person's day. The earlier entry stays visible."""
    person = led(tx, book, mine, held, actor, d.get("person"))
    day = past(d, now)
    old = entry_of(tx, site, day, person["id"])
    had = bool(old["times"]) or old.get("absent", False)
    note = string(d.get("note", ""), 120, True)
    require(note or not had, "Say why you change this entry.")
    absent = d.get("absent") is True
    times = [] if absent or d.get("clear") is True else turns(d.get("times"), day, now)
    entry = dict(times=times, absent=absent, by=actor["name"], log=old["log"])
    if had:
        entry["log"] = [
            *old["log"],
            dict(at=now.isoformat()[:16], by=actor["name"], was=words(old), note=note),
        ][-20:]
    save(tx, site, day, person["id"], packed(entry))


def mark_all(tx, actor, plan, site, book, now, mine, held, d):
    """Record everyone in a team who came as planned and has no entry yet."""
    team = setup.pick(book["teams"], d.get("team"), "Team")["id"]
    check(setup.leads(mine, team), "You do not lead this team.", 403)
    day = past(d, now)
    duties, leave = planned(tx, site, [day])
    record = tx.get(day_key(site, day), {})
    limit = (now.date() - as_date(day)).days * rules.DAY + now.hour * 60 + now.minute
    count = 0
    for pid, x in duties[day].items():
        old = record.get(pid)
        spans = [y for y in rules.spans([x["cell"]], x["shifts"]) if not y[3]["call"]]
        if (
            x["team"] != team
            or not spans
            or weeks.whole(leave.get(pid, {}).get(day))
            or (old and (old["times"] or old.get("absent")))
            or (pid == actor["id"] and "manage" not in held)
            or spans[-1][1] > limit
        ):
            continue
        record[pid] = packed(
            dict(
                times=[[a, b] for a, b, _, _ in spans],
                absent=False,
                by=actor["name"],
                log=[],
            )
        )
        count += 1
    check(
        count,
        "Nobody is left to record. Shifts can be confirmed after they have ended.",
    )
    tx.put(day_key(site, day), record)
    return dict(count=count)


def view(tx, actor, site, book, now, mine, held, d):
    """One day of the teams this person leads."""
    day = past(d, now) if d.get("date") else str(now.date())
    duties, leave = planned(tx, site, [day])
    record = tx.get(day_key(site, day), {})
    people = {
        x["id"]: dict(x, cell="", shifts={})
        for x in setup.people(tx, book)
        if setup.leads(mine, x["team"])
    }
    for pid, x in duties[day].items():
        if setup.leads(mine, x["team"]):
            people[pid] = x
    for pid in record:
        if pid not in people and pid in book["people"]:
            x = setup.member(tx, book["people"][pid])
            if setup.leads(mine, x["team"]):
                people[pid] = dict(x, cell="", shifts={})
    teams = {x["id"]: x["name"] for x in book["teams"].values()}
    rows = []
    for pid, x in people.items():
        entry = entry_of(tx, site, day, pid)
        away = leave.get(pid, {}).get(day)
        found = judge(x["cell"], x["shifts"], away, entry, day, now, book["rules"])
        rows.append(
            dict(
                found,
                id=pid,
                name=x["name"],
                post=x["post"],
                team=x["team"],
                teamName=teams.get(x["team"], ""),
                leave=weeks.leave_text(book, away, True),
                by=entry["by"],
                log=entry["log"],
                can=pid != actor["id"] or "manage" in held,
            )
        )
    return dict(
        date=day,
        today=str(now.date()),
        rows=sorted(
            rows, key=lambda x: (x["teamName"].casefold(), x["name"].casefold())
        ),
    )


def today(tx, site, book, pid, now):
    """What the person's own page offers now: sign in, sign out, or neither."""
    day, entry, _ = running(tx, site, pid, now)
    if day:
        return dict(signed=True, day=day, since=clock(entry["times"][-1][0]))
    entry = entry_of(tx, site, str(now.date()), pid)
    return dict(
        signed=False,
        times=[
            dict(start=clock(a), end=clock(b) if b is not None else "")
            for a, b in entry["times"]
        ],
    )


ACTIONS = {
    "sign-in": sign_in,
    "sign-out": sign_out,
    "mark": mark,
    "mark-all": mark_all,
}
