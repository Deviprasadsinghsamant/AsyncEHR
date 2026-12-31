"""Links between two clinics, agreed by a manager on each side.

A link lets one clinic place a reviewed transfer letter in the other's list and see its
answer. It never opens charts, staff lists or any other record.
"""

import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta

from backend.admin.subscription import policy
from backend.auth.staff import digest
from backend.clinical.records import check, string
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import CODE, clinic, default_id, foreign

KEY = "clinic-links"
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
DAYS = 7


class Neighbour:
    """The other clinic's records inside this transaction."""

    def __init__(self, tx, code):
        self.tx = tx
        self.code = code

    def get(self, name, default=None):
        return self.tx.get(foreign(self.code, name), default)

    def put(self, name, value):
        self.tx.put(foreign(self.code, name), value)

    def prefetch(self, names):
        self.tx.prefetch([foreign(self.code, n) for n in names])


@contextmanager
def visiting(tx, code):
    # Rosters and staff names are derived from the current clinic.
    token = clinic.set("" if code == default_id() else code)
    try:
        yield Neighbour(tx, code)
    finally:
        clinic.reset(token)


def own_code():
    return clinic.get() or default_id()


def book(tx):
    return tx.get(KEY, {"offers": {}, "items": {}})


def site_name(tx, site):
    row = tx.get(DIRECTORY_KEY, {}).get("items", {}).get(site, {})
    return row.get("name") if row.get("active") else None


def full_name(tx, site, now):
    name = policy(tx.get("live", {}), now.date())["name"]
    place = site_name(tx, site)
    return name if not place or place == name else f"{name}, {place}"


def active(tx, code):
    """A link counts only while both clinics still have it on."""
    link = book(tx)["items"].get(code, {})
    if link.get("state") != "Active":
        return None
    back = book(Neighbour(tx, code))["items"].get(own_code(), {})
    return link if back.get("state") == "Active" else None


def listed(tx):
    return sorted(
        (dict(link, code=code) for code, link in book(tx)["items"].items()),
        key=lambda x: (x["state"] != "Active", x["name"]),
    )


def offer(tx, site, actor, now):
    """A code to give to the other hospital's manager. It works once, for seven days."""
    own = book(tx)
    own["offers"] = {
        k: v for k, v in own["offers"].items() if v["until"] > now.isoformat()
    }
    check(
        len(own["offers"]) < 5, "Five codes are already waiting. Use or wait for one."
    )
    secret = "".join(secrets.choice(LETTERS) for _ in range(12))
    until = (now + timedelta(days=DAYS)).isoformat()
    own["offers"][digest(secret)] = dict(site=site, until=until, by=actor["name"])
    tx.put(KEY, own)
    return dict(id=site, code=f"{own_code()}.{secret}", until=until)


def join(tx, site, actor, now, raw):
    code, _, secret = string(raw, 80).strip().partition(".")
    wrong = (
        "This code is wrong, used or out of date. Ask the other hospital for a new one."
    )
    check(CODE.fullmatch(code) or code == default_id(), wrong)
    me, my_name = own_code(), full_name(tx, site, now)
    check(code != me, "This code belongs to your own clinic.")
    with visiting(tx, code) as other:
        theirs = book(other)
        found = theirs["offers"].pop(digest(secret.strip().upper()), None)
        check(
            found and datetime.fromisoformat(found["until"]) > now,
            wrong,
        )
        name = full_name(other, found["site"], now)
        stamp = now.isoformat()
        theirs["items"][me] = dict(
            name=my_name,
            site=site,
            mine=found["site"],
            state="Active",
            since=stamp,
            by=found["by"],
        )
        other.put(KEY, theirs)
    own = book(tx)
    own["items"][code] = dict(
        name=name,
        site=found["site"],
        mine=site,
        state="Active",
        since=stamp,
        by=actor["name"],
    )
    tx.put(KEY, own)
    return dict(id=site, name=name)


def end(tx, site, actor, now, code):
    """Either side can stop a link. Letters already received stay where they are."""
    own = book(tx)
    link = own["items"].get(string(code, 40))
    check(
        link and link["state"] == "Active" and link["mine"] == site,
        "Link unavailable.",
        404,
    )
    link.update(state="Ended", ended=now.isoformat(), endedBy=actor["name"])
    tx.put(KEY, own)
    other = Neighbour(tx, code)
    theirs = book(other)
    back = theirs["items"].get(own_code())
    if back and back["state"] == "Active":
        back.update(state="Ended", ended=now.isoformat(), endedBy=link["name"])
        other.put(KEY, theirs)
    return dict(id=link["mine"])
