"""Who keeps one facility clean, and the places, regular jobs and people set up for it.

The risk groups and the two-person check follow the health ministry's Kayakalp
guidelines. Each clinic decides its own places and times.
"""

import re
from datetime import timedelta

from backend.auth.permissions import HOUSEKEEPING
from backend.clinical.records import check, integer, require, string, uid
from backend.facilities import crew
from backend.facilities.crew import find, given, name_for, ordered

# Managers can give these roles access. Managing a facility already includes it.
HELPERS = (HOUSEKEEPING, "Nurse", "Reception", "Facility admin")
RISKS = ("High", "Moderate", "Low")
TIMES = 6
# Earlier plans are needed only for the monthly report.
PLANS = 40
YEAR = 365


def blank():
    return dict(
        version=0,
        areas={},
        people={},
        workers={},
        laundries={},
        targets=dict(urgent=15, other=60),
        waste=dict(operator="", phone=""),
    )


def opened(tx, site):
    house = tx.get("house-" + site)
    check(house, "A facility manager must set up housekeeping first.")
    return house


def permit(held, right):
    needed = dict(
        work="A facility manager can give you access to housekeeping.",
        lead="A housekeeping supervisor or facility manager must do this.",
        manage="Only a facility manager can change these settings.",
    )
    check(right in held, needed.get(right, ""), 403)


def times(value):
    require(
        isinstance(value, list)
        and len(value) <= TIMES
        and all(
            isinstance(x, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x)
            for x in value
        ),
        f"Choose up to {TIMES} times a day.",
    )
    found = sorted(value)
    minutes = [int(x[:2]) * 60 + int(x[3:]) for x in found]
    require(
        all(b - a >= 60 for a, b in zip(minutes, minutes[1:])),
        "Leave at least an hour between two rounds.",
    )
    return found


def steps(value):
    require(
        isinstance(value, list) and len(value) <= 12, "Use up to 12 checklist lines."
    )
    found = [string(x, 80) for x in value]
    require(len(set(found)) == len(found), "Each checklist line must be different.")
    return found


def planned(area, day):
    """Rounds due on one day, allowing for a plan that changed during it."""
    found = set()
    plans = area["plans"]
    for i, p in enumerate(plans):
        end = plans[i + 1]["from"] if i + 1 < len(plans) else "9999"
        found |= {t for t in p["times"] if p["from"] <= f"{day}T{t}" < end}
    return sorted(found)


def set_area(house, key, name, risk, slots, lines, active, now):
    group = house["areas"]
    old = group.get(key)
    plans = list(old["plans"]) if old else []
    start = now.isoformat()[:16]
    slots = slots if active else []
    if not plans or plans[-1]["times"] != slots:
        plans = [p for p in plans if p["from"] != start]
        plans.append({"from": start, "times": slots})
    group[key] = dict(
        id=key,
        name=name_for(group, key, name, "place"),
        risk=risk,
        steps=lines,
        active=active,
        plans=plans[-PLANS:],
    )


def area(tx, actor, house, now, d):
    """One place, or several new ones that share a plan."""
    require(d.get("risk") in RISKS, "Choose the risk group.")
    slots, lines = times(d.get("times")), steps(d.get("steps"))
    if d.get("id"):
        old = find(house["areas"], d["id"], "Place")
        active = d.get("retire") is not True
        set_area(house, old["id"], d.get("name"), d["risk"], slots, lines, active, now)
        return
    added = d.get("names")
    require(
        isinstance(added, list) and 0 < len(added) <= 60, "Add up to 60 places at once."
    )
    check(
        sum(x["active"] for x in house["areas"].values()) + len(added) <= 150,
        "A facility can have up to 150 places.",
    )
    check(
        len(house["areas"]) + len(added) <= 300,
        "Too many places were added and removed. Rename one that is no longer used.",
    )
    for name in added:
        set_area(house, uid(), name, d["risk"], slots, lines, True, now)


def person(tx, actor, house, now, d):
    crew.grant(tx, house, HELPERS, now, d)


def worker(tx, actor, house, now, d):
    """Cleaning staff often have no login, so rounds name them from this list."""
    group = house["workers"]
    key = find(group, d["id"], "Name")["id"] if d.get("id") else uid()
    check(key in group or len(group) < 200, "Remove names you no longer need.")
    group[key] = dict(
        id=key,
        name=name_for(group, key, d.get("name"), "person"),
        agency=string(d.get("agency", ""), 80, True),
        active=d.get("retire") is not True,
        **{k: given(d.get(k), now) for k in ("trained", "health", "hepB", "tetanus")},
    )


def gaps(row, now):
    """What the waste rules ask for and this person does not have yet."""
    limit = str(now.date() - timedelta(days=YEAR))
    found = []
    if row["trained"] < limit:
        found.append("Training")
    if row["health"] < limit:
        found.append("Health check")
    if not row["hepB"]:
        found.append("Hepatitis B vaccine")
    if not row["tetanus"]:
        found.append("Tetanus vaccine")
    return found


def laundry(tx, actor, house, now, d):
    group = house["laundries"]
    key = find(group, d["id"], "Laundry")["id"] if d.get("id") else uid()
    check(key in group or len(group) < 20, "A facility can have up to 20 laundries.")
    group[key] = dict(
        id=key,
        name=name_for(group, key, d.get("name"), "laundry"),
        outside=d.get("outside") is True,
        active=d.get("retire") is not True,
    )


def settings(tx, actor, house, now, d):
    house["targets"] = dict(
        urgent=integer(d.get("urgent"), 240, 5), other=integer(d.get("other"), 1440, 15)
    )
    house["waste"] = dict(
        operator=string(d.get("operator", ""), 120, True),
        phone=string(d.get("phone", ""), 24, True),
    )


ACTIONS = dict(
    settings=settings, area=area, person=person, worker=worker, laundry=laundry
)


def change(tx, actor, site, now, action, d):
    house = tx.get("house-" + site) or blank()
    check(house["version"] == d.get("version", 0), "Settings changed. Refresh first.")
    ACTIONS[action](tx, actor, house, now, d)
    house["version"] += 1
    house["updated"] = now.isoformat()
    tx.put("house-" + site, house)
    return dict(version=house["version"])


def view(tx, house, now):
    """Everything on the settings page."""
    house = house or blank()
    known = crew.eligible(tx, HELPERS)
    return dict(
        version=house["version"],
        areas=[
            dict(
                {k: x[k] for k in ("id", "name", "risk", "steps", "active")},
                times=x["plans"][-1]["times"],
            )
            for x in ordered(house["areas"], True)
        ],
        staff=known,
        people={k: v for k, v in house["people"].items() if k in known},
        workers=[dict(x, gaps=gaps(x, now)) for x in ordered(house["workers"], True)],
        laundries=ordered(house["laundries"], True),
        targets=house["targets"],
        waste=house["waste"],
    )
