"""Open requests of one facility: leave, shift swaps and shifts that need someone."""

from datetime import timedelta

from backend.clinical.records import as_date, check, integer, ref, string, uid
from backend.rota import rules, setup, weeks

OPEN = 150
DONE = 80


def tidy(book, now):
    """Requests about a day that has passed close themselves. Leave waits for an answer."""
    today = str(now.date())
    for key, x in list(book["open"].items()):
        if x["kind"] != "leave" and x["date"] < today:
            finish(book, now, key, "Expired", "")


def finish(book, now, key, state, by, note=""):
    row = book["open"].pop(key)
    if row["kind"] != "leave":
        done = dict(row, state=state, by=by, note=note, closed=now.isoformat()[:16])
        done.pop("offers", None)
        book["done"] = [done, *book.get("done", [])][:DONE]


def save(tx, site, book, now):
    tidy(book, now)
    tx.put(weeks.asks_key(site), book)


def put(tx, site, now, row):
    book = weeks.asks(tx, site)
    check(
        len(book["open"]) < OPEN,
        "Too many open requests. Ask your lead to answer them.",
    )
    book["open"][row["id"]] = row
    save(tx, site, book, now)


def find(tx, site, key, *kinds):
    row = weeks.asks(tx, site)["open"].get(ref(key))
    check(
        row and row["kind"] in kinds,
        "This request was already answered. Refresh the page.",
    )
    return row


def drop(tx, site, now, key, state="", by="", note=""):
    book = weeks.asks(tx, site)
    if key in book["open"]:
        finish(book, now, key, state, by, note)
    save(tx, site, book, now)


def open_covers(tx, site, now, shifts, person=None):
    """Ask the team to fill shifts. One entry for each shift of a day."""
    if not shifts:
        return
    book = weeks.asks(tx, site)
    for x in shifts:
        old = next(
            (
                y
                for y in book["open"].values()
                if y["kind"] == "cover"
                and all(y[k] == x[k] for k in ("team", "date", "shift"))
            ),
            None,
        )
        if old:
            old["short"] = x["short"]
        elif len(book["open"]) < OPEN:
            key = uid()
            book["open"][key] = dict(
                x,
                id=key,
                kind="cover",
                person=person["id"] if person else "",
                at=now.isoformat()[:16],
                offers=[],
            )
    save(tx, site, book, now)


def close_covers(tx, site, now, pid, days):
    """The person is back, so nobody has to take these shifts."""
    book = weeks.asks(tx, site)
    gone = [
        k
        for k, x in book["open"].items()
        if x["kind"] == "cover" and x["person"] == pid and x["date"] in days
    ]
    if gone:
        for key in gone:
            finish(book, now, key, "No longer needed", "")
        save(tx, site, book, now)


def duty(tx, site, pid, day, key, now):
    """A published shift of this person that has not started."""
    day = str(as_date(day))
    week = str(rules.monday(as_date(day)))
    x = weeks.published(weeks.load(tx, site, week)).get(pid)
    check(
        x and key in rules.parts(x["cells"][as_date(day).weekday()]),
        "This shift is no longer on the roster. Refresh the page.",
    )
    shift = x["shifts"][key]
    check(
        f"{day}T{shift['starts']}" > now.isoformat()[:16],
        "This shift has already started.",
    )
    leave = weeks.away(tx, site, [day]).get(pid, {}).get(day)
    check(not weeks.whole(leave), "This person is on leave that day.")
    return dict(
        date=day,
        shift=key,
        name=shift["name"],
        starts=shift["starts"],
        ends=shift["ends"],
        team=x["team"],
    )


def moves(row, to=""):
    """What a request changes: day, person, shift to take away, shift to add."""
    if row["kind"] == "cover":
        return [(row["date"], to, "", row["shift"])]
    found = [
        (row["date"], row["person"], row["shift"], ""),
        (row["date"], row["to"], "", row["shift"]),
    ]
    if row["take"]:
        t = row["take"]
        found += [
            (t["date"], row["to"], t["shift"], ""),
            (t["date"], row["person"], "", t["shift"]),
        ]
    return found


def changed(cell, out, into, shifts):
    keys = [k for k in rules.parts(cell) if k != out]
    if into:
        check(into not in keys, "This person already has that shift.")
        keys.append(into)
    return "+".join(sorted(keys, key=lambda k: (shifts[k]["starts"], k)))


def trial(tx, plan, site, book, steps, now):
    """The published weeks after a change, and the limits it would newly break."""
    groups = {}
    for step in steps:
        groups.setdefault(str(rules.monday(as_date(step[0]))), []).append(step)
    result, found = {}, []
    for week, rows in sorted(groups.items()):
        record = weeks.load(tx, site, week)
        live = weeks.published(record)
        people = [setup.someone(tx, book, k) for k in {x[1] for x in rows}]
        people.sort(key=lambda x: (x["name"].casefold(), x["id"]))
        old = {
            p["id"]: list(live.get(p["id"], {}).get("cells", weeks.EMPTY))
            for p in people
        }
        fresh = {k: list(v) for k, v in old.items()}
        shifts = dict(book["shifts"])
        for x in record["live"].values():
            shifts.update(x["shifts"])
        for day, pid, out, into in rows:
            i = as_date(day).weekday()
            fresh[pid][i] = changed(fresh[pid][i], out, into, shifts)
        leave = weeks.away(
            tx, site, rules.week_days(weeks.previous(week)) + rules.week_days(week)
        )
        for day, pid, _, into in rows:
            check(
                not into or not weeks.whole(leave.get(pid, {}).get(day)),
                "This person is on leave that day.",
            )
        before = [
            (x["person"], x["kind"], x["day"], x["text"])
            for x in weeks.problems(tx, plan, site, book, week, people, old, leave)
        ]
        found += [
            x
            for x in weeks.problems(tx, plan, site, book, week, people, fresh, leave)
            if (x["person"], x["kind"], x["day"], x["text"]) not in before
        ]
        result[week] = (record, live, people, old, fresh, shifts, rows)
    return result, found


def carry_out(tx, actor, plan, site, book, steps, now):
    """Change the published roster, and the working copy the same way."""
    result, found = trial(tx, plan, site, book, steps, now)
    clash = [x for x in found if x["kind"] == "clash"]
    check(not clash, f"{clash[0]['name']}: {clash[0]['text']}" if clash else "")
    for week, (record, live, people, old, fresh, shifts, rows) in result.items():
        days = rules.week_days(week)
        for p in people:
            pid = p["id"]
            team = live.get(pid, {}).get("team") or p["team"]
            group = record["live"].get(team)
            check(group, "Publish this week first.")
            group["cells"][pid] = fresh[pid]
            group["people"].setdefault(pid, dict(name=p["name"], post=p["post"]))
            for key in {k for x in fresh[pid] for k in rules.parts(x)}:
                group["shifts"].setdefault(key, dict(shifts[key]))
            weeks.record_change(
                record,
                team,
                actor,
                now,
                [
                    dict(
                        person=pid,
                        name=p["name"],
                        day=days[i],
                        was=weeks.words(old[pid][i], shifts),
                        now=weeks.words(fresh[pid][i], shifts),
                    )
                    for i in range(7)
                    if old[pid][i] != fresh[pid][i]
                ],
            )
            draft = record["draft"].get(pid)
            if draft:
                for day, who, out, into in rows:
                    i = as_date(day).weekday()
                    if who == pid and into not in rules.parts(draft[i]):
                        draft[i] = changed(draft[i], out, into, shifts)
                if draft == fresh[pid]:
                    del record["draft"][pid]
        record["version"] += 1
        tx.put(weeks.week_key(site, week), record)


def swap(tx, actor, plan, site, book, now, mine, held, d):
    """Ask a colleague in the same team to take a shift, or to exchange two."""
    me = book["people"].get(actor["id"])
    check(me and me["active"], "You are not on this roster.", 403)
    give = duty(tx, site, actor["id"], d.get("date"), d.get("shift"), now)
    other = setup.someone(tx, book, d.get("to"))
    check(
        other["login"] and other["id"] != actor["id"] and other["team"] == me["team"],
        "Choose a colleague in your team who has a login.",
    )
    take = None
    if d.get("take"):
        t = d["take"]
        check(isinstance(t, dict), "Choose the shift you would take.", 422)
        take = duty(tx, site, other["id"], t.get("date"), t.get("shift"), now)
    check(
        not any(
            x["kind"] == "swap"
            and x["person"] == actor["id"]
            and (x["date"], x["shift"]) == (give["date"], give["shift"])
            for x in weeks.asks(tx, site)["open"].values()
        ),
        "You already asked someone about this shift.",
    )
    row = dict(
        give,
        id=uid(),
        kind="swap",
        person=actor["id"],
        to=other["id"],
        take=take,
        team=me["team"],
        note=string(d.get("note", ""), 120, True),
        at=now.isoformat()[:16],
        accepted=False,
    )
    _, found = trial(tx, plan, site, book, moves(row), now)
    clash = [x for x in found if x["kind"] == "clash"]
    check(not clash, f"{clash[0]['name']}: {clash[0]['text']}" if clash else "")
    put(tx, site, now, row)
    weeks.tell(tx, book, actor, {other["id"]}, now)
    return dict(id=row["id"])


def still(tx, site, row, now):
    duty(tx, site, row["person"], row["date"], row["shift"], now)
    if row["take"]:
        duty(tx, site, row["to"], row["take"]["date"], row["take"]["shift"], now)


def answer(tx, actor, plan, site, book, now, mine, held, d):
    """The colleague says yes or no."""
    row = find(tx, site, d.get("id"), "swap")
    check(
        row["to"] == actor["id"] and not row["accepted"],
        "This request is not waiting for you.",
        403,
    )
    return settle(tx, actor, plan, site, book, now, row, d, book["rules"]["approve"])


def settle(tx, actor, plan, site, book, now, row, d, wait):
    both = {row["person"], row["to"]}
    if d.get("ok") is not True:
        note = string(d.get("note", ""), 120, True)
        drop(tx, site, now, row["id"], "Refused", actor["name"], note)
    else:
        still(tx, site, row, now)
        if wait:
            board = weeks.asks(tx, site)
            board["open"][row["id"]]["accepted"] = True
            save(tx, site, board, now)
            return dict(state="Waiting for approval")
        carry_out(tx, actor, plan, site, book, moves(row), now)
        drop(tx, site, now, row["id"], "Done", actor["name"])
    weeks.tell(tx, book, actor, both, now)
    return dict(state="Done" if d.get("ok") is True else "Refused")


def decide(tx, actor, plan, site, book, now, mine, held, d):
    """The lead approves a swap that both people want."""
    row = find(tx, site, d.get("id"), "swap")
    check(setup.leads(mine, row["team"]), "You do not lead this team.", 403)
    check(row["accepted"], "The colleague has not answered yet.")
    check(
        actor["id"] not in (row["person"], row["to"]) or "manage" in held,
        "Another lead or a facility manager decides about your own swap.",
        403,
    )
    return settle(tx, actor, plan, site, book, now, row, d, False)


def withdraw(tx, actor, plan, site, book, now, mine, held, d):
    row = find(tx, site, d.get("id"), "swap")
    check(row["person"] == actor["id"], "Only the person who asked can withdraw.", 403)
    drop(tx, site, now, row["id"], "Withdrawn", actor["name"])


def seek(tx, actor, plan, site, book, now, mine, held, d):
    """Ask the team to fill a shift that is short of people."""
    team = setup.pick(book["teams"], d.get("team"), "Team")
    check(setup.leads(mine, team["id"]), "You do not lead this team.", 403)
    day = str(as_date(d.get("date")))
    week = str(rules.monday(as_date(day)))
    group = weeks.load(tx, site, week)["live"].get(team["id"])
    check(group, "Publish this week first.")
    shift = group["shifts"].get(d.get("shift"))
    check(
        shift and f"{day}T{shift['starts']}" > now.isoformat()[:16],
        "Choose a shift that has not started.",
    )
    open_covers(
        tx,
        site,
        now,
        [
            dict(
                team=team["id"],
                date=day,
                shift=shift["id"],
                name=shift["name"],
                starts=shift["starts"],
                ends=shift["ends"],
                short=integer(d.get("short", 1), 20),
            )
        ],
    )
    weeks.tell(
        tx, book, actor, {x["id"] for x in setup.people(tx, book, team["id"])}, now
    )


def offer(tx, actor, plan, site, book, now, mine, held, d):
    """A colleague offers to take an open shift, or takes the offer back."""
    row = find(tx, site, d.get("id"), "cover")
    me = book["people"].get(actor["id"])
    check(
        me and me["active"] and me["team"] == row["team"],
        "Only people in this team can take the shift.",
        403,
    )
    board = weeks.asks(tx, site)
    offers = board["open"][row["id"]]["offers"]
    if d.get("ok") is True:
        check(actor["id"] not in offers, "You already offered.")
        _, found = trial(tx, plan, site, book, moves(row, actor["id"]), now)
        clash = [x for x in found if x["kind"] == "clash"]
        check(not clash, clash[0]["text"] if clash else "")
        offers.append(actor["id"])
    else:
        check(actor["id"] in offers, "You have not offered.")
        offers.remove(actor["id"])
    save(tx, site, board, now)


def give(tx, actor, plan, site, book, now, mine, held, d):
    """The lead gives an open shift to someone who offered."""
    row = find(tx, site, d.get("id"), "cover")
    check(setup.leads(mine, row["team"]), "You do not lead this team.", 403)
    check(
        f"{row['date']}T{row['starts']}" > now.isoformat()[:16],
        "This shift has already started.",
    )
    pid = ref(d.get("person"))
    check(pid in row["offers"], "This person no longer offers to take the shift.")
    carry_out(tx, actor, plan, site, book, moves(row, pid), now)
    board = weeks.asks(tx, site)
    here = board["open"][row["id"]]
    here["offers"].remove(pid)
    here["short"] -= 1
    if here["short"] < 1:
        finish(board, now, row["id"], "Done", actor["name"])
    save(tx, site, board, now)
    weeks.tell(tx, book, actor, {pid}, now)


def close(tx, actor, plan, site, book, now, mine, held, d):
    row = find(tx, site, d.get("id"), "cover")
    check(setup.leads(mine, row["team"]), "You do not lead this team.", 403)
    drop(tx, site, now, row["id"], "Closed", actor["name"])


def label(tx, book, row):
    """A request with names, as the screens show it."""

    def name(pid):
        x = book["people"].get(pid)
        return setup.member(tx, x)["name"] if x else ""

    found = dict(
        row,
        personName=name(row["person"]),
        teamName=book["teams"].get(row["team"], {}).get("name", ""),
    )
    if row["kind"] == "swap":
        found["toName"] = name(row["to"])
    elif row["kind"] == "cover":
        found["offers"] = [dict(id=x, name=name(x)) for x in row.get("offers", [])]
    else:
        found["leaveName"] = book["kinds"].get(row["leave"], {}).get("name", "Leave")
    return found


def listed(tx, site, book, now, wanted):
    """Open requests in order of the day they are about."""
    board = weeks.asks(tx, site)
    today = str(now.date())
    rows = [
        label(tx, book, x)
        for x in board["open"].values()
        if (x["kind"] == "leave" or x["date"] >= today) and wanted(x)
    ]
    return sorted(rows, key=lambda x: (x.get("date") or x["from"], x["at"]))


def weigh(tx, actor, plan, site, book, now, mine, held, d):
    """What a lead should know before saying yes."""
    from backend.rota import leave

    row = find(tx, site, d.get("id"), "leave", "swap", "cover")
    check(setup.leads(mine, row["team"]), "You do not lead this team.", 403)
    if row["kind"] != "leave":
        steps = moves(row, ref(d["person"]) if row["kind"] == "cover" else "")
        _, found = trial(tx, plan, site, book, steps, now)
        return dict(problems=found)
    person = setup.member(tx, book["people"][row["person"]])
    record = leave.own(tx, site, person["id"], row["year"])
    days = leave.span(row["from"], row["through"])
    away = weeks.away(tx, site, days)
    bookings, waiting = [], False
    if leave.doctor(tx, person) and not row["half"]:
        bookings, waiting = leave.booked(
            tx, plan, site, person, row["from"], row["through"], now
        )
    return dict(
        problems=[],
        balance=next(
            (x for x in leave.balances(book, record) if x["id"] == row["leave"]), None
        ),
        away=sorted(
            x["name"]
            for x in setup.people(tx, book, person["team"])
            if x["id"] in away and x["id"] != person["id"]
        ),
        uncovered=leave.uncovered(tx, site, book, person, row, now),
        bookings=bookings,
        waiting=waiting,
        half=bool(row["half"]) and leave.doctor(tx, person),
    )


def next_week(now):
    return str(rules.monday(now.date()) + timedelta(days=7))


ACTIONS = {
    "swap-ask": swap,
    "swap-answer": answer,
    "swap-decide": decide,
    "swap-cancel": withdraw,
    "cover-open": seek,
    "cover-offer": offer,
    "cover-give": give,
    "cover-close": close,
}
