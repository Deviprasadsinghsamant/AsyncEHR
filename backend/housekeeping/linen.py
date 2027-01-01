"""Linen from the store to the wards, to the laundry and back.

Every piece is always in one place: the store, a ward or room, the used or soiled
bags, a laundry, or the torn pile. A total changes only when linen is bought, lost,
discarded or counted again, and each of those is written to the register.
"""

from datetime import timedelta

from backend.clinical.records import as_date, check, integer, ref, require, string, uid
from backend.housekeeping.places import find, name_for, ordered
from backend.housekeeping.rounds import tally
from backend.operations.common import listing, publish

USED, SOILED = "Used", "Soiled"
BAGS = (USED, SOILED)
STORE, TORN = "store", "torn"
MOST = 5000
# The ministry's Kayakalp guidelines ask for at least four sets, and prefer six.
SETS = 4


def key(site):
    return "house-linen-" + site


def load(tx, site):
    return tx.get(key(site)) or dict(
        items={}, places={}, bags={k: {} for k in BAGS}, torn={}, batches={}, sent=0
    )


def counts(book, value, minimum=1):
    """A count for each chosen type of linen."""
    require(isinstance(value, dict) and len(value) <= 60, "Enter the number of pieces.")
    found = {}
    for k, n in value.items():
        item = find(book["items"], k, "Linen type")
        found[item["id"]] = integer(n, MOST, minimum)
        check(item["active"] or not n, item["name"] + " is no longer in use.")
    return found


def some(book, value):
    found = counts(book, value)
    require(found, "Enter the number of pieces.")
    return found


def add(shelf, pieces):
    for k, n in pieces.items():
        shelf[k] = shelf.get(k, 0) + n


def take(book, shelf, pieces, where):
    for k, n in pieces.items():
        have = shelf.get(k, 0)
        check(
            have >= n,
            f"{where} has {have} × {book['items'][k]['name']}. "
            "Count again, or ask a supervisor to correct the number.",
        )
        shelf[k] = have - n
        if not shelf[k]:
            del shelf[k]


def store(book):
    return book.setdefault(STORE, {})


def away(batch):
    """Pieces that the laundry still has."""
    return {
        k: n - batch["back"].get(k, 0)
        for k, n in batch["pieces"].items()
        if n > batch["back"].get(k, 0)
    }


def total(book, k):
    shelves = [store(book), book[TORN], *book["bags"].values()]
    shelves += [p["held"] for p in book["places"].values()]
    shelves += [away(b) for b in book["batches"].values()]
    return sum(s.get(k, 0) for s in shelves)


def write(tx, site, book, actor, now, what, where, parts, note=""):
    """One line in the register. Names are kept, so a later rename changes nothing."""
    row = dict(id=uid())
    publish(
        tx,
        "house-linen-log-" + site,
        row,
        dict(
            id=row["id"],
            at=now.isoformat(),
            by=actor["name"],
            what=what,
            where=where,
            note=note,
            parts=[
                dict(
                    title=title,
                    pieces=[
                        dict(name=book["items"][k]["name"], count=n)
                        for k, n in sorted(
                            pieces.items(), key=lambda x: book["items"][x[0]]["name"]
                        )
                    ],
                )
                for title, pieces in parts
                if pieces
            ],
        ),
    )
    tx.put(key(site), book)


def count_up(tx, site, now, group, pieces):
    add(tally(tx, site, now)["linen"][group], pieces)


def item(tx, actor, site, house, now, d):
    book = load(tx, site)
    group = book["items"]
    k = find(group, d["id"], "Linen type")["id"] if d.get("id") else uid()
    check(k in group or len(group) < 60, "A facility can have up to 60 linen types.")
    active = d.get("retire") is not True
    check(
        active or not total(book, k),
        "Some pieces are still in use. Discard or count them first.",
    )
    group[k] = dict(
        id=k, name=name_for(group, k, d.get("name"), "linen type"), active=active
    )
    tx.put(key(site), book)


def place(tx, actor, site, house, now, d):
    book = load(tx, site)
    group = book["places"]
    old = find(group, d["id"], "Place") if d.get("id") else None
    k = old["id"] if old else uid()
    check(old or len(group) < 60, "A facility can have up to 60 linen places.")
    active = d.get("retire") is not True
    held = old["held"] if old else {}
    check(active or not held, "Collect or count the linen in this place first.")
    group[k] = dict(
        id=k,
        name=name_for(group, k, d.get("name"), "place"),
        par=counts(book, d.get("par", {})),
        held=held,
        active=active,
    )
    tx.put(key(site), book)


def buy(tx, actor, site, house, now, d):
    book = load(tx, site)
    pieces = some(book, d.get("pieces"))
    add(store(book), pieces)
    count_up(tx, site, now, "bought", pieces)
    note = string(d.get("note"), 200)
    write(tx, site, book, actor, now, "New linen", "Store", [("In", pieces)], note)


def swap(tx, actor, site, house, now, d):
    """One visit to a ward: clean linen in, used and soiled linen out."""
    book = load(tx, site)
    spot = find(book["places"], d.get("place"), "Place")
    check(spot["active"], "Choose a place that is in use.")
    parts = {k: counts(book, d.get(k, {})) for k in ("clean", "used", "soiled")}
    require(any(parts.values()), "Enter the number of pieces.")
    for bag, name in ((USED, "used"), (SOILED, "soiled")):
        take(book, spot["held"], parts[name], spot["name"])
        add(book["bags"][bag], parts[name])
    take(book, store(book), parts["clean"], "The store")
    add(spot["held"], parts["clean"])
    write(
        tx,
        site,
        book,
        actor,
        now,
        "Linen round",
        spot["name"],
        [
            ("Clean given", parts["clean"]),
            ("Used collected", parts["used"]),
            ("Soiled collected", parts["soiled"]),
        ],
        string(d.get("note", ""), 200, True),
    )


def send(tx, actor, site, house, now, d):
    book = load(tx, site)
    bag = d.get("bag")
    require(bag in BAGS, "Choose used or soiled linen.")
    where = find(house["laundries"], d.get("laundry"), "Laundry")
    check(where["active"], "Choose a laundry that is in use.")
    require(
        bag == USED or not where["outside"] or d.get("treated") is True,
        "Soiled linen must be disinfected here before it goes to an outside laundry.",
    )
    due = as_date(d.get("due"))
    require(
        0 <= (due - now.date()).days <= 60,
        "Choose a return date in the next 60 days.",
    )
    check(
        len(book["batches"]) < 60, "Too many laundry loads are open. Close some first."
    )
    pieces = some(book, d.get("pieces"))
    take(book, book["bags"][bag], pieces, "The " + bag.lower() + " linen bag")
    book["sent"] += 1
    k = uid()
    number = f"L-{book['sent']:04}"
    book["batches"][k] = dict(
        id=k,
        number=number,
        bag=bag,
        laundry=where["name"],
        outside=where["outside"],
        pieces=pieces,
        back={},
        at=now.isoformat(),
        by=actor["name"],
        due=str(due),
    )
    write(
        tx,
        site,
        book,
        actor,
        now,
        "Sent to laundry",
        where["name"],
        [(bag, pieces)],
        number,
    )
    return dict(number=number)


def receive(tx, actor, site, house, now, d):
    book = load(tx, site)
    load_ = find(book["batches"], d.get("id"), "Laundry load")
    good, torn = counts(book, d.get("good", {})), counts(book, d.get("torn", {}))
    require(good or torn, "Enter the number of pieces.")
    left = away(load_)
    both = {}
    add(both, good)
    add(both, torn)
    for k, n in both.items():
        check(
            n <= left.get(k, 0),
            f"Only {left.get(k, 0)} × {book['items'][k]['name']} are due back "
            "in this load.",
        )
    add(load_["back"], both)
    add(store(book), good)
    add(book[TORN], torn)
    note = load_["number"]
    if not away(load_):
        del book["batches"][load_["id"]]
        note += " · Complete"
    write(
        tx,
        site,
        book,
        actor,
        now,
        "Back from laundry",
        load_["laundry"],
        [("Good", good), ("Torn", torn)],
        note,
    )


def lost(tx, actor, site, house, now, d):
    """Close a load that the laundry did not return in full."""
    book = load(tx, site)
    load_ = find(book["batches"], d.get("id"), "Laundry load")
    missing = away(load_)
    note = load_["number"] + " · " + string(d.get("note"), 300)
    del book["batches"][load_["id"]]
    count_up(tx, site, now, "lost", missing)
    write(
        tx,
        site,
        book,
        actor,
        now,
        "Not returned",
        load_["laundry"],
        [("Lost", missing)],
        note,
    )


def mend(tx, actor, site, house, now, d):
    book = load(tx, site)
    pieces = some(book, d.get("pieces"))
    take(book, book[TORN], pieces, "The torn pile")
    add(store(book), pieces)
    note = string(d.get("note", ""), 200, True)
    write(tx, site, book, actor, now, "Repaired", "Store", [("Repaired", pieces)], note)


def discard(tx, actor, site, house, now, d):
    book = load(tx, site)
    start = d.get("where")
    require(start in (STORE, TORN), "Choose where the linen is.")
    pieces = some(book, d.get("pieces"))
    take(
        book,
        store(book) if start == STORE else book[TORN],
        pieces,
        "The store" if start == STORE else "The torn pile",
    )
    count_up(tx, site, now, "discarded", pieces)
    note = string(d.get("note"), 300)
    write(
        tx,
        site,
        book,
        actor,
        now,
        "Discarded",
        "Store" if start == STORE else "Torn pile",
        [("Discarded", pieces)],
        note,
    )


def count(tx, actor, site, house, now, d):
    """A stock count. The register shows every difference and the reason."""
    book = load(tx, site)
    where = d.get("where")
    if where == STORE:
        shelf, title = store(book), "Store"
    elif where in BAGS:
        shelf, title = book["bags"][where], where + " linen bag"
    else:
        spot = find(book["places"], where, "Place")
        shelf, title = spot["held"], spot["name"]
    found = counts(book, d.get("pieces"), 0)
    require(found, "Enter the number of pieces.")
    less = {k: shelf.get(k, 0) - n for k, n in found.items() if n < shelf.get(k, 0)}
    more = {k: n - shelf.get(k, 0) for k, n in found.items() if n > shelf.get(k, 0)}
    note = string(d.get("note", ""), 300, True)
    require(
        note or not (less or more),
        "The count differs from the record. Write the reason.",
    )
    count_up(tx, site, now, "fewer", less)
    count_up(tx, site, now, "more", more)
    for k, n in found.items():
        if n:
            shelf[k] = n
        else:
            shelf.pop(k, None)
    write(
        tx,
        site,
        book,
        actor,
        now,
        "Counted",
        title,
        [("Fewer than recorded", less), ("More than recorded", more)],
        note or "All correct",
    )


ACTIONS = {
    "linen-item": item,
    "linen-place": place,
    "linen-buy": buy,
    "linen-round": swap,
    "linen-send": send,
    "linen-receive": receive,
    "linen-lost": lost,
    "linen-mend": mend,
    "linen-discard": discard,
    "linen-count": count,
}


def view(tx, site, house, now):
    book = load(tx, site)
    places = ordered(book["places"], True)
    rows = []
    for x in ordered(book["items"], True):
        k = x["id"]
        need = sum(p["par"].get(k, 0) for p in places if p["active"])
        everywhere = total(book, k)
        rows.append(
            dict(
                x,
                store=store(book).get(k, 0),
                places=sum(p["held"].get(k, 0) for p in places),
                used=book["bags"][USED].get(k, 0),
                soiled=book["bags"][SOILED].get(k, 0),
                laundry=sum(away(b).get(k, 0) for b in book["batches"].values()),
                torn=book[TORN].get(k, 0),
                total=everywhere,
                need=need,
                sets=round(everywhere / need, 1) if need else None,
            )
        )
    return dict(
        items=rows,
        places=places,
        batches=[
            dict(b, left=away(b), overdue=b["due"] < str(now.date()))
            for b in sorted(
                book["batches"].values(), key=lambda b: (b["due"], b["number"])
            )
        ],
        laundries=ordered(house["laundries"]),
        enough=SETS,
        suggested=str(now.date() + timedelta(days=2)),
    )


def history(tx, site, d):
    return listing(tx, "house-linen-log-" + site, integer(d.get("page", -1), 10**6, -1))


def names(book):
    return {k: x["name"] for k, x in book["items"].items()}


def changes(tx, site, book):
    """Pieces bought, lost, discarded and counted differently in one month."""
    known = names(load(tx, site))
    return {
        group: [
            dict(name=known.get(ref(k), "Removed type"), count=n)
            for k, n in sorted(pieces.items(), key=lambda x: known.get(x[0], ""))
        ]
        for group, pieces in book["linen"].items()
    }
