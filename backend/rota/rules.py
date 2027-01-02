"""Plain rules for duty rosters. Nothing here reads or writes records.

A week starts on Monday. Each day of a person holds a short text: nothing, "off",
or the shifts of that day joined with "+". Times are minutes from the start of the
week, so a night shift may end on the next day.
"""

from datetime import date, timedelta

DAY = 1440
OFF = "off"
NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def minutes(text):
    """Any minute of the day. Bookings use quarter hours, people do not."""
    return int(text[:2]) * 60 + int(text[3:])


def as_day(text):
    return date.fromisoformat(text)


def monday(day):
    return day - timedelta(days=day.weekday())


def week_days(week):
    first = date.fromisoformat(week)
    return [str(first + timedelta(days=i)) for i in range(7)]


def parts(cell):
    return [] if cell in ("", OFF) else cell.split("+")


def length(shift):
    """A shift that ends at the time it starts lasts a whole day."""
    return (minutes(shift["ends"]) - minutes(shift["starts"])) % DAY or DAY


def work(shift):
    """Minutes that count as working time. Waiting on call does not."""
    return 0 if shift["call"] else length(shift) - shift["rest"]


def covers(shift, start, end):
    """Whether a shift touches a part of the day, which may run past midnight."""
    first = minutes(shift["starts"])
    last = first + length(shift)
    return any(first < end + turn and last > start + turn for turn in (-DAY, 0, DAY))


def night(shift):
    return not shift["call"] and covers(shift, 0, 5 * 60)


def late(shift):
    """Between 7 pm and 6 am, when the 2020 labour code asks for a woman's consent."""
    return not shift["call"] and covers(shift, 19 * 60, 30 * 60)


def spans(cells, shifts):
    """Every shift as start, end, day number and the shift, in order of time."""
    found = []
    for i, cell in enumerate(cells):
        for key in parts(cell):
            if key in shifts:
                start = i * DAY + minutes(shifts[key]["starts"])
                found.append((start, start + length(shifts[key]), i, shifts[key]))
    return sorted(found, key=lambda x: x[:3])


def hours(n):
    whole, rest = divmod(n, 60)
    return f"{whole} h" + (f" {rest} min" if rest else "")


def review(before, cells, shifts, rules, evenings=True):
    """Problems in one person's week. The week before shows what led up to it.

    Days on leave must be blank already. Only a clash stops a roster from being
    published. The rest are limits that the clinic chose.
    """
    found = []

    def add(day, kind, text):
        found.append(dict(day=day, kind=kind, text=text))

    line = [x for x in spans([*before, *cells], shifts) if not x[3]["call"]]
    duty = [x for x in line if x[2] >= 7]
    for a, b in zip(line, line[1:]):
        if b[2] < 7:
            continue
        name = NAMES[b[2] - 7]
        if b[0] < a[1]:
            add(b[2] - 7, "clash", f"Two shifts overlap on {name}.")
        elif a[2] != b[2] and b[0] - a[1] < rules["gap"]:
            add(
                b[2] - 7,
                "gap",
                f"Only {hours(b[0] - a[1])} between shifts before {name}.",
            )
    for i in range(7):
        total = sum(work(x[3]) for x in duty if x[2] == i + 7)
        if total > rules["day"]:
            add(i, "day", f"{hours(total)} of work on {NAMES[i]}.")
    total = sum(work(x[3]) for x in duty)
    if total > rules["week"]:
        add(6, "week", f"{hours(total)} of work in this week.")
    busy = {x[2] for x in line}
    dark = {x[2] for x in line if night(x[3])}
    for days, limit, kind, text in (
        (busy, rules["row"], "row", "days in a row without a day off"),
        (dark, rules["nights"], "nights", "nights in a row"),
    ):
        run = 0
        for i in range(14):
            run = run + 1 if i in days else 0
            if run > limit and i >= 7 and (run == limit + 1 or i == 7):
                end = i
                while end + 1 in days:
                    end += 1
                add(i - 7, kind, f"{run + end - i} {text}.")
    if not evenings:
        for i in sorted({x[2] - 7 for x in duty if late(x[3])}):
            add(i, "late", f"Works between 7 pm and 6 am on {NAMES[i]}.")
    return sorted(found, key=lambda x: (x["kind"] != "clash", x["day"]))


def quiet(day, rules, holidays):
    return day in holidays or date.fromisoformat(day).weekday() in rules["quiet"]


def needed(team, day, rules, holidays):
    """How many people one team needs for each shift of a day."""
    return team["needOff" if quiet(day, rules, holidays) else "need"]


def gaps(team, rows, days, shifts, rules, holidays):
    """Shifts with fewer people than the team needs. Rows hold the cells at work."""
    found = []
    for i, day in enumerate(days):
        for key, need in needed(team, day, rules, holidays).items():
            if key not in shifts:
                continue
            have = sum(key in parts(row[i]) for row in rows)
            if have < need:
                found.append(dict(day=day, shift=key, need=need, have=have))
    return found


def usual(person, cells, days, team, rules, holidays):
    """Fill only the empty days with the shift this person normally works."""
    found = list(cells)
    for i, day in enumerate(days):
        if found[i]:
            continue
        closed = day in holidays and not needed(team, day, rules, holidays)
        if closed or date.fromisoformat(day).weekday() in person["off"]:
            found[i] = OFF
        elif person["usual"]:
            found[i] = person["usual"]
    return found


def suggest(people, before, cells, away, days, team, shifts, rules, holidays, first):
    """Give open shifts to the people with the fewest hours, within every limit.

    Only empty days change. A shift stays open when nobody can take it without
    breaking a limit, so the person in charge decides.
    """
    plan = {p["id"]: list(cells[p["id"]]) for p in people}

    def clean(pid, row):
        return ["" if away[pid][i] else x for i, x in enumerate(row)]

    def free(p, i):
        return not (plan[p["id"]][i] or away[p["id"]][i] or i in p["off"])

    def fits(p, i, key):
        row = clean(p["id"], plan[p["id"]])
        row[i] = key
        known = {
            (x["kind"], x["day"])
            for x in review(
                before[p["id"]],
                clean(p["id"], plan[p["id"]]),
                shifts,
                rules,
                p["evenings"],
            )
        }
        return all(
            (x["kind"], x["day"]) in known
            for x in review(before[p["id"]], row, shifts, rules, p["evenings"])
        )

    def order(p, i, key):
        row = plan[p["id"]]
        prior = row[i - 1] if i else before[p["id"]][6]
        total = sum(work(x[3]) for x in spans(row, shifts))
        return (
            p["usual"] not in ("", key),
            total,
            key not in parts(prior),
            p["name"].casefold(),
            p["id"],
        )

    for i in range(first, 7):
        wanted = needed(team, days[i], rules, holidays)
        for key in sorted(
            (k for k in wanted if k in shifts), key=lambda k: (shifts[k]["starts"], k)
        ):
            while True:
                have = sum(key in parts(clean(k, row)[i]) for k, row in plan.items())
                if have >= wanted[key]:
                    break
                able = [p for p in people if free(p, i) and fits(p, i, key)]
                if not able:
                    break
                best = min(able, key=lambda p: order(p, i, key))
                plan[best["id"]][i] = key
    for p in people:
        row = plan[p["id"]]
        for i in p["off"]:
            if i >= first and not row[i]:
                row[i] = OFF
        if OFF not in row and any(row):
            spare = [i for i in range(first, 7) if not row[i] and not away[p["id"]][i]]
            if spare:
                row[spare[0]] = OFF
    return plan
