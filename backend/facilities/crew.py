"""Access to one facility's support services, such as housekeeping and equipment.

Managers name the people and the last day of their access. Managing the facility
already includes it, and any staff member may report or ask for something.
"""

from backend.auth.permissions import STAFF_ROLES, allow
from backend.clinical.records import as_date, check, ref, require, string
from backend.safety.register import names
from backend.wards.occupancy import label


def rights(actor, plan, site, now, book):
    """What this person may do at one facility."""
    check(
        site in names(plan) and actor["role"] in STAFF_ROLES,
        "Facility unavailable.",
        403,
    )
    if allow(actor, "directory.manage", site):
        return {"report", "work", "lead", "manage"}
    found = {"report"}
    person = (book or {}).get("people", {}).get(actor["id"], {})
    if person.get("through", "") >= str(now.date()):
        found.add("work")
        if person["lead"]:
            found.add("lead")
    return found


def eligible(tx, roles):
    return {
        m["id"]: dict(name=m["name"], role=m["role"])
        for m in tx.get("org-staff", {}).values()
        if m["enabled"] and m["role"] in roles
    }


def grant(tx, book, roles, now, d):
    """Give one person access until a date, or take it away."""
    member = ref(d.get("member"))
    if not d.get("through"):
        check(book["people"].pop(member, None), "Access was already removed.")
        return
    until = as_date(d["through"])
    check(
        member in eligible(tx, roles) and until >= now.date(),
        "Choose an active staff member and a date from today.",
    )
    book["people"][member] = dict(through=str(until), lead=d.get("lead") is True)


def home(tx, actor, plan, now, prefix):
    """Every staff member may open the page. Places where they work come first."""
    sites = names(plan)
    tx.prefetch([prefix + k for k in sites])

    def first(k):
        held = rights(actor, plan, k, now, tx.get(prefix + k))
        return "work" not in held, sites[k].casefold(), k

    return dict(staff=actor, sites={k: sites[k] for k in sorted(sites, key=first)})


def find(group, key, what):
    row = group.get(ref(key))
    check(row, what + " unavailable. Refresh the page.", 404)
    return row


def name_for(group, key, value, what):
    """A name that no other active entry uses."""
    name = string(value, 60)
    check(
        not any(
            x["id"] != key and x["active"] and x["name"].casefold() == name.casefold()
            for x in group.values()
        ),
        f"Another {what} already has this name.",
    )
    return name


def given(value, now):
    """A date that has already come, or nothing."""
    if not value:
        return ""
    day = as_date(value)
    require(day <= now.date(), "Choose a date that has already come.")
    return str(day)


def ordered(group, retired=False):
    return sorted(
        (x for x in group.values() if retired or x["active"]),
        key=lambda x: (not x["active"], label(x["name"]), x["id"]),
    )
