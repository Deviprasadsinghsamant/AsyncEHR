"""One week of duties: a working copy for the lead and the version staff can see.

Publishing keeps the names and times of that moment, so changing a shift later does
not rewrite the past. Days that are over can no longer change.
"""

from datetime import timedelta

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import as_date, check, integer, require
from backend.notifications.reminders import notify
from backend.rota import rules, setup
from backend.rota.rules import OFF, parts
from backend.safety.register import names
from backend.scheduling.roster import roster

AHEAD = 400
LOG = 300
EMPTY = [""] * 7


def week_key(site, week):
    return f"rota-week-{site}-{week}"


def asks_key(site):
    return "rota-asks-" + site


def asks(tx, site):
    """Open requests, and the last week published for each team."""
    return tx.get(asks_key(site)) or dict(open={}, published={})


def away_key(site, day):
    return f"rota-away-{site}-{day[:7]}"


def chosen(value, now):
    """The Monday of a week within a year or so of today."""
    day = as_date(value) if value else now.date()
    require(
        abs((day - now.date()).days) <= AHEAD, "Choose a week within a year of today."
    )
    return str(rules.monday(day))


def previous(week):
    return str(as_date(week) - timedelta(days=7))


def load(tx, site, week):
    return tx.get(week_key(site, week)) or dict(version=0, draft={}, live={}, log=[])


def away(tx, site, days):
    """Approved leave as person, day and leave type. Half days end in first or second."""
    found = {}
    wanted = set(days)
    keys = sorted({away_key(site, x) for x in days})
    tx.prefetch(keys)
    for key in keys:
        for pid, rows in tx.get(key, {}).items():
            for day, kind in rows.items():
                if day in wanted:
                    found.setdefault(pid, {})[day] = kind
    return found


def whole(value):
    """A half day of leave does not empty the day."""
    return bool(value) and ":" not in value


def present(cells, days, leave):
    return ["" if whole(leave.get(x)) else c for c, x in zip(cells, days)]


def published(record):
    """Every published person of a week, with the shifts as they were then."""
    return {
        pid: dict(x["people"][pid], id=pid, team=team, cells=cells, shifts=x["shifts"])
        for team, x in record["live"].items()
        for pid, cells in x["cells"].items()
    }


def working(record, live, pid):
    return list(record["draft"].get(pid) or live.get(pid, {}).get("cells") or EMPTY)


def active(book):
    return {k: x for k, x in book["shifts"].items() if x["active"]}


def outpatient(tx, plan, site, days):
    """Consulting hours from Team & services, so nobody enters them twice."""
    found = {}
    if not plan.get("outpatientV2"):
        return found
    for i, day in enumerate(days):
        for x in roster(tx, as_date(day), dict(role="Reception")).values():
            if x["facility"] == site and x["state"] in ("Active", "On leave"):
                rows = found.setdefault(x["providerId"], [[] for _ in days])
                rows[i].append(
                    dict(
                        opens=x["opens"],
                        closes=x["closes"],
                        room=x["roomName"],
                        away=x["state"] == "On leave",
                    )
                )
    for rows in found.values():
        for row in rows:
            row.sort(key=lambda x: x["opens"])
    return found


def elsewhere(tx, plan, site, week, people):
    """Published duties of the same people at the clinic's other facilities."""
    found = {}
    sites = {k: v for k, v in names(plan).items() if k != site}
    tx.prefetch([setup.book_key(k) for k in sites])
    wanted = {x["id"] for x in people if x["login"]}
    shared = [
        k
        for k in sites
        if wanted & set((tx.get(setup.book_key(k)) or setup.blank())["people"])
    ]
    tx.prefetch([week_key(k, week) for k in shared])
    for k in shared:
        for pid, x in published(load(tx, k, week)).items():
            if pid in wanted:
                for start, end, day, shift in rules.spans(x["cells"], x["shifts"]):
                    if not shift["call"]:
                        found.setdefault(pid, []).append((start, end, day, sites[k]))
    return found


def problems(tx, plan, site, book, week, people, cells, leave):
    """What the limits say about one week of these people."""
    earlier = previous(week)
    before = load(tx, site, earlier)
    live = published(before)
    # Past days may still use the times a shift had when they were published.
    shifts = {}
    for record in (before, load(tx, site, week)):
        for x in record["live"].values():
            shifts.update(x["shifts"])
    shifts.update(book["shifts"])
    days, old = rules.week_days(week), rules.week_days(earlier)
    other = elsewhere(tx, plan, site, week, people)
    found = []
    for p in people:
        off = leave.get(p["id"], {})
        last = present(working(before, live, p["id"]), old, off)
        now = present(cells[p["id"]], days, off)
        rows = rules.review(last, now, shifts, book["rules"], p["evenings"])
        for start, end, _, shift in rules.spans(now, shifts):
            for a, b, day, name in other.get(p["id"], []):
                if not shift["call"] and start < b and a < end:
                    text = f"Also on duty at {name} on {rules.NAMES[day]}."
                    rows.insert(0, dict(day=day, kind="clash", text=text))
        found += [dict(x, person=p["id"], name=p["name"]) for x in rows]
    return found


def team_of(book, held, mine, d, me):
    """The team asked for, or the one that matters most to this person."""
    if d.get("team"):
        return setup.pick(book["teams"], d["team"], "Team")["id"]
    own = book["people"].get(me, {})
    known = [x["id"] for x in setup.ordered(book["teams"])]
    first = [x for x in known if "lead" in held and setup.leads(mine, x)]
    if own.get("active") and own["team"] in known:
        if not first or own["team"] in first:
            return own["team"]
    return (first or known or [""])[0]


def view(tx, actor, plan, site, book, now, held, mine, d):
    week = chosen(d.get("week"), now)
    days = rules.week_days(week)
    team = team_of(book, held, mine, d, actor["id"])
    lead = "lead" in held and setup.leads(mine, team)
    tx.prefetch([week_key(site, week), week_key(site, previous(week))])
    record = load(tx, site, week)
    live = published(record)
    span = days if not lead else rules.week_days(previous(week)) + days
    leave = away(tx, site, span)
    duty = outpatient(tx, plan, site, days)
    group = book["teams"].get(team) or dict(id="", name="", need={}, needOff={})
    status = record["live"].get(team)
    if lead:
        people = setup.people(tx, book, team)
        cells = {p["id"]: working(record, live, p["id"]) for p in people}
        shifts = active(book)
    else:
        people = sorted(
            (x for x in live.values() if x["team"] == team),
            key=lambda x: (x["name"].casefold(), x["id"]),
        )
        cells = {p["id"]: p["cells"] for p in people}
        shifts = status["shifts"] if status else {}
    # Days that are over may still use the times a shift had then.
    shown = dict(status["shifts"] if status else {}) | shifts
    waiting = {}
    if lead:
        for x in asks(tx, site)["open"].values():
            if x["kind"] == "leave":
                for day in days:
                    if x["from"] <= day <= x["through"]:
                        waiting.setdefault(x["person"], set()).add(day)
    rows = []
    for p in people:
        off = leave.get(p["id"], {})
        here = present(cells[p["id"]], days, off)
        rows.append(
            dict(
                id=p["id"],
                name=p["name"],
                post=p["post"],
                me=p["id"] == actor["id"],
                cells=cells[p["id"]],
                changed=lead
                and bool(status)
                and cells[p["id"]] != live.get(p["id"], {}).get("cells", EMPTY),
                leave=[
                    leave_text(book, off.get(x), lead or p["id"] == actor["id"])
                    for x in days
                ],
                asked=[x in waiting.get(p["id"], ()) for x in days],
                duty=duty.get(p["id"], [[] for _ in days]),
                minutes=sum(rules.work(x[3]) for x in rules.spans(here, shown)),
                evenings=p.get("evenings", True),
            )
        )
    result = dict(
        week=week,
        days=days,
        today=str(now.date()),
        version=record["version"],
        team=team,
        teamName=group["name"],
        teams=[
            dict(
                id=x["id"],
                name=x["name"],
                lead="lead" in held and setup.leads(mine, x["id"]),
            )
            for x in setup.ordered(book["teams"])
        ],
        lead=lead,
        shifts=[
            dict(x, minutes=rules.work(x), old=lead and x["id"] not in shifts)
            for x in sorted(
                shown.values(), key=lambda x: (x["call"], x["starts"], x["id"])
            )
        ],
        holidays={k: v for k, v in book["holidays"].items() if k in days},
        rows=rows,
        published=dict(at=status["at"], by=status["by"]) if status else None,
    )
    if lead:
        at_work = [
            present(cells[p["id"]], days, leave.get(p["id"], {})) for p in people
        ]
        gone = set(live) - {p["id"] for p in people}
        result.update(
            # Someone who left the team still holds published duties.
            changed=any(x["changed"] for x in rows)
            or any(live[x]["team"] == team for x in gone),
            need=[
                rules.needed(group, x, book["rules"], book["holidays"]) for x in days
            ],
            problems=problems(tx, plan, site, book, week, people, cells, leave),
            gaps=rules.gaps(
                group, at_work, days, shifts, book["rules"], book["holidays"]
            ),
            log=[x for x in reversed(record["log"]) if x["team"] == team][:60],
        )
    return result


def leave_text(book, value, full):
    """Colleagues see that someone is away, and never why."""
    if not value:
        return ""
    key, _, half = value.partition(":")
    name = book["kinds"].get(key, {}).get("name", "Leave") if full else "On leave"
    return name + (f" ({half} half)" if half else "")


def check_cell(value, old, shifts):
    if value == old:
        return value
    require(isinstance(value, str) and len(value) <= 40, "Check the shifts.")
    keys = parts(value)
    require(
        len(set(keys)) == len(keys) <= 3 and all(k in shifts for k in keys),
        "Choose up to three different active shifts for a day.",
    )
    require(
        sum(not shifts[k]["call"] for k in keys) <= 2,
        "One person can have two shifts and one on-call duty in a day.",
    )
    return "+".join(sorted(keys, key=lambda k: (shifts[k]["starts"], k))) or value


def begin(tx, site, book, now, mine, d):
    """The parts that every change to a week needs."""
    week = chosen(d.get("week"), now)
    team = setup.pick(book["teams"], d.get("team"), "Team")["id"]
    check(setup.leads(mine, team), "You do not lead this team.", 403)
    check(
        str(now.date()) <= rules.week_days(week)[6],
        "This week is over. Correct the attendance instead.",
    )
    record = load(tx, site, week)
    return week, team, record


def same(record, d):
    check(
        record["version"] == d.get("version"),
        "This roster changed on another screen. Refresh before saving.",
    )


def first_open(week, now):
    """The first day of this week that can still change."""
    return max(0, (now.date() - as_date(week)).days)


def keep(tx, site, week, record, live, rows):
    for pid, cells in rows.items():
        if cells == live.get(pid, {}).get("cells", EMPTY):
            record["draft"].pop(pid, None)
        else:
            record["draft"][pid] = cells
    record["version"] += 1
    tx.put(week_key(site, week), record)


def cells(tx, actor, plan, site, book, now, mine, d):
    """Save the working copy. Staff see nothing until it is published."""
    week, team, record = begin(tx, site, book, now, mine, d)
    same(record, d)
    given = d.get("rows")
    require(
        isinstance(given, dict) and 0 < len(given) <= setup.PEOPLE, "Nothing to save."
    )
    known = {p["id"] for p in setup.people(tx, book, team)}
    live, shifts, first = published(record), active(book), first_open(week, now)
    rows = {}
    for pid, values in given.items():
        check(pid in known, "This person is no longer in the team. Refresh the page.")
        require(isinstance(values, list) and len(values) == 7, "Check the week.")
        old = working(record, live, pid)
        rows[pid] = [
            old[i] if i < first else check_cell(x, old[i], shifts)
            for i, x in enumerate(values)
        ]
    keep(tx, site, week, record, live, rows)


def fill(tx, actor, plan, site, book, now, mine, d):
    """Fill empty days from each person's usual shift, or until every shift is staffed."""
    week, team, record = begin(tx, site, book, now, mine, d)
    same(record, d)
    require(d.get("mode") in ("usual", "needed"), "Choose how to fill the roster.")
    days, first = rules.week_days(week), first_open(week, now)
    people = setup.people(tx, book, team)
    live, shifts = published(record), active(book)
    group = book["teams"][team]
    now_cells = {p["id"]: working(record, live, p["id"]) for p in people}
    if d["mode"] == "usual":
        check(
            any(p["usual"] or p["off"] for p in people),
            "Nobody in this team has a usual shift yet. Add it in Settings → People.",
        )
        rows = {}
        for p in people:
            old = now_cells[p["id"]]
            found = rules.usual(p, old, days, group, book["rules"], book["holidays"])
            rows[p["id"]] = [old[i] if i < first else found[i] for i in range(7)]
    else:
        check(
            group["need"] or group["needOff"],
            "Enter how many people each shift of this team needs, in Settings → Teams.",
        )
        earlier = previous(week)
        before = load(tx, site, earlier)
        old_live, old_days = published(before), rules.week_days(earlier)
        leave = away(tx, site, old_days + days)
        rows = rules.suggest(
            people,
            {
                p["id"]: present(
                    working(before, old_live, p["id"]),
                    old_days,
                    leave.get(p["id"], {}),
                )
                for p in people
            },
            now_cells,
            {
                p["id"]: [whole(leave.get(p["id"], {}).get(x)) for x in days]
                for p in people
            },
            days,
            group,
            shifts,
            book["rules"],
            book["holidays"],
            first,
        )
    check(rows != now_cells, "There was nothing to fill.")
    keep(tx, site, week, record, live, rows)


def revert(tx, actor, plan, site, book, now, mine, d):
    """Go back to what staff can see."""
    week, team, record = begin(tx, site, book, now, mine, d)
    same(record, d)
    gone = [p["id"] for p in setup.people(tx, book, team) if p["id"] in record["draft"]]
    check(gone, "There are no changes to undo.")
    for pid in gone:
        del record["draft"][pid]
    record["version"] += 1
    tx.put(week_key(site, week), record)


def turned(cell, turn, steps, shifts):
    """The same day some weeks later, with rotating shifts moved on."""
    keys = [
        turn[(turn.index(k) + steps) % len(turn)] if k in turn else k
        for k in parts(cell)
    ]
    keys = [k for k in dict.fromkeys(keys) if k in shifts]
    return OFF if cell == OFF else "+".join(keys)


def copy(tx, actor, plan, site, book, now, mine, d):
    """Repeat this week in the next ones, and move shifts on when they rotate."""
    week = chosen(d.get("week"), now)
    team = setup.pick(book["teams"], d.get("team"), "Team")["id"]
    check(setup.leads(mine, team), "You do not lead this team.", 403)
    count = integer(d.get("weeks"), 6)
    turn, shifts = d.get("turn", []), active(book)
    require(
        isinstance(turn, list)
        and len(turn) != 1
        and len(set(turn)) == len(turn)
        and all(k in shifts for k in turn),
        "Choose at least two active shifts that take turns.",
    )
    people = setup.people(tx, book, team)
    weeks = [str(as_date(week) + timedelta(days=7 * n)) for n in range(1, count + 1)]
    weeks = [x for x in weeks if rules.week_days(x)[6] >= str(now.date())]
    check(weeks, "Those weeks are already over.")
    tx.prefetch([week_key(site, x) for x in (week, *weeks)])
    source = load(tx, site, week)
    live = published(source)
    base = {p["id"]: working(source, live, p["id"]) for p in people}
    check(any(any(x) for x in base.values()), "This week has no duties to copy.")
    for target in weeks:
        steps = (as_date(target) - as_date(week)).days // 7
        record = load(tx, site, target)
        there, first = published(record), first_open(target, now)
        rows = {}
        for pid, cells in base.items():
            old = working(record, there, pid)
            rows[pid] = [
                old[i]
                if i < first or (old[i] and d.get("replace") is not True)
                else turned(x, turn, steps, shifts)
                for i, x in enumerate(cells)
            ]
        keep(tx, site, target, record, there, rows)
    return dict(weeks=weeks)


def frozen(cell, old, new):
    """Keep the times of a past day when the shift has changed since."""
    times = ("starts", "ends", "rest", "call")
    keys, extra = [], {}
    for k in parts(cell):
        then, today = old.get(k), new.get(k)
        if then and today and any(then[x] != today[x] for x in times):
            n = 1
            while f"{k}~{n}" in old and old[f"{k}~{n}"] != dict(then, id=f"{k}~{n}"):
                n += 1
            k = f"{k}~{n}"
            extra[k] = dict(then, id=k)
        elif then and not today:
            extra[k] = then
        keys.append(k)
    return cell if cell in ("", OFF) else "+".join(keys), extra


def record_change(record, team, actor, now, changes):
    """Only changes after the first publication, which is what staff ask about."""
    record["log"] = (
        record["log"]
        + [
            dict(team=team, at=now.isoformat()[:16], by=actor["name"], **x)
            for x in changes
        ]
    )[-LOG:]


def words(cell, shifts):
    if cell in ("", OFF):
        return "Day off" if cell else "Nothing"
    return " and ".join(shifts[k]["name"] if k in shifts else "?" for k in parts(cell))


def publish(tx, actor, plan, site, book, now, mine, d):
    week, team, record = begin(tx, site, book, now, mine, d)
    same(record, d)
    days, first = rules.week_days(week), first_open(week, now)
    people = setup.people(tx, book, team)
    live, shifts = published(record), active(book)
    wanted = {p["id"]: working(record, live, p["id"]) for p in people}
    check(any(any(x) for x in wanted.values()), "Add duties before you publish.")
    leave = away(tx, site, rules.week_days(previous(week)) + days)
    clash = [
        x
        for x in problems(tx, plan, site, book, week, people, wanted, leave)
        if x["kind"] == "clash" and x["day"] >= first
    ]
    check(not clash, f"{clash[0]['name']}: {clash[0]['text']}" if clash else "")
    old = record["live"].get(team)
    known = {p["id"]: dict(name=p["name"], post=p["post"]) for p in people}
    result, used = {}, {k: dict(x) for k, x in shifts.items()}
    for pid in {*known, *(old["cells"] if old else {})}:
        then = live.get(pid, {})
        row = list(wanted.get(pid, EMPTY))
        for i in range(first):
            row[i], extra = frozen(
                then.get("cells", EMPTY)[i], then.get("shifts", {}), shifts
            )
            used.update(extra)
        if any(row):
            result[pid] = row
            known.setdefault(
                pid, dict(name=then.get("name", ""), post=then.get("post", ""))
            )
    changes = []
    for pid in {*result, *(x for x, y in live.items() if y["team"] == team)}:
        then, row = live.get(pid, {}), result.get(pid, EMPTY)
        for i in range(first, 7):
            was = then.get("cells", EMPTY)[i]
            if was != row[i]:
                changes.append(
                    dict(
                        person=pid,
                        name=known.get(pid, then)["name"],
                        day=days[i],
                        was=words(was, then.get("shifts", {})),
                        now=words(row[i], used),
                    )
                )
    for other, x in record["live"].items():
        # Someone who changed teams is on one roster only.
        if other != team:
            for pid in result:
                x["cells"].pop(pid, None)
                x["people"].pop(pid, None)
    record["live"][team] = dict(
        at=now.isoformat()[:16],
        by=actor["name"],
        shifts=used,
        people={k: known[k] for k in result},
        cells=result,
    )
    for pid in wanted:
        record["draft"].pop(pid, None)
    if old:
        record_change(record, team, actor, now, changes)
    record["version"] += 1
    tx.put(week_key(site, week), record)
    board = asks(tx, site)
    if board["published"].get(team, "") < week:
        board["published"][team] = week
        tx.put(asks_key(site), board)
    tell(tx, book, actor, {x["person"] for x in changes}, now)


def tell(tx, book, actor, people, now):
    """A phone alert that says only that there is something new."""
    for pid in sorted(people):
        row = book["people"].get(pid, {})
        if row.get("login") and pid != actor["id"]:
            notify(tx, "staff-" + pid, "update", now)


def on_now(tx, plan, site, book, now):
    """Who is on duty or on call at this moment, for everyone who works here."""
    today = now.date()
    minute = now.hour * 60 + now.minute
    days = [str(today - timedelta(days=1)), str(today)]
    weeks = {x: str(rules.monday(as_date(x))) for x in days}
    tx.prefetch([week_key(site, x) for x in set(weeks.values())])
    leave = away(tx, site, days)
    found = {}
    for back, day in ((1, days[0]), (0, days[1])):
        for pid, x in published(load(tx, site, weeks[day])).items():
            if whole(leave.get(pid, {}).get(day)):
                continue
            cell = x["cells"][as_date(day).weekday()]
            for start, end, _, shift in rules.spans([cell], x["shifts"]):
                if start <= minute + back * rules.DAY < end:
                    found[pid, shift["call"]] = dict(
                        id=pid,
                        name=x["name"],
                        post=x["post"],
                        team=x["team"],
                        shift=shift["name"],
                        until=shift["ends"],
                        call=shift["call"],
                    )
    clinic = outpatient(tx, plan, site, [days[1]])
    accounts = setup.accounts(tx)
    for pid, rows in clinic.items():
        for x in rows[0]:
            if (
                not x["away"]
                and x["opens"] <= now.isoformat()[11:16] < x["closes"]
                and (pid, False) not in found
                and accounts.get(pid, {}).get("role") in CLINICIANS
            ):
                found[pid, False] = dict(
                    id=pid,
                    name=accounts[pid]["name"],
                    post=accounts[pid]["role"],
                    team="",
                    shift=f"Outpatients · {x['room']}",
                    until=x["closes"],
                    call=False,
                )
    teams = {x["id"]: x["name"] for x in book["teams"].values()}
    return dict(
        at=now.isoformat()[:16],
        people=sorted(
            (
                dict(
                    x,
                    team=teams.get(x["team"], "Outpatients"),
                    phone=book["people"].get(x["id"], {}).get("phone", ""),
                )
                for x in found.values()
            ),
            key=lambda x: (x["call"], x["team"].casefold(), x["name"].casefold()),
        ),
    )


ACTIONS = dict(cells=cells, fill=fill, revert=revert, copy=copy, publish=publish)
