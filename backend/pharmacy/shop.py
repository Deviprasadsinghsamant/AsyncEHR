"""Who works at the pharmacy, how it is set up, and its list of medicines.

Medicines sit on shelves of 60, each with its batches. Opening the counter reads
one record per shelf, and a sale writes only the shelves it touches.
Stock is counted in whole units, such as one tablet or one bottle. Money is in paise.
"""

import calendar
import re

from backend.admin.invoices import valid_gstin
from backend.auth.permissions import allow
from backend.auth.staff import digest
from backend.clinical.records import (
    as_date,
    catalogue,
    check,
    find,
    integer,
    ref,
    require,
    rows,
    string,
)
from backend.operations.common import SUPERVISOR, sites
from backend.safety.register import names

PHARMACIST = "Pharmacist"
SHELF = 60
MAX_ITEMS = 3000
# Schedule X needs a bound register and a locked cupboard, so it is not sold here.
OPEN, H, H1 = "No prescription needed", "Schedule H", "Schedule H1"
SCHEDULES = (OPEN, H, H1)
TAX = ("Not registered", "Regular", "Composition")
SERIES = {"bill": "", "credit": "R", "order": "P", "note": "D"}


def plain(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def places(tx, actor, plan, now):
    """Facilities where this person runs, checks or works at the pharmacy."""
    known = names(plan)
    granted = (
        sites(tx, actor, plan, now) if actor["role"] in (PHARMACIST, SUPERVISOR) else {}
    )
    return {
        k: v
        for k, v in known.items()
        if k in granted or allow(actor, "directory.manage", k)
    }


def rights(tx, actor, plan, site, now):
    """What this person may do at one pharmacy."""
    check(site in places(tx, actor, plan, now), "Pharmacy access required.", 403)
    found = {"read"}
    if actor["role"] == PHARMACIST and site in sites(tx, actor, plan, now):
        found.add("counter")
    if allow(actor, "directory.manage", site):
        found |= {"settings", "approve", "pay"}
    if actor["role"] == SUPERVISOR:
        found |= {"approve", "pay"}
    return found


def permit(held, right):
    needed = {
        "counter": "Only a pharmacist assigned here can do this.",
        "settings": "Only a facility manager can change these settings.",
        "approve": "A facility manager or finance supervisor must do this.",
        "pay": "A facility manager or finance supervisor must do this.",
    }
    check(right in held, needed[right], 403)


def opened(tx, site):
    shop = tx.get("shop-" + site)
    check(shop, "A facility manager must fill in the pharmacy settings first.")
    return shop


def save(tx, site, shop):
    shop["version"] += 1
    tx.put("shop-" + site, shop)


def configure(tx, plan, site, now, d):
    shop = tx.get("shop-" + site) or dict(version=0, count=0, numbers={})
    check(shop["version"] == d.get("version", 0), "Settings changed. Refresh first.")
    mode = d.get("tax")
    require(mode in TAX, "Choose the GST status.")
    gstin = string(d.get("gstin", ""), 15, True).upper()
    require(
        valid_gstin(gstin) if mode != TAX[0] else not gstin,
        "Check the GSTIN." if mode != TAX[0] else "Remove the GSTIN or change status.",
    )
    prefix = string(d.get("prefix"), 2).upper()
    require(
        re.fullmatch("[A-Z]{2}", prefix), "Use two letters before the bill numbers."
    )
    for other in names(plan):
        check(
            other == site or (tx.get("shop-" + other) or {}).get("prefix") != prefix,
            "Another pharmacy of this clinic uses these letters.",
        )
    shop.update(
        name=string(d.get("name"), 120),
        address=string(d.get("address"), 300),
        phone=string(d.get("phone", ""), 24, True),
        licence=string(d.get("licence"), 120),
        pharmacist=string(d.get("pharmacist"), 120),
        registration=string(d.get("registration"), 60),
        tax=mode,
        gstin=gstin,
        prefix=prefix,
        approve=integer(d.get("approve"), 10**10, 0),
        discount=integer(d.get("discount"), 100, 0),
        returnDays=integer(d.get("returnDays"), 60, 0),
        updated=now.isoformat(),
    )
    save(tx, site, shop)
    return {"version": shop["version"]}


def number(shop, kind, now):
    """Consecutive within one series and one financial year, at most 16 characters."""
    year = now.year - (now.month < 4)
    label = f"{year % 100:02}-{(year + 1) % 100:02}"
    n = shop["numbers"].get(kind + label, 0) + 1
    shop["numbers"][kind + label] = n
    return f"{shop['prefix']}{SERIES[kind]}/{label}/{n:06}"


def address(site, key):
    return f"shop-shelf-{site}-{key // SHELF}"


def shelves(tx, site, shop):
    """Every medicine, with its batches, in the order they were added.

    The cloud database does not keep the order of entries within a record.
    """
    keys = [address(site, n) for n in range(0, shop["count"], SHELF)]
    tx.prefetch(keys)
    found = [x for key in keys for x in tx.get(key, {}).values()]
    return sorted(found, key=lambda x: x["id"])


def item(tx, site, shop, key):
    require(type(key) is int and 0 <= key < shop["count"], "Choose a medicine.")
    return tx.get(address(site, key))[str(key)]


def keep(tx, site, x):
    x["version"] += 1
    page = tx.get(address(site, x["id"]), {})
    page[str(x["id"])] = x
    tx.put(address(site, x["id"]), page)
    # The screen updates these instead of reading every shelf again.
    tx.__dict__.setdefault("shelved", {})[x["id"]] = x


def details(tx, d):
    """Check one medicine's own details."""
    schedule = d.get("schedule")
    require(
        schedule in SCHEDULES,
        "Choose whether it needs a prescription. Schedule X is not sold here.",
    )
    barcode = string(d.get("barcode", ""), 14, True)
    hsn = string(d.get("hsn", ""), 8, True)
    require(not barcode or re.fullmatch(r"\d{8,14}", barcode), "Check the barcode.")
    require(not hsn or re.fullmatch(r"\d{4,8}", hsn), "Check the HSN code.")
    require(type(d.get("loose")) is bool, "Choose whether packs can be opened.")
    linked = d.get("medicine") or ""
    if linked:
        check(
            find(catalogue(tx)["medicines"], ref(linked))["active"],
            "Choose an active medicine from the clinic's list.",
        )
    reorder = integer(d.get("reorder"), 10**6, 0)
    target = integer(d.get("target"), 10**6, 0)
    require(target >= reorder, "Stock up to at least the reorder level.")
    return dict(
        name=string(d.get("name"), 120),
        maker=string(d.get("maker"), 120),
        ingredient=string(d.get("ingredient", ""), 200, True),
        medicine=linked,
        unit=string(d.get("unit"), 20).lower(),
        size=integer(d.get("size"), 1000),
        loose=d["loose"],
        schedule=schedule,
        hsn=hsn,
        tax=integer(d.get("rate"), 40, 0),
        barcode=barcode,
        rack=string(d.get("rack", ""), 30, True),
        reorder=reorder,
        target=target,
    )


def unique(known, row, key=None):
    same = (plain(row["name"]), plain(row["maker"]))
    for x in known:
        if x["id"] == key or not x["active"]:
            continue
        check(
            (plain(x["name"]), plain(x["maker"])) != same,
            f"{x['name']} from {x['maker']} is already on the list.",
        )
        check(
            not row["barcode"] or x["barcode"] != row["barcode"],
            f"This barcode belongs to {x['name']}.",
        )


def add(tx, site, shop, entries):
    known = shelves(tx, site, shop)
    added = []
    for d in rows(entries, 300):
        row = details(tx, d)
        unique(known, row)
        check(shop["count"] < MAX_ITEMS, "The medicine list is full.")
        x = dict(
            row,
            id=shop["count"],
            active=True,
            version=0,
            batches={},
            ordered=0,
            cost=0,
        )
        shop["count"] += 1
        known.append(x)
        added.append(x)
        keep(tx, site, x)
    require(added, "Add at least one medicine.")
    save(tx, site, shop)
    return added


def amend(tx, site, shop, d):
    x = item(tx, site, shop, d.get("id"))
    check(x["version"] == d.get("version"), "This medicine changed. Open it again.")
    if type(d.get("active")) is bool:
        check(
            d["active"] or not x["batches"],
            "Clear the remaining stock before removing it from the list.",
        )
        if d["active"]:
            unique(shelves(tx, site, shop), x, x["id"])
        x["active"] = d["active"]
    else:
        row = details(tx, d)
        check(
            row["unit"] == x["unit"] or not x["batches"],
            "Finish the current stock before changing the unit.",
        )
        unique(shelves(tx, site, shop), row, x["id"])
        x.update(row)
    keep(tx, site, x)
    return x


def expiry(value):
    """Packs show a month, so the medicine is good until that month ends."""
    require(
        isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}", value),
        "Enter the expiry month as on the pack.",
    )
    first = as_date(value + "-01")
    return str(first.replace(day=calendar.monthrange(first.year, first.month)[1]))


def batch_id(lot):
    return digest(plain(lot))[:12]
