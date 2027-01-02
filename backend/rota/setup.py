"""Who is on one facility's roster, and the shifts, teams, leave and limits it uses.

The first limits follow India's 2020 labour code on working conditions: eight hours
in a day and six days in a week. The 48-hour week is the usual companion of both.
State rules can differ, so each clinic confirms its own numbers.
"""

import re
from datetime import timedelta

from backend.auth.permissions import HOUSEKEEPING, STAFF_ROLES, allow
from backend.clinical.records import (
    as_date,
    check,
    integer,
    ref,
    require,
    string,
    uid,
)
from backend.facilities.crew import find, name_for, ordered
from backend.rota import rules
from backend.safety.register import names

PEOPLE = 200
TEAMS = 40
SHIFTS = 20
# A roster lead plans and approves, so the role must be able to see staff names.
LEADS = tuple(x for x in STAFF_ROLES if x != HOUSEKEEPING)
GROUPS = (
    ("Doctors", ("Dentist", "Doctor")),
    ("Nursing", ("Nurse",)),
    (
        "Front desk and billing",
        ("Reception", "Cashier", "Finance supervisor", "Facility admin"),
    ),
    ("Laboratory and imaging", ("Lab operator", "Imaging operator", "Result verifier")),
    ("Pharmacy", ("Pharmacist",)),
    ("Housekeeping", (HOUSEKEEPING,)),
)
STARTERS = {
    "Three shifts": (
        ("Morning", "M", "07:00", "15:00", 30),
        ("Evening", "E", "15:00", "23:00", 30),
        ("Night", "N", "23:00", "07:00", 30),
    ),
    "Two sittings": (
        ("Morning", "M", "09:00", "13:00", 0),
        ("Evening", "E", "17:00", "21:00", 0),
    ),
    "One day shift": (("Day", "D", "09:00", "18:00", 60),),
}
KINDS = (
    ("Casual leave", True),
    ("Sick leave", True),
    ("Earned leave", True),
    ("Compensatory off", True),
    ("Leave without pay", False),
)


def book_key(site):
    return "rota-" + site


def blank():
    return dict(
        version=0,
        last=0,
        shifts={},
        teams={},
        people={},
        leads={},
        kinds={},
        holidays={},
        rules=dict(
            day=8 * 60,
            week=48 * 60,
            row=6,
            gap=10 * 60,
            nights=6,
            grace=15,
            quiet=[6],
            sign=True,
            approve=True,
            inside=False,
            year=1,
        ),
    )


def opened(tx, site):
    book = tx.get(book_key(site))
    check(book, "A facility manager must set up the roster first.")
    return book


def rights(actor, plan, site, now, book):
    """What this person may do, and the teams they lead. None means every team."""
    check(
        site in names(plan) and actor["role"] in STAFF_ROLES,
        "Facility unavailable.",
        403,
    )
    if allow(actor, "directory.manage", site):
        return {"see", "lead", "manage"}, None
    lead = (book or {}).get("leads", {}).get(actor["id"], {})
    if lead.get("through", "") >= str(now.date()):
        return {"see", "lead"}, set(lead["teams"]) or None
    return {"see"}, set()


def permit(held, right):
    needed = dict(
        lead="A roster lead or facility manager must do this.",
        manage="Only a facility manager can change these settings.",
    )
    check(right in held, needed[right], 403)


def leads(mine, team):
    """Whether someone leads one team."""
    return mine is None or team in mine


def accounts(tx):
    return {x["id"]: x for x in tx.get("org-staff", {}).values()}


def member(tx, row):
    """One person as they are today. People with a login keep their account name."""
    if not row["login"]:
        return row
    account = accounts(tx).get(row["id"])
    if not account:
        return dict(row, active=False)
    return dict(
        row,
        name=account["name"],
        post=row["post"] or account["role"],
        active=row["active"] and account["enabled"],
    )


def people(tx, book, team=None):
    found = [member(tx, x) for x in book["people"].values()]
    return sorted(
        (x for x in found if x["active"] and team in (None, x["team"])),
        key=lambda x: (x["name"].casefold(), x["id"]),
    )


def someone(tx, book, key):
    row = member(tx, find(book["people"], key, "Person"))
    check(row["active"], "This person is no longer on the roster.")
    return row


def clock(value):
    require(
        isinstance(value, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value),
        "Enter a time.",
    )
    return value


def serial(book, letter):
    """Short names keep a week of two hundred people small."""
    book["last"] += 1
    return f"{letter}{book['last']}"


def pick(group, key, what):
    row = group.get(key) if isinstance(key, str) else None
    check(row, what + " unavailable. Refresh the page.", 404)
    return row


def add_shift(book, key, d):
    group = book["shifts"]
    code = string(d.get("code"), 3).upper()
    require(re.fullmatch("[A-Z0-9]{1,3}", code), "Use up to 3 letters or digits.")
    require(code != "OFF", "OFF is already used for a day off.")
    check(
        not any(
            x["id"] != key and x["active"] and x["code"] == code for x in group.values()
        ),
        "Another shift already uses this short name.",
    )
    row = dict(
        id=key,
        name=name_for(group, key, d.get("name"), "shift"),
        code=code,
        starts=clock(d.get("starts")),
        ends=clock(d.get("ends")),
        rest=integer(d.get("rest"), 240, 0),
        call=d.get("call") is True,
        active=d.get("retire") is not True,
    )
    require(
        row["call"] or rules.length(row) > row["rest"],
        "The break is longer than the shift.",
    )
    group[key] = row
    return row


def shift(tx, actor, book, now, d, site, plan):
    if d.get("id"):
        key = pick(book["shifts"], d["id"], "Shift")["id"]
    else:
        check(
            sum(x["active"] for x in book["shifts"].values()) < SHIFTS
            and len(book["shifts"]) < 3 * SHIFTS,
            f"A facility can have up to {SHIFTS} shifts.",
        )
        key = serial(book, "s")
    row = add_shift(book, key, d)
    if row["active"]:
        return
    for x in book["teams"].values():
        x["need"].pop(key, None)
        x["needOff"].pop(key, None)
    for x in book["people"].values():
        x["usual"] = "" if x["usual"] == key else x["usual"]


def counts(book, value):
    require(
        isinstance(value, dict) and len(value) <= SHIFTS, "Check the staff numbers."
    )
    found = {}
    for key, n in value.items():
        check(
            key in book["shifts"] and book["shifts"][key]["active"],
            "Choose an active shift.",
        )
        if integer(n, 99, 0):
            found[key] = n
    return found


def team(tx, actor, book, now, d, site, plan):
    group = book["teams"]
    if d.get("id"):
        key = pick(group, d["id"], "Team")["id"]
    else:
        check(
            sum(x["active"] for x in group.values()) < TEAMS and len(group) < 3 * TEAMS,
            f"A facility can have up to {TEAMS} teams.",
        )
        key = serial(book, "t")
    active = d.get("retire") is not True
    check(
        active or not any(x["team"] == key for x in people(tx, book)),
        "Move the people in this team to another team first.",
    )
    group[key] = dict(
        id=key,
        name=name_for(group, key, d.get("name"), "team"),
        need=counts(book, d.get("need", {})) if active else {},
        needOff=counts(book, d.get("needOff", {})) if active else {},
        active=active,
    )


def place(tx, book, row):
    """Put one new person on the list, within the limits."""
    check(
        row["id"] in book["people"]
        or (len(people(tx, book)) < PEOPLE and len(book["people"]) < 2 * PEOPLE),
        f"A roster can have up to {PEOPLE} people.",
    )
    book["people"][row["id"]] = row


def fresh(key, name, team, login, now, post=""):
    return dict(
        id=key,
        name=name,
        post=post,
        team=team,
        login=login,
        code="",
        phone="",
        usual="",
        off=[],
        evenings=True,
        consent="",
        since=str(now.date()),
        active=True,
    )


def add(tx, actor, book, now, d, site, plan):
    """Add staff with a login, or names of people who have none."""
    group = pick(book["teams"], d.get("team"), "Team")
    check(group["active"], "Choose an active team.")
    members, others = d.get("members", []), d.get("names", [])
    require(
        isinstance(members, list)
        and isinstance(others, list)
        and 0 < len(members) + len(others) <= 60,
        "Choose up to 60 people at once.",
    )
    known = accounts(tx)
    for key in dict.fromkeys(ref(x) for x in members):
        account = known.get(key)
        check(account and account["enabled"], "Choose active staff members.")
        old = book["people"].get(key)
        check(not (old and old["active"]), f"{account['name']} is already listed.")
        place(
            tx,
            book,
            dict(old, active=True, team=group["id"])
            if old
            else fresh(key, account["name"], group["id"], True, now),
        )
    for value in others:
        key = uid()
        name = name_for(book["people"], key, value, "person")
        place(
            tx,
            book,
            fresh(
                key, name, group["id"], False, now, string(d.get("post", ""), 60, True)
            ),
        )


def person(tx, actor, book, now, d, site, plan):
    row = find(book["people"], d.get("id"), "Person")
    group = pick(book["teams"], d.get("team"), "Team")
    off = d.get("off", [])
    require(
        isinstance(off, list)
        and len(set(off)) == len(off) <= 3
        and all(type(x) is int and 0 <= x <= 6 for x in off),
        "Choose up to 3 weekly days off.",
    )
    usual = d.get("usual", "")
    check(
        group["active"]
        and (not usual or book["shifts"].get(usual, {}).get("active") is True),
        "Choose an active team and shift.",
    )
    phone = string(d.get("phone", ""), 20, True)
    require(re.fullmatch(r"[0-9+ -]*", phone), "Check the phone number.")
    code = string(d.get("code", ""), 20, True)
    check(
        not code
        or not any(
            x["code"].casefold() == code.casefold() and x["id"] != row["id"]
            for x in book["people"].values()
        ),
        "Another person already has this staff number.",
    )
    consent = d.get("consent", "")
    consent = str(as_date(consent)) if consent else ""
    require(consent <= str(now.date()), "Choose a date that has already come.")
    active = d.get("retire") is not True
    row.update(
        team=group["id"],
        post=string(d.get("post", ""), 60, True),
        code=code,
        phone=phone,
        usual=usual,
        off=sorted(off),
        evenings=d.get("evenings") is not False,
        consent=consent,
        active=active,
    )
    if not row["login"]:
        row["name"] = name_for(book["people"], row["id"], d.get("name"), "person")
    if not active:
        book["leads"].pop(row["id"], None)


def eligible(tx):
    return {
        x["id"]: dict(name=x["name"], role=x["role"])
        for x in accounts(tx).values()
        if x["enabled"] and x["role"] in LEADS
    }


def lead(tx, actor, book, now, d, site, plan):
    """Let one person plan some teams, or all of them, until a date."""
    key = ref(d.get("member"))
    if not d.get("through"):
        check(book["leads"].pop(key, None), "Access was already removed.")
        return
    until = as_date(d["through"])
    teams = d.get("teams", [])
    require(
        isinstance(teams, list) and len(teams) <= TEAMS, "Choose teams from the list."
    )
    check(
        key in eligible(tx)
        and until >= now.date()
        and all(pick(book["teams"], x, "Team")["active"] for x in teams),
        "Choose an active staff member, active teams and a date from today.",
    )
    book["leads"][key] = dict(through=str(until), teams=sorted(set(teams)))


def kind(tx, actor, book, now, d, site, plan):
    """One type of leave. Without a yearly number, only the days taken are counted."""
    group = book["kinds"]
    if d.get("id"):
        key = pick(group, d["id"], "Leave type")["id"]
    else:
        check(len(group) < 20, "A facility can have up to 20 types of leave.")
        key = serial(book, "k")
    days = d.get("days")
    group[key] = dict(
        id=key,
        name=name_for(group, key, d.get("name"), "leave type"),
        days=None if days is None else integer(days, 366, 0),
        paid=d.get("paid") is True,
        active=d.get("retire") is not True,
    )


def holiday(tx, actor, book, now, d, site, plan):
    group = book["holidays"]
    day = as_date(d.get("date"))
    require(
        abs((day - now.date()).days) <= 400, "Choose a date within a year of today."
    )
    if d.get("remove") is True:
        check(group.pop(str(day), None), "This holiday was already removed.")
        return
    group[str(day)] = string(d.get("name"), 60)
    # Reports need the holidays of the last two years and no more.
    old = str(now.date() - timedelta(days=730))
    book["holidays"] = {k: v for k, v in sorted(group.items()) if k >= old}
    check(len(book["holidays"]) <= 120, "Remove holidays you no longer need.")


def limits(tx, actor, book, now, d, site, plan):
    off = d.get("quiet", [])
    require(
        isinstance(off, list)
        and len(set(off)) == len(off)
        and all(type(x) is int and 0 <= x <= 6 for x in off),
        "Check the days with fewer staff.",
    )
    year = integer(d.get("year"), 12)
    require(year in (1, 4), "The leave year starts in January or April.")
    book["rules"] = dict(
        day=integer(d.get("day"), 24 * 60, 60),
        week=integer(d.get("week"), 168 * 60, 60),
        row=integer(d.get("row"), 7),
        gap=integer(d.get("gap"), 24 * 60, 0),
        nights=integer(d.get("nights"), 7),
        grace=integer(d.get("grace"), 120, 0),
        quiet=sorted(off),
        sign=d.get("sign") is True,
        approve=d.get("approve") is not False,
        inside=d.get("inside") is True,
        year=year,
    )


def start(tx, actor, book, now, d, site, plan):
    """A first list of shifts, leave types and teams. Everything can be changed."""
    check(not book["version"], "The roster is already set up. Refresh the page.")
    require(d.get("starter") in STARTERS, "Choose how your clinic works.")
    for name, code, begins, ends, rest in STARTERS[d["starter"]]:
        add_shift(
            book,
            serial(book, "s"),
            dict(name=name, code=code, starts=begins, ends=ends, rest=rest),
        )
    for name, paid in KINDS:
        key = serial(book, "k")
        book["kinds"][key] = dict(id=key, name=name, days=None, paid=paid, active=True)
    known = [
        x for x in accounts(tx).values() if x["enabled"] and x["role"] in STAFF_ROLES
    ]
    everyone = d.get("everyone") is True
    for name, roles in GROUPS:
        staff = [x for x in known if everyone and x["role"] in roles]
        if staff:
            key = serial(book, "t")
            book["teams"][key] = dict(
                id=key, name=name, need={}, needOff={}, active=True
            )
            for x in staff[:PEOPLE]:
                place(tx, book, fresh(x["id"], x["name"], key, True, now))
    if not book["teams"]:
        key = serial(book, "t")
        book["teams"][key] = dict(
            id=key, name="All staff", need={}, needOff={}, active=True
        )


ACTIONS = {
    "start": start,
    "shift": shift,
    "team": team,
    "add": add,
    "person": person,
    "lead": lead,
    "kind": kind,
    "holiday": holiday,
    "limits": limits,
}


def change(tx, actor, plan, site, now, action, d):
    book = tx.get(book_key(site)) or blank()
    check(
        book["version"] == d.get("version"),
        "These settings changed on another screen. Refresh first.",
    )
    check(action == "start" or book["version"], "Set up the roster first.")
    ACTIONS[action](tx, actor, book, now, d, site, plan)
    book["version"] += 1
    tx.put(book_key(site), book)
    return dict(version=book["version"])


def view(tx, book, plan, site, now):
    """Everything a manager can change, with the people who can still be added."""
    if not book:
        return dict(version=0, starters=list(STARTERS), alone=len(names(plan)) == 1)
    listed = {x["name"].casefold() for x in book["people"].values() if x["active"]}
    today = str(now.date())
    helpers = ordered((tx.get("house-" + site) or dict(workers={}))["workers"])
    eligible_now = eligible(tx)
    return dict(
        version=book["version"],
        shifts=sorted(
            book["shifts"].values(),
            key=lambda x: (not x["active"], x["call"], x["starts"], x["id"]),
        ),
        teams=ordered(book["teams"], True),
        people=sorted(
            (member(tx, x) for x in book["people"].values()),
            key=lambda x: (not x["active"], x["name"].casefold(), x["id"]),
        ),
        leads=[
            dict(id=k, name=eligible_now[k]["name"], **x)
            for k, x in book["leads"].items()
            if k in eligible_now and x["through"] >= today
        ],
        eligible=[dict(id=k, **x) for k, x in sorted(eligible_now.items())],
        kinds=ordered(book["kinds"], True),
        holidays=[dict(date=k, name=v) for k, v in sorted(book["holidays"].items())],
        rules=book["rules"],
        spare=sorted(
            (
                dict(id=x["id"], name=x["name"], role=x["role"])
                for x in accounts(tx).values()
                if x["enabled"]
                and x["role"] in STAFF_ROLES
                and not book["people"].get(x["id"], {}).get("active")
            ),
            key=lambda x: (x["name"].casefold(), x["id"]),
        ),
        helpers=[x["name"] for x in helpers if x["name"].casefold() not in listed],
    )
