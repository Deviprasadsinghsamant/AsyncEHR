"""Batches and every change to them.

Each batch has units for sale and units set aside, which must never be sold.
Its history is kept after the stock is gone, so a recalled lot can be traced to
the people who received it.
"""

from backend.clinical.records import check, integer, require, rows, string
from backend.pharmacy import books, shop

LINES = 40
# Recent changes stay in the batch record. Older ones move to numbered records.
RECENT = 200
REASONS = ("Expired", "Damaged", "Recalled", "Returned by a patient", "Other")


def usable(b, today):
    return b["units"] if b["expiry"] >= str(today) else 0


def history_key(site, x, b):
    return f"shop-batch-{site}-{x['id']}-{b['id']}"


def note(tx, site, x, b, kind, actor, now, units=0, aside=0, **extra):
    """Apply one change and remember it."""
    b["units"] += units
    b["aside"] += aside
    check(b["units"] >= 0 and b["aside"] >= 0, f"Not enough stock of {x['name']}.")
    key = history_key(site, x, b)
    log = tx.get(key) or dict(older=0, moves=[])
    log.update(
        {k: b[k] for k in ("lot", "expiry", "mrp", "size")},
        item=x["id"],
        name=x["name"],
        maker=x["maker"],
        unit=x["unit"],
    )
    if len(log["moves"]) >= RECENT:
        tx.put(f"{key}-{log['older']}", {"moves": log["moves"]})
        log.update(older=log["older"] + 1, moves=[])
    log["moves"].append(
        dict(
            kind=kind,
            units=units,
            aside=aside,
            left=b["units"],
            kept=b["aside"],
            by=actor["name"],
            at=now.isoformat(),
            **extra,
        )
    )
    tx.put(key, log)
    if b["units"] or b["aside"]:
        x["batches"][b["id"]] = b
    else:
        x["batches"].pop(b["id"], None)


def cost(b, units):
    """Take the share of the purchase cost that leaves with these units."""
    held = b["units"] + b["aside"]
    check(0 < units <= held, "Not enough stock in this batch.")
    share = b["value"] * units // held
    b["value"] -= share
    return share


def some(x, value, most, where="for sale"):
    """How many units to move, and a clear answer when there are fewer."""
    units = integer(value, 10**6)
    check(units <= most, f"{x['name']}: only {most} {x['unit']} {where}.")
    return units


def chosen(tx, site, sh, d):
    """The medicine and batch a command names, as they stand now."""
    x = shop.item(tx, site, sh, d.get("item"))
    b = x["batches"].get(string(d.get("batch"), 12))
    check(b, f"{x['name']}: this batch has run out. Refresh the stock.")
    return x, b


def put_in(tx, site, x, actor, now, kind, lot, **more):
    """Add units to a lot, opening it if it is new. Returns the batch."""
    key = shop.batch_id(lot)
    packet = {k: more[k] for k in ("expiry", "mrp", "size")}
    b = x["batches"].get(key)
    if b:
        check(
            all(b[k] == v for k, v in packet.items()),
            f"{x['name']}: lot {b['lot']} is in stock with another expiry, pack size "
            "or MRP. Check the packet.",
        )
    else:
        check(len(x["batches"]) < 40, f"{x['name']} has too many open batches.")
        b = dict(packet, id=key, lot=lot, units=0, aside=0, value=0)
    b["value"] += more.pop("value")
    for k in packet:
        more.pop(k)
    note(tx, site, x, b, kind, actor, now, **more)
    return b


def set_aside(tx, actor, site, sh, now, d):
    """Move stock off the sale shelf, for example after it expires."""
    reason = d.get("reason")
    require(reason in REASONS, "Choose why it is being set aside.")
    detail = string(d.get("note", ""), 300, reason != "Other")
    chosen_rows = rows(d.get("rows"), LINES)
    require(chosen_rows, "Choose the stock to set aside.")
    for row in chosen_rows:
        x, b = chosen(tx, site, sh, row)
        units = some(x, row.get("units"), b["units"])
        note(
            tx, site, x, b, "Set aside", actor, now, -units, units,
            reason=reason, note=detail,
        )  # fmt: skip
        shop.keep(tx, site, x)


def put_back(tx, actor, site, sh, now, d):
    x, b = chosen(tx, site, sh, d)
    check(b["expiry"] >= str(now.date()), "Expired medicine cannot go back on sale.")
    units = some(x, d.get("units"), b["aside"], "set aside")
    note(
        tx, site, x, b, "Back on sale", actor, now, units, -units,
        reason=string(d.get("reason"), 300),
    )  # fmt: skip
    shop.keep(tx, site, x)


def destroy(tx, actor, site, sh, now, d):
    """Only stock already set aside can be destroyed, so nothing is lost by a slip."""
    x, b = chosen(tx, site, sh, d)
    units = some(x, d.get("units"), b["aside"], "set aside")
    lost = cost(b, units)
    note(
        tx, site, x, b, "Destroyed", actor, now, 0, -units,
        reason=string(d.get("reason"), 300),
    )  # fmt: skip
    shop.keep(tx, site, x)
    books.add(tx, site, now, lost=lost)


def count(tx, actor, site, sh, now, d):
    """Replace the recorded units with what is on the shelf."""
    x, b = chosen(tx, site, sh, d)
    check(b["units"] == d.get("expected"), "Stock changed. Count it again.")
    counted = integer(d.get("counted"), 10**6, 0)
    change = counted - b["units"]
    require(change, "The count matches. Nothing to change.")
    reason = string(d.get("reason"), 300)
    if change < 0:
        value = -cost(b, -change)
    else:
        value = b["value"] * change // (b["units"] + b["aside"])
        b["value"] += value
    note(tx, site, x, b, "Counted", actor, now, change, reason=reason)
    shop.keep(tx, site, x)
    books.add(tx, site, now, lost=-value)


def reprice(tx, actor, site, sh, now, d):
    """A maker or the government can change the MRP of stock already on the shelf."""
    x, b = chosen(tx, site, sh, d)
    before = b["mrp"]
    b["mrp"] = integer(d.get("mrp"), 10**8)
    require(b["mrp"] != before, "Enter the new MRP.")
    note(
        tx, site, x, b, "MRP changed", actor, now, before=before, mrp=b["mrp"],
        reason=string(d.get("reason"), 300),
    )  # fmt: skip
    shop.keep(tx, site, x)


def trace(tx, site, sh, d):
    """The full history of one lot, including who received it."""
    x = shop.item(tx, site, sh, d.get("item"))
    lot = string(d.get("lot"), 60)
    require(shop.plain(lot), "Enter the lot number.")
    key = history_key(site, x, {"id": shop.batch_id(lot)})
    log = tx.get(key)
    if not log:
        return dict(found=False, name=x["name"], lot=lot)
    older = [f"{key}-{n}" for n in range(log["older"])]
    tx.prefetch(older)
    moves = [m for k in older for m in tx.get(k)["moves"]] + log["moves"]
    b = x["batches"].get(shop.batch_id(lot), {"units": 0, "aside": 0})
    return dict(log, found=True, moves=moves[::-1], units=b["units"], aside=b["aside"])


ACTIONS = {
    "aside": set_aside,
    "restore": put_back,
    "destroy": destroy,
    "count": count,
    "reprice": reprice,
}
