"""One person's own page, the monthly register, and what waits for an answer."""

from calendar import monthrange
from datetime import timedelta

from backend.clinical.records import as_date
from backend.housekeeping.waste import month_of
from backend.rota import attendance, board, leave, rules, setup, weeks
from backend.safety.register import names


def shift_row(x):
    return {k: x[k] for k in ("id", "name", "code", "starts", "ends", "call")}


def mine(tx, actor, plan, site, book, now, d):
    """Two weeks of one person, with everything they can ask for."""
    me = actor["id"]
    person = setup.someone(tx, book, me)
    first = weeks.chosen(d.get("week"), now)
    shown = [first, str(as_date(first) + timedelta(days=7))]
    days = [x for w in shown for x in rules.week_days(w)]
    tx.prefetch([weeks.week_key(site, x) for x in shown])
    away = weeks.away(tx, site, days)
    duty = weeks.outpatient(tx, plan, site, days).get(me, [[] for _ in days])
    live = [weeks.published(weeks.load(tx, site, x)) for x in shown]
    rows, team = [], {}
    for i, day in enumerate(days):
        x = live[i // 7].get(me)
        cell = x["cells"][i % 7] if x else ""
        rows.append(
            dict(
                date=day,
                off=cell == rules.OFF,
                shifts=[
                    shift_row(x["shifts"][k])
                    for k in rules.parts(cell)
                    if k in x["shifts"]
                ],
                leave=weeks.leave_text(book, away.get(me, {}).get(day), True),
                whole=weeks.whole(away.get(me, {}).get(day)),
                duty=duty[i],
                holiday=book["holidays"].get(day, ""),
            )
        )
    for n, people in enumerate(live):
        for pid, x in people.items():
            if x["team"] != person["team"] or pid == me:
                continue
            row = team.setdefault(
                pid,
                dict(
                    id=pid,
                    name=x["name"],
                    login=book["people"].get(pid, {}).get("login", False),
                    days={},
                ),
            )
            for i, cell in enumerate(x["cells"]):
                day = days[n * 7 + i]
                if not weeks.whole(away.get(pid, {}).get(day)):
                    found = [
                        shift_row(x["shifts"][k])
                        for k in rules.parts(cell)
                        if k in x["shifts"]
                    ]
                    if found:
                        row["days"][day] = found
    record = leave.own(tx, site, me, leave.year_of(now.date(), book))

    def could_take(x):
        """Not their own shift, and not a day on which they are away."""
        day = as_date(x["date"])
        record = weeks.load(tx, site, str(rules.monday(day)))
        own = weeks.published(record).get(me, {}).get("cells", weeks.EMPTY)
        gone = weeks.away(tx, site, [x["date"]]).get(me, {}).get(x["date"])
        return x["shift"] not in rules.parts(own[day.weekday()]) and not weeks.whole(
            gone
        )

    def wanted(x):
        if x["kind"] == "cover":
            return x["team"] == person["team"] and could_take(x)
        if x["kind"] == "swap":
            return me in (x["person"], x["to"])
        return x["person"] == me

    done = [
        board.label(tx, book, x)
        for x in weeks.asks(tx, site).get("done", [])
        if x["kind"] == "swap" and me in (x["person"], x["to"])
    ]
    return dict(
        me=me,
        today=str(now.date()),
        now=now.isoformat()[:16],
        week=first,
        days=rows,
        published=[me in x for x in live],
        team=sorted(team.values(), key=lambda x: x["name"].casefold()),
        open=board.listed(tx, site, book, now, wanted),
        done=done[:5],
        balances=leave.balances(book, record),
        kinds=[dict(id=x["id"], name=x["name"]) for x in setup.ordered(book["kinds"])],
        sign=attendance.today(tx, site, book, me, now)
        if book["rules"]["sign"]
        else None,
        approve=book["rules"]["approve"],
    )


def month(tx, site, book, now, led, d):
    """Hours, attendance and leave of a month, for the teams this person leads."""
    chosen = month_of(d.get("month"), now)
    today = str(now.date())
    last = (
        now.day
        if chosen == today[:7]
        else monthrange(int(chosen[:4]), int(chosen[5:]))[1]
    )
    days = [f"{chosen}-{n:02}" for n in range(1, last + 1)]
    duties, away = attendance.planned(tx, site, days)
    tx.prefetch([attendance.day_key(site, x) for x in days])
    teams = {x["id"]: x["name"] for x in book["teams"].values()}
    rows = {}

    def row(pid):
        if pid not in rows:
            x = setup.member(tx, book["people"][pid])
            rows[pid] = dict(
                id=pid,
                name=x["name"],
                code=x["code"],
                post=x["post"],
                team=x["team"],
                teamName=teams.get(x["team"], ""),
                leave={},
                **{
                    k: 0
                    for k in (
                        "planned plannedMinutes present worked late lateMinutes early "
                        "absent missing open over nights off extra holiday calls"
                    ).split()
                },
            )
        return rows[pid]

    for day in days:
        record = tx.get(attendance.day_key(site, day), {})
        for pid in {*duties[day], *record, *(k for k, v in away.items() if day in v)}:
            person = book["people"].get(pid)
            if not person or not setup.leads(led, person["team"]):
                continue
            x = duties[day].get(pid, dict(cell="", shifts={}))
            kind = away.get(pid, {}).get(day)
            entry = attendance.entry_of(tx, site, day, pid)
            found = attendance.judge(
                x["cell"], x["shifts"], kind, entry, day, now, book["rules"]
            )
            r = row(pid)
            if kind and leave.counted(book, person, [day]):
                key = kind.partition(":")[0]
                r["leave"][key] = r["leave"].get(key, 0) + (1 if ":" in kind else 2)
            state = found["state"]
            if found["plan"] and not weeks.whole(kind):
                r["planned"] += 1
                r["plannedMinutes"] += found["planned"]
                r["absent"] += state == "Absent"
                r["missing"] += state == "Not recorded" and found["ended"]
            if entry["times"]:
                r["present"] += 1
                r["worked"] += found["worked"]
                r["over"] += found["over"]
                r["late"] += bool(found["late"])
                r["lateMinutes"] += found["late"]
                r["early"] += bool(found["early"])
                r["open"] += state == "No sign-out"
                r["nights"] += found["night"]
                r["extra"] += state == "Extra duty"
                r["holiday"] += day in book["holidays"]
            r["off"] += x["cell"] == rules.OFF
            r["calls"] += any(
                x["shifts"][k]["call"]
                for k in rules.parts(x["cell"])
                if k in x["shifts"]
            )
    for r in rows.values():
        r["leave"] = {k: leave.number(v) for k, v in r["leave"].items()}
    used = {k for r in rows.values() for k in r["leave"]}
    return dict(
        month=chosen,
        rows=sorted(
            rows.values(),
            key=lambda x: (x["teamName"].casefold(), x["name"].casefold()),
        ),
        kinds=[
            dict(id=k, name=x["name"], paid=x["paid"])
            for k, x in book["kinds"].items()
            if k in used
        ],
        through=days[-1],
        limit=book["rules"]["day"],
    )


def requests(tx, site, book, now, led):
    """What a lead has to answer, and who is away soon."""
    return dict(
        open=board.listed(tx, site, book, now, lambda x: setup.leads(led, x["team"])),
        away=leave.soon(tx, site, book, led, now),
        done=[
            board.label(tx, book, x)
            for x in weeks.asks(tx, site).get("done", [])
            if setup.leads(led, x["team"])
        ][:20],
        people=[
            dict(id=x["id"], name=x["name"], team=x["team"])
            for x in setup.people(tx, book)
            if setup.leads(led, x["team"])
        ],
        kinds=[dict(id=x["id"], name=x["name"]) for x in setup.ordered(book["kinds"])],
    )


def pending(tx, actor, plan, now, add, locate):
    """Short entries for the list of pending actions."""
    today = str(now.date())
    for site, name in names(plan).items():
        book = tx.get(setup.book_key(site))
        if not book:
            continue
        held, led = setup.rights(actor, plan, site, now, book)
        me = book["people"].get(actor["id"], {})
        if "lead" not in held and not me.get("active"):
            continue
        locate(site, name)

        def task(
            title, subject, due, detail="", suffix="", urgent=False, tab="requests"
        ):
            add(
                "roster",
                site,
                title,
                subject,
                "Roster lead" if tab != "mine" else "",
                due,
                urgent,
                detail,
                suffix=suffix,
                tab=tab,
            )

        def dates(x):
            first, last = x["from"], x["through"]
            return first if first == last else f"{first} to {last}"

        for x in weeks.asks(tx, site)["open"].values():
            row = board.label(tx, book, x)
            leads = "lead" in held and setup.leads(led, x["team"])
            if x["kind"] == "leave":
                own = x["person"] == actor["id"] and "manage" not in held
                if leads and not own:
                    task(
                        "Leave request",
                        row["personName"],
                        x["from"],
                        f"{row['leaveName']} · {dates(x)}",
                        x["id"],
                        x["from"] <= today,
                    )
            elif x["date"] < today:
                continue
            elif x["kind"] == "swap":
                detail = f"{x['name']} · {x['date']}"
                if x["to"] == actor["id"] and not x["accepted"]:
                    task(
                        "A colleague asks you to swap",
                        row["personName"],
                        x["date"],
                        detail,
                        x["id"],
                        tab="mine",
                    )
                elif leads and x["accepted"]:
                    who = f"{row['personName']} and {row['toName']}"
                    task("Approve a shift swap", who, x["date"], detail, x["id"])
            elif leads:
                task(
                    "A shift needs someone",
                    f"{x['name']} · {row['teamName']}",
                    x["date"],
                    f"{len(x['offers'])} offered" if x["offers"] else "",
                    x["id"],
                    x["date"] == today,
                )
        # From Thursday, staff should already know next week.
        if "lead" in held and now.weekday() >= 3:
            done = weeks.asks(tx, site)["published"]
            this, coming = str(rules.monday(now.date())), board.next_week(now)
            late = [
                x["name"]
                for x in setup.ordered(book["teams"])
                if setup.leads(led, x["id"]) and this <= done.get(x["id"], "") < coming
            ]
            if late:
                task(
                    "Publish next week's roster",
                    ", ".join(late[:3]),
                    coming,
                    suffix="week",
                    tab="roster",
                )
