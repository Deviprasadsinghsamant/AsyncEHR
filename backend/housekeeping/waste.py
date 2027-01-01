"""The daily register of medical waste, by colour, and what the collector took.

Follows the Bio-Medical Waste Management Rules, 2016: four colours, a register that is
updated every day, 48 hours of storage for most yellow waste, a yearly total in kg for
Form IV, and records kept for five years. Ordinary waste is listed because Form IV
asks for it.
"""

from datetime import datetime

from backend.clinical.records import check, integer, ref, require, string, uid
from backend.housekeeping.places import find

YELLOW = "Yellow"
COLOURS = (YELLOW, "Red", "White", "Blue", "General")
LIMIT = 48
SOON = 36
MOST = 1000
# One hand-over can take everything that is stored, and the list stays a safe size.
KEPT = 500


def key(site, month):
    return f"house-waste-{site}-{month}"


def open_key(site):
    return "house-waste-open-" + site


def month_of(value, now):
    require(
        isinstance(value, str) and len(value) == 7 and value[4] == "-",
        "Choose a month.",
    )
    try:
        datetime.strptime(value + "-01", "%Y-%m-%d")
    except ValueError:
        require(False, "Choose a month.")
    require(value <= str(now.date())[:7], "Choose a month that has started.")
    return value


def add(tx, actor, site, house, now, d):
    require(d.get("colour") in COLOURS, "Choose the colour of the bag.")
    day = str(now.date())
    month = day[:7]
    book = month_book(tx, site, month)
    check(
        len(book["bags"]) < MOST,
        "This month's register is full. Weigh bags of one colour together.",
    )
    kept = tx.get(open_key(site), {})
    check(
        len(kept) < KEPT,
        f"{KEPT} entries are waiting for the collector. Record the hand-over first.",
    )
    area = find(house["areas"], d["area"], "Place") if d.get("area") else None
    row = dict(
        id=uid(),
        day=day,
        at=now.isoformat(),
        colour=d["colour"],
        bags=integer(d.get("bags"), 200),
        grams=integer(d.get("grams"), 1000000),
        place=area["name"] if area else string(d.get("place", ""), 80, True),
        codes=string(d.get("codes", ""), 300, True),
        by=actor["name"],
    )
    book["bags"][row["id"]] = row
    tx.put(key(site, month), book)
    kept[row["id"]] = {
        k: row[k] for k in ("id", "at", "colour", "bags", "grams", "place")
    } | {"month": month}
    tx.put(open_key(site), kept)
    return dict(id=row["id"])


def month_book(tx, site, month):
    return tx.get(key(site, month)) or dict(bags={}, trips={})


def chosen(tx, site, d):
    kept = tx.get(open_key(site), {})
    picked = d.get("ids")
    require(
        isinstance(picked, list)
        and 0 < len(picked) <= KEPT
        and len(set(picked)) == len(picked),
        "Choose the bags.",
    )
    for k in picked:
        check(ref(k) in kept, "Some bags have already gone. Refresh the page.")
    return kept, picked


def send(tx, actor, site, house, now, d):
    """Hand bags to the collector."""
    kept, picked = chosen(tx, site, d)
    trip = uid()
    gone = dict(
        id=trip,
        at=now.isoformat(),
        operator=string(d.get("operator"), 120),
        vehicle=string(d.get("vehicle", ""), 40, True),
        receipt=string(d.get("receipt", ""), 80, True),
        by=actor["name"],
    )
    for k in picked:
        address = key(site, kept.pop(k)["month"])
        book = tx.get(address)
        book["trips"][trip] = gone
        book["bags"][k]["sent"] = trip
        tx.put(address, book)
    tx.put(open_key(site), kept)
    return dict(sent=len(picked))


def correct(tx, actor, site, house, now, d):
    """Change or strike out an entry. The register keeps the old figures and the reason."""
    month = month_of(d.get("month"), now)
    book = month_book(tx, site, month)
    row = find(book["bags"], d.get("id"), "Entry")
    check(not row.get("void"), "This entry was already struck out.")
    changes = row.setdefault("changes", [])
    check(len(changes) < 5, "This entry was changed too often. Strike it out instead.")
    changes.append(
        dict(
            bags=row["bags"],
            grams=row["grams"],
            by=actor["name"],
            at=now.isoformat(),
            reason=string(d.get("note"), 200),
        )
    )
    kept = tx.get(open_key(site), {})
    if d.get("remove") is True:
        row["void"] = True
        kept.pop(row["id"], None)
    else:
        found = dict(
            bags=integer(d.get("bags"), 200), grams=integer(d.get("grams"), 1000000)
        )
        row.update(found)
        if row["id"] in kept:
            kept[row["id"]].update(found)
    tx.put(key(site, month), book)
    tx.put(open_key(site), kept)
    return {}


ACTIONS = {"waste-add": add, "waste-send": send, "waste-correct": correct}


def hours(at, now):
    return int((now - datetime.fromisoformat(at)).total_seconds() // 3600)


def stored(tx, site, now):
    """Bags that are still here, oldest first."""
    return [
        dict(
            x,
            hours=hours(x["at"], now),
            # The storage limit covers body parts, soiled and laboratory waste.
            late=x["colour"] == YELLOW and hours(x["at"], now) >= LIMIT,
            soon=x["colour"] == YELLOW and hours(x["at"], now) >= SOON,
        )
        for x in sorted(
            tx.get(open_key(site), {}).values(), key=lambda x: (x["at"], x["id"])
        )
    ]


def counted(book):
    return [x for x in book["bags"].values() if not x.get("void")]


def sums(rows):
    return [
        dict(
            colour=c,
            bags=sum(x["bags"] for x in rows if x["colour"] == c),
            grams=sum(x["grams"] for x in rows if x["colour"] == c),
        )
        for c in COLOURS
    ]


def view(tx, site, house, now, d):
    month = month_of(d.get("month") or str(now.date())[:7], now)
    book = month_book(tx, site, month)
    rows = counted(book)
    return dict(
        month=month,
        stored=stored(tx, site, now),
        operator=house["waste"]["operator"],
        phone=house["waste"]["phone"],
        totals=sums(rows),
        days=[
            dict(day=day, totals=sums([x for x in rows if x["day"] == day]))
            for day in sorted({x["day"] for x in rows})
        ],
        entries=[
            dict(x, sent=book["trips"].get(x.get("sent")))
            for x in sorted(
                book["bags"].values(), key=lambda x: (x["at"], x["id"]), reverse=True
            )
        ],
    )


def year(tx, site, now, d):
    """January to December, as Form IV asks."""
    chosen_year = integer(d.get("year"), now.year, 2016)
    last = now.month if chosen_year == now.year else 12
    months = [f"{chosen_year}-{m:02}" for m in range(1, last + 1)]
    tx.prefetch([key(site, m) for m in months])
    found = [
        dict(month=m, totals=sums(counted(month_book(tx, site, m)))) for m in months
    ]
    return dict(
        year=chosen_year,
        months=found,
        totals=[
            dict(
                colour=c,
                bags=sum(m["totals"][i]["bags"] for m in found),
                grams=sum(m["totals"][i]["grams"] for m in found),
            )
            for i, c in enumerate(COLOURS)
        ],
    )
