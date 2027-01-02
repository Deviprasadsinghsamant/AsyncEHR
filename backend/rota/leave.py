"""Leave requests, balances, and what an approved leave changes.

A day on leave empties that day of the roster without erasing the planned shift, so
the shift comes back when the leave is cancelled. For doctors it also closes their
outpatient duties at this facility, and bookings must be moved first.
"""

from datetime import date, timedelta

from backend.clinical.records import as_date, check, ref, require, string, uid
from backend.facilities.crew import ordered
from backend.facilities.directory import DIRECTORY_KEY
from backend.rota import board, rules, setup, weeks

HALVES = ("", "first", "second")
LONGEST = 200
ROWS = 150


def year_of(day, book):
    """The first day of the leave year, by its year number."""
    return day.year - (day.month < book["rules"]["year"])


def own_key(site, pid, year):
    return f"rota-own-{site}-{pid}-{year}"


def own(tx, site, pid, year):
    return tx.get(own_key(site, pid, year)) or dict(rows={}, credit=[])


def number(halves):
    return halves // 2 if halves % 2 == 0 else halves / 2


def halves(value):
    require(
        type(value) in (int, float)
        and value * 2 == int(value * 2)
        and abs(value) <= 366,
        "Enter whole or half days.",
    )
    return int(value * 2)


def span(first, last):
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    return [str(start + timedelta(days=i)) for i in range((end - start).days + 1)]


def counted(book, person, days):
    """Days that use up leave. Days off and holidays count only if the clinic says so."""
    if book["rules"]["inside"]:
        return days
    return [
        x
        for x in days
        if x not in book["holidays"]
        and date.fromisoformat(x).weekday() not in person["off"]
    ]


def request(tx, site, book, now, person, d):
    kind = setup.pick(book["kinds"], d.get("leave"), "Leave type")
    check(kind["active"], "Choose a leave type from the list.")
    first, last = as_date(d.get("from")), as_date(d.get("through") or d.get("from"))
    half = d.get("half", "")
    require(half in HALVES, "Choose the first or second half of the day.")
    require(first <= last, "The last day is before the first day.")
    require(
        (last - first).days < LONGEST, f"Record up to {LONGEST} days in one request."
    )
    require(not half or first == last, "A half day can only be one date.")
    require(
        -62 <= (first - now.date()).days and (last - now.date()).days <= weeks.AHEAD,
        "Choose dates from two months ago to a year from now.",
    )
    year = year_of(first, book)
    check(
        year == year_of(last, book),
        "A new leave year starts between these dates. Record each part separately.",
    )
    days = counted(book, person, span(str(first), str(last)))
    check(days, "These are all days off or holidays. No leave is needed.")
    record = own(tx, site, person["id"], year)
    for x in record["rows"].values():
        check(
            x["state"] not in ("Asked", "Approved")
            or x["through"] < str(first)
            or x["from"] > str(last),
            "There is already leave on some of these days.",
        )
    check(len(record["rows"]) < ROWS, "Too many requests in this leave year.")
    row = {
        "id": uid(),
        "leave": kind["id"],
        "from": str(first),
        "through": str(last),
        "half": half,
        "days": number(1 if half else 2 * len(days)),
        "note": string(d.get("note", ""), 200, True),
        "at": now.isoformat()[:16],
        "state": "Asked",
    }
    record["rows"][row["id"]] = row
    return year, record, row


def balances(book, record):
    found = []
    for kind in ordered(book["kinds"], True):
        rows = [x for x in record["rows"].values() if x["leave"] == kind["id"]]
        used = sum(halves(x["days"]) for x in rows if x["state"] == "Approved")
        waiting = sum(halves(x["days"]) for x in rows if x["state"] == "Asked")
        added = sum(
            halves(x["days"]) for x in record["credit"] if x["leave"] == kind["id"]
        )
        if not (kind["active"] or used or waiting or added):
            continue
        # Without a yearly number there is no balance to run out of.
        limited = kind["days"] is not None or added
        found.append(
            dict(
                id=kind["id"],
                name=kind["name"],
                paid=kind["paid"],
                active=kind["active"],
                given=number(2 * (kind["days"] or 0) + added) if limited else None,
                used=number(used),
                waiting=number(waiting),
                left=number(2 * (kind["days"] or 0) + added - used)
                if limited
                else None,
            )
        )
    return found


def booked(tx, plan, site, person, first, last, now):
    """Days with outpatient bookings that a doctor's leave would break.

    Also tells whether patients are already waiting for this doctor today.
    """
    found, waiting = set(), False
    me = practitioner(person["id"])
    for duty in plan.get("items", {}).values():
        if (
            duty["kind"] == "assignment"
            and duty["facility"] == site
            and duty["practitioner"] == me
        ):
            dates = tx.get("commitments-" + duty["id"], {}).values()
            found |= {x for x in dates if first <= x <= last}
            if first <= str(now.date()) <= last:
                lane = tx.get("lane-" + duty["id"], {})
                waiting = waiting or bool(lane.get("active"))
    return sorted(found), waiting


def practitioner(account):
    from backend.facilities.bootstrap import practitioner_id
    from backend.infrastructure.tenants import clinic, default_id

    return practitioner_id(clinic.get() or default_id(), account)


def close_duties(tx, plan, site, person, row, now):
    """Doctors on leave take no new bookings. Half days stay open."""
    if person["login"] and not row["half"]:
        rows = plan.setdefault("away", {}).setdefault(person["id"], [])
        rows.append(
            {
                "id": row["id"],
                "site": site,
                "from": row["from"],
                "through": row["through"],
            }
        )
        touch(tx, plan, now)


def touch(tx, plan, now):
    """Keep only leave that can still matter, and make open screens check again."""
    old = str(now.date() - timedelta(days=7))
    kept = {
        k: [x for x in rows if x["through"] >= old] for k, rows in plan["away"].items()
    }
    plan["away"] = {k: v for k, v in kept.items() if v}
    plan["revision"] += 1
    tx.put(DIRECTORY_KEY, plan)


def doctor(tx, person):
    from backend.auth.permissions import CLINICIANS

    account = setup.accounts(tx).get(person["id"], {})
    return person["login"] and account.get("role") in CLINICIANS


def mark_days(tx, site, person, row, days, remove=False):
    value = row["leave"] + (":" + row["half"] if row["half"] else "")
    for key in sorted({weeks.away_key(site, x) for x in days}):
        book = tx.get(key, {})
        mine = book.get(person["id"], {})
        for day in days:
            if weeks.away_key(site, day) == key:
                mine.pop(day, None)
                if not remove:
                    mine[day] = value
        book[person["id"]] = mine
        if not mine:
            del book[person["id"]]
        tx.put(key, book)


def duties(tx, site, person, days):
    """Published shifts of one person on these days."""
    groups = {}
    for day in days:
        groups.setdefault(str(rules.monday(as_date(day))), []).append(day)
    limit = max([*weeks.asks(tx, site)["published"].values(), ""])
    groups = {k: v for k, v in groups.items() if k <= limit}
    tx.prefetch([weeks.week_key(site, k) for k in groups])
    found = []
    for week, rows in groups.items():
        live = weeks.published(weeks.load(tx, site, week))
        mine = live.get(person["id"])
        for day in rows if mine else ():
            i = as_date(day).weekday()
            for key in rules.parts(mine["cells"][i]):
                found.append((day, key, mine, live, i))
    return found


def uncovered(tx, site, book, person, row, now):
    """Shifts that would be short of people while this person is away."""
    days = [x for x in span(row["from"], row["through"]) if x >= str(now.date())]
    if row["half"] or not days:
        return []
    found = []
    planned = duties(tx, site, person, days)
    leave = weeks.away(tx, site, days) if planned else {}
    for day, key, mine, live, i in planned:
        group = book["teams"].get(mine["team"], dict(need={}, needOff={}))
        need = rules.needed(group, day, book["rules"], book["holidays"]).get(key, 1)
        have = sum(
            key in rules.parts(x["cells"][i])
            and x["team"] == mine["team"]
            and pid != person["id"]
            and not weeks.whole(leave.get(pid, {}).get(day))
            for pid, x in live.items()
        )
        if have < need:
            shift = mine["shifts"][key]
            found.append(
                dict(
                    team=mine["team"],
                    date=day,
                    shift=key,
                    name=shift["name"],
                    starts=shift["starts"],
                    ends=shift["ends"],
                    short=need - have,
                )
            )
    return found


def approve(tx, actor, plan, site, book, now, person, row, note=""):
    if doctor(tx, person) and not row["half"]:
        dates, waiting = booked(
            tx, plan, site, person, row["from"], row["through"], now
        )
        check(
            not waiting,
            "Patients are waiting for this doctor today. Finish or move them first.",
        )
        check(
            not dates,
            "Move or cancel the bookings first on " + ", ".join(dates[:5]) + ".",
        )
    row.update(
        state="Approved",
        decided=dict(at=now.isoformat()[:16], by=actor["name"], note=note),
    )
    open_shifts = uncovered(tx, site, book, person, row, now)
    mark_days(tx, site, person, row, span(row["from"], row["through"]))
    if doctor(tx, person):
        close_duties(tx, plan, site, person, row, now)
    return open_shifts


def mine_or_led(tx, actor, book, mine, held, d, need_lead=False):
    """Oneself, or someone in a team this person leads."""
    key = d.get("person") or actor["id"]
    if key == actor["id"] and key not in book["people"]:
        check(False, "You are not on this roster yet. Ask your facility manager.", 403)
    person = setup.someone(tx, book, key)
    lead = "lead" in held and setup.leads(mine, person["team"])
    check(
        lead or (person["id"] == actor["id"] and not need_lead),
        "You do not lead this team.",
        403,
    )
    return person, lead


def ask(tx, actor, plan, site, book, now, mine, held, d):
    """A request by the person, or leave that a lead records for them."""
    person, lead = mine_or_led(tx, actor, book, mine, held, d)
    self_ = person["id"] == actor["id"]
    year, record, row = request(tx, site, book, now, person, d)
    if not self_ or ("manage" in held and d.get("approve") is True):
        row["entered"] = actor["name"]
        open_shifts = approve(tx, actor, plan, site, book, now, person, row)
        tx.put(own_key(site, person["id"], year), record)
        board.open_covers(tx, site, now, open_shifts, person)
        weeks.tell(tx, book, actor, {person["id"]}, now)
        return dict(id=row["id"], state="Approved", uncovered=len(open_shifts))
    tx.put(own_key(site, person["id"], year), record)
    board.put(
        tx,
        site,
        now,
        dict(row, kind="leave", person=person["id"], team=person["team"], year=year),
    )
    return dict(id=row["id"], state="Asked")


def decide(tx, actor, plan, site, book, now, mine, held, d):
    entry = board.find(tx, site, d.get("id"), "leave")
    person = setup.member(tx, book["people"][entry["person"]])
    check(setup.leads(mine, person["team"]), "You do not lead this team.", 403)
    check(
        person["id"] != actor["id"] or "manage" in held,
        "Another lead or a facility manager decides about your own leave.",
        403,
    )
    record = own(tx, site, person["id"], entry["year"])
    row = record["rows"][entry["id"]]
    note = string(d.get("note", ""), 200, True)
    open_shifts = []
    if d.get("ok") is True:
        open_shifts = approve(tx, actor, plan, site, book, now, person, row, note)
    else:
        require(note, "Say why, so the person can plan.")
        row.update(
            state="Refused",
            decided=dict(at=now.isoformat()[:16], by=actor["name"], note=note),
        )
    tx.put(own_key(site, person["id"], entry["year"]), record)
    board.drop(tx, site, now, entry["id"])
    board.open_covers(tx, site, now, open_shifts, person)
    weeks.tell(tx, book, actor, {person["id"]}, now)
    return dict(state=row["state"], uncovered=len(open_shifts))


def cancel(tx, actor, plan, site, book, now, mine, held, d):
    """Withdraw a request, cancel leave, or end it early."""
    person, lead = mine_or_led(tx, actor, book, mine, held, d)
    year = d.get("year")
    require(type(year) is int and 2020 <= year <= 2200, "Refresh the page.")
    record = own(tx, site, person["id"], year)
    row = record["rows"].get(ref(d.get("id")))
    check(row and row["state"] in ("Asked", "Approved"), "This leave has changed.")
    today = str(now.date())
    if row["state"] == "Asked":
        row["state"] = "Withdrawn"
        board.drop(tx, site, now, row["id"])
    else:
        last = str(as_date(d["last"])) if d.get("last") else ""
        check(
            not last or row["from"] <= last < row["through"],
            "Choose a last day within this leave.",
        )
        check(
            lead or row["from"] > today,
            "This leave has started. Ask your roster lead to change it.",
            403,
        )
        days = [x for x in span(row["from"], row["through"]) if x > last]
        mark_days(tx, site, person, row, days, True)
        if last:
            kept = counted(book, person, span(row["from"], last))
            row.update(through=last, days=len(kept))
        else:
            row["state"] = "Cancelled"
        row["changed"] = dict(at=now.isoformat()[:16], by=actor["name"])
        for x in plan.get("away", {}).get(person["id"], []):
            if x["id"] == row["id"]:
                x["through"] = last or "0000"
                touch(tx, plan, now)
                break
        board.close_covers(tx, site, now, person["id"], days)
    tx.put(own_key(site, person["id"], year), record)
    weeks.tell(tx, book, actor, {person["id"]}, now)
    return dict(state=row["state"])


def credit(tx, actor, plan, site, book, now, mine, held, d):
    """Opening balance, leave earned by extra duty, or a correction."""
    person, _ = mine_or_led(tx, actor, book, mine, held, d, True)
    check(
        person["id"] != actor["id"] or "manage" in held,
        "Another lead or a facility manager changes your own balance.",
        403,
    )
    kind = setup.pick(book["kinds"], d.get("leave"), "Leave type")
    added = halves(d.get("days"))
    require(added, "Enter the number of days.")
    year = year_of(now.date(), book)
    record = own(tx, site, person["id"], year)
    check(len(record["credit"]) < 100, "Too many corrections in this leave year.")
    record["credit"].append(
        dict(
            leave=kind["id"],
            days=number(added),
            note=string(d.get("note"), 120),
            at=now.isoformat()[:16],
            by=actor["name"],
        )
    )
    tx.put(own_key(site, person["id"], year), record)


def view(tx, actor, site, book, now, mine, held, d):
    """One person's leave in one leave year."""
    person, lead = mine_or_led(tx, actor, book, mine, held, d)
    this = year_of(now.date(), book)
    year = d.get("year", this)
    require(type(year) is int and abs(year - this) <= 5, "Choose a recent leave year.")
    record = own(tx, site, person["id"], year)
    names = {k: x["name"] for k, x in book["kinds"].items()}
    return dict(
        id=person["id"],
        name=person["name"],
        year=year,
        label=str(year)
        if book["rules"]["year"] == 1
        else f"{year}–{(year + 1) % 100:02}",
        current=this,
        lead=lead,
        me=person["id"] == actor["id"],
        balances=balances(book, record),
        rows=[
            dict(
                x,
                name=names.get(x["leave"], "Leave"),
                # Leave that has started is changed by the lead.
                can=x["state"] == "Asked"
                or (x["state"] == "Approved" and (lead or x["from"] > str(now.date()))),
            )
            for x in sorted(
                record["rows"].values(),
                key=lambda x: (x["from"], x["at"]),
                reverse=True,
            )
        ],
        credit=[
            dict(x, name=names.get(x["leave"], "Leave"))
            for x in reversed(record["credit"])
        ],
    )


def soon(tx, site, book, mine, now, length=30):
    """Who is away in the coming weeks, for the teams this person leads."""
    days = [str(now.date() + timedelta(days=i)) for i in range(length)]
    found = []
    leave = weeks.away(tx, site, days)
    for person in setup.people(tx, book):
        if not setup.leads(mine, person["team"]):
            continue
        last = None
        for i, day in enumerate(days):
            kind = leave.get(person["id"], {}).get(day)
            if not kind:
                last = None
            elif last and last["kind"] == kind:
                last["through"] = day
            else:
                last = {
                    "name": person["name"],
                    "team": person["team"],
                    "kind": kind,
                    "text": weeks.leave_text(book, kind, True),
                    "from": day,
                    "through": day,
                }
                found.append(last)
    return sorted(found, key=lambda x: (x["from"], x["name"].casefold()))


ACTIONS = {
    "leave-ask": ask,
    "leave-decide": decide,
    "leave-cancel": cancel,
    "leave-credit": credit,
}
