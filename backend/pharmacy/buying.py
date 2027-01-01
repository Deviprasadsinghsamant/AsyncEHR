"""Suppliers, purchase orders, deliveries and what the pharmacy owes.

Nothing here pays a supplier. A payment is recorded after it was made elsewhere.
"""

from datetime import timedelta

from backend.admin.invoices import valid_gstin
from backend.auth.jobs import SUPERVISOR, others
from backend.auth.staff import digest
from backend.clinical.records import (
    as_date,
    check,
    integer,
    ref,
    require,
    rows,
    string,
    uid,
)
from backend.facilities.directory import DIRECTORY_KEY
from backend.operations.common import listing, publish
from backend.pharmacy import books, shop, stock

WAITING, APPROVED, PART = "Waiting for approval", "Approved", "Part received"
RECEIVED, CLOSED = "Received", "Closed"
REJECTED, CANCELLED = "Not approved", "Cancelled"
OPEN = (WAITING, APPROVED, PART)
METHODS = ("Cash", "Card", "UPI", "Transfer", "Cheque")
# A medicine this close to its expiry is only accepted on purpose.
SHORT_DAYS = 90


def suppliers(tx, site):
    return tx.get("shop-suppliers-" + site, {})


def supplier(tx, site, key):
    s = suppliers(tx, site).get(ref(key))
    check(s, "Choose a supplier.")
    return s


def store(tx, site, s):
    known = suppliers(tx, site)
    known[s["id"]] = s
    tx.put("shop-suppliers-" + site, known)


def owed(s):
    return sum(b["left"] for b in s["bills"].values())


def save_supplier(tx, actor, site, sh, now, d):
    known = suppliers(tx, site)
    gstin = string(d.get("gstin", ""), 15, True).upper()
    require(not gstin or valid_gstin(gstin), "Check the GSTIN.")
    row = dict(
        name=string(d.get("name"), 120),
        address=string(d.get("address"), 300),
        licence=string(d.get("licence"), 120),
        phone=string(d.get("phone", ""), 24, True),
        gstin=gstin,
        days=integer(d.get("days"), 365, 0),
        active=d.get("active") is not False,
    )
    key = ref(d["id"]) if d.get("id") else ""
    check(
        not any(
            x["id"] != key and shop.plain(x["name"]) == shop.plain(row["name"])
            for x in known.values()
        ),
        "This supplier is already on the list.",
    )
    if key:
        s = supplier(tx, site, key)
        check(s["version"] == d.get("version"), "This supplier changed. Refresh.")
        check(row["active"] or not owed(s), "Clear what is owed before removing it.")
    else:
        check(len(known) < 200, "The supplier list is full.")
        s = dict(id=uid(), version=0, bills={}, credit=0)
    s.update(row, version=s["version"] + 1)
    store(tx, site, s)
    return {"id": s["id"]}


def settle(s, amount):
    """Take an amount off the oldest bills. Keep any rest as credit with them."""
    for key, b in sorted(s["bills"].items(), key=lambda x: (x[1]["due"], x[0])):
        part = min(amount, b["left"])
        b["left"] -= part
        amount -= part
        if not b["left"]:
            del s["bills"][key]
    return amount


def entry(tx, s, kind, amount, actor, now, **extra):
    row = dict(
        id=uid(),
        kind=kind,
        amount=amount,
        owed=owed(s),
        credit=s["credit"],
        by=actor["name"],
        at=now.isoformat(),
        **extra,
    )
    publish(tx, "shop-ledger-" + s["id"], {"id": row["id"]}, row)
    return row


def rupees(paise):
    return f"₹{paise // 100}.{paise % 100:02}"


# Purchase orders


def order(tx, site, key):
    o = tx.get("shop-order-" + ref(key))
    check(o and o["facility"] == site, "Order unavailable.", 404)
    return o


def save_order(tx, o, actor, now, action, note=""):
    o["revision"] += 1
    o["events"].append(
        dict(action=action, by=actor["name"], at=now.isoformat(), note=note)
    )
    row = {
        k: o[k] for k in ("id", "number", "supplierName", "status", "total", "at", "by")
    }
    publish(tx, "shop-orders-" + o["facility"], o, row)
    key = "shop-open-" + o["facility"]
    waiting = tx.get(key, {})
    if o["status"] in OPEN:
        waiting[o["id"]] = row
    else:
        waiting.pop(o["id"], None)
    check(len(waiting) <= 100, "Close finished orders before adding more.")
    tx.put(key, waiting)
    tx.put("shop-order-" + o["id"], o)


def expect(tx, site, sh, o, sign):
    """Show what is on its way, so the same medicine is not ordered twice."""
    for line in o["lines"]:
        left = max(line["packs"] - line["got"], 0) * line["size"]
        if left:
            x = shop.item(tx, site, sh, line["item"])
            x["ordered"] = max(x["ordered"] + sign * left, 0)
            shop.keep(tx, site, x)


def place(tx, actor, site, sh, now, d):
    s = supplier(tx, site, d.get("supplier"))
    check(s["active"], "This supplier is no longer used.")
    lines, seen, total = [], set(), 0
    for row in rows(d.get("lines"), stock.LINES):
        x = shop.item(tx, site, sh, row.get("item"))
        check(x["active"], f"{x['name']} is no longer on the list.")
        require(x["id"] not in seen, f"{x['name']} is on this order twice.")
        seen.add(x["id"])
        line = dict(
            {k: x[k] for k in ("name", "maker", "unit", "size")},
            item=x["id"],
            packs=integer(row.get("packs"), 10000),
            cost=integer(row.get("cost"), 10**8),
            rate=x["tax"],
            got=0,
        )
        net = line["packs"] * line["cost"]
        total += net + (net * line["rate"] + 50) // 100
        lines.append(line)
    require(lines, "Add at least one medicine.")
    o = dict(
        id=uid(),
        number=shop.number(sh, "order", now),
        facility=site,
        supplier=s["id"],
        supplierName=s["name"],
        status=WAITING if total > sh["approve"] else APPROVED,
        lines=lines,
        total=total,
        note=string(d.get("note", ""), 300, True),
        at=now.isoformat(),
        by=actor["name"],
        author=actor["id"],
        revision=0,
        events=[],
    )
    shop.save(tx, site, sh)
    if o["status"] == APPROVED:
        expect(tx, site, sh, o, 1)
    save_order(tx, o, actor, now, "Ordered")
    return {k: o[k] for k in ("id", "number", "status")}


def current(tx, site, d):
    o = order(tx, site, d.get("id"))
    check(o["revision"] == d.get("revision"), "This order changed. Open it again.")
    return o


def approver(tx, actor, site, o, day):
    """A second person approves an order. One person running a clinic approves it."""
    return o["author"] != actor["id"] or not others(
        tx, tx.get(DIRECTORY_KEY, {}), actor, SUPERVISOR, site, day
    )


def decide(tx, actor, site, sh, now, d):
    o = current(tx, site, d)
    check(o["status"] == WAITING, "This order is not waiting for approval.")
    check(
        approver(tx, actor, site, o, str(now.date())),
        "Another person must approve this order.",
        403,
    )
    require(type(d.get("approve")) is bool, "Approve it or turn it down.")
    note = string(d.get("note", ""), 300, d["approve"])
    o["status"] = APPROVED if d["approve"] else REJECTED
    if d["approve"]:
        expect(tx, site, sh, o, 1)
    save_order(tx, o, actor, now, o["status"], note)
    return {"id": o["id"], "status": o["status"]}


def close(tx, actor, site, sh, now, d):
    o = current(tx, site, d)
    check(o["status"] in OPEN, "This order is already finished.")
    if o["status"] != WAITING:
        expect(tx, site, sh, o, -1)
    started = any(x["got"] for x in o["lines"])
    o["status"] = CLOSED if started else CANCELLED
    save_order(tx, o, actor, now, o["status"], string(d.get("note"), 300))
    return {"id": o["id"], "status": o["status"]}


# Deliveries


def delivered(tx, site, sh, row, today, short):
    x = shop.item(tx, site, sh, row.get("item"))
    check(x["active"], f"{x['name']} is no longer on the list.")
    lot = string(row.get("lot"), 60)
    require(shop.plain(lot), f"{x['name']}: enter the lot number.")
    until = shop.expiry(row.get("expiry"))
    require(until >= str(today), f"{x['name']}: this lot has expired. Refuse it.")
    require(
        short or until >= str(today + timedelta(days=SHORT_DAYS)),
        f"{x['name']} expires soon. Confirm that you still accept it.",
    )
    packs = integer(row.get("packs"), 10000)
    free = integer(row.get("free", 0), 10000, 0)
    size = integer(row.get("size"), 1000)
    price = integer(row.get("cost"), 10**8, 0)
    rate = integer(row.get("rate"), 40, 0)
    mrp = integer(row.get("mrp"), 10**8)
    net = packs * price
    tax = (net * rate + 50) // 100
    require(
        net + tax <= mrp * packs,
        f"{x['name']} costs more than its MRP. Check the price of one pack.",
    )
    return x, dict(
        item=x["id"],
        name=x["name"],
        maker=x["maker"],
        unit=x["unit"],
        lot=lot,
        expiry=until,
        packs=packs,
        free=free,
        size=size,
        cost=price,
        rate=rate,
        mrp=mrp,
        net=net,
        tax=tax,
    )


def receive(tx, actor, site, sh, now, d):
    """Add a delivery, or the stock on the shelf when the pharmacy starts here."""
    today = now.date()
    opening = d.get("opening") is True
    s = None if opening else supplier(tx, site, d.get("supplier"))
    o = order(tx, site, d["order"]) if d.get("order") and not opening else None
    if o:
        check(
            o["status"] in (APPROVED, PART) and o["supplier"] == s["id"],
            "Choose an approved order from this supplier.",
        )
    found = [
        delivered(tx, site, sh, row, today, d.get("short") is True)
        for row in rows(d.get("lines"), stock.LINES)
    ]
    require(found, "Add at least one medicine.")
    lots = [(x["id"], shop.batch_id(line["lot"])) for x, line in found]
    require(len(set(lots)) == len(lots), "The same lot is listed twice. Add it once.")
    expected = sum(line["net"] + line["tax"] for _, line in found)
    key, number, day, total, note = uid(), "", str(today), expected, ""
    if not opening:
        number = string(d.get("number"), 40)
        require(shop.plain(number), "Enter the supplier's bill number.")
        billed = as_date(d.get("date"))
        require(billed <= today, "The bill date is in the future.")
        day = str(billed)
        total = integer(d.get("total"), 10**10, 0)
        gap = abs(total - expected)
        note = string(d.get("note", ""), 300, True)
        require(
            gap <= 100 or note,
            f"The bill differs from these lines by {rupees(gap)}. Check the lines, or "
            "write why.",
        )
        lock = f"shop-invoice-{s['id']}-{digest(shop.plain(number))[:24]}"
        check(not tx.get(lock), "This supplier bill is already entered.")
        tx.put(lock, {"id": key})
    for x, line in found:
        units = (line["packs"] + line["free"]) * line["size"]
        # A registered pharmacy claims this GST back, so it is not part of the cost.
        value = line["net"] + (0 if sh["tax"] == "Regular" else line["tax"])
        stock.put_in(
            tx,
            site,
            x,
            actor,
            now,
            "Opening stock" if opening else "Received",
            line["lot"],
            expiry=line["expiry"],
            mrp=line["mrp"],
            size=line["size"],
            value=value,
            units=units,
            ref=number,
            supplier=s["name"] if s else "",
        )
        x["cost"] = line["cost"]
        if o:
            want = next((w for w in o["lines"] if w["item"] == x["id"]), None)
            if want:
                before = max(want["packs"] - want["got"], 0)
                want["got"] += line["packs"]
                left = max(want["packs"] - want["got"], 0)
                x["ordered"] = max(x["ordered"] - (before - left) * want["size"], 0)
        shop.keep(tx, site, x)
    r = dict(
        id=key,
        facility=site,
        opening=opening,
        supplier=s["id"] if s else "",
        supplierName=s["name"] if s else "Opening stock",
        licence=s["licence"] if s else "",
        address=s["address"] if s else "",
        number=number,
        date=day,
        total=total,
        expected=expected,
        note=note,
        order=o["number"] if o else "",
        lines=[line for _, line in found],
        by=actor["name"],
        at=now.isoformat(),
    )
    publish(
        tx,
        "shop-receipts-" + site,
        r,
        {k: r[k] for k in ("id", "supplierName", "number", "date", "total", "at")},
    )
    tx.put("shop-receipt-" + key, r)
    if opening:
        return {"id": key}
    if total:
        s["bills"][key] = dict(
            number=number,
            date=day,
            due=str(billed + timedelta(days=s["days"])),
            left=total,
        )
        check(len(s["bills"]) <= 100, "Record payments to this supplier first.")
        s["credit"] = settle(s, s["credit"])
    store(tx, site, s)
    entry(tx, s, "Delivery", total, actor, now, number=number, receipt=key)
    books.add(tx, site, now, deliveries=1, bought=total)
    if o:
        done = all(w["got"] >= w["packs"] for w in o["lines"])
        o["status"] = RECEIVED if done else PART
        save_order(tx, o, actor, now, "Delivery", number)
    return {"id": key}


def pay(tx, actor, site, sh, now, d):
    s = supplier(tx, site, d.get("supplier"))
    check(s["version"] == d.get("version"), "This supplier changed. Refresh.")
    amount = integer(d.get("amount"), 10**10)
    require(amount <= owed(s), "This is more than the pharmacy owes.")
    method = d.get("method")
    require(
        method in METHODS and d.get("confirmed") is True,
        "Confirm that this payment has already been made.",
    )
    day = as_date(d.get("date"))
    require(day <= now.date(), "The payment date is in the future.")
    settle(s, amount)
    s["version"] += 1
    store(tx, site, s)
    entry(
        tx,
        s,
        "Payment",
        -amount,
        actor,
        now,
        method=method,
        date=str(day),
        number=string(d.get("reference", ""), 100, method == "Cash"),
    )
    books.add(tx, site, now, paid=amount)
    return {"id": s["id"]}


def send_back(tx, actor, site, sh, now, d):
    """Return set-aside stock to a supplier for credit."""
    s = supplier(tx, site, d.get("supplier"))
    credit = integer(d.get("credit"), 10**10, 0)
    number = shop.number(sh, "note", now)
    lines, value = [], 0
    for row in rows(d.get("rows"), stock.LINES):
        x, b = stock.chosen(tx, site, sh, row)
        units = stock.some(x, row.get("units"), b["aside"], "set aside")
        value += stock.cost(b, units)
        stock.note(
            tx, site, x, b, "Sent back", actor, now, 0, -units,
            ref=number, supplier=s["name"],
        )  # fmt: skip
        shop.keep(tx, site, x)
        lines.append(
            dict(name=x["name"], lot=b["lot"], expiry=b["expiry"], units=units)
        )
    require(lines, "Choose the stock to send back.")
    shop.save(tx, site, sh)
    s["credit"] = settle(s, s["credit"] + credit)
    s["version"] += 1
    store(tx, site, s)
    entry(
        tx,
        s,
        "Sent back",
        -credit,
        actor,
        now,
        number=number,
        note=string(d.get("note", ""), 300, True),
        lines=lines,
    )
    books.add(tx, site, now, returned=credit, lost=max(value - credit, 0))
    return {"id": s["id"], "number": number}


def read(tx, actor, site, now, action, d):
    page = integer(d.get("page", -1), 100000, -1)
    if action == "buying":
        return dict(
            suppliers=sorted(
                (dict(x, owed=owed(x)) for x in suppliers(tx, site).values()),
                key=lambda x: x["name"].casefold(),
            ),
            orders=sorted(
                tx.get("shop-open-" + site, {}).values(),
                key=lambda x: x["at"],
                reverse=True,
            ),
        )
    if action == "orders":
        return listing(tx, "shop-orders-" + site, page)
    if action == "order":
        o = order(tx, site, d.get("id"))
        return dict(o, mayDecide=approver(tx, actor, site, o, str(now.date())))
    if action == "receipts":
        return listing(tx, "shop-receipts-" + site, page)
    if action == "receipt":
        r = tx.get("shop-receipt-" + ref(d.get("id")))
        check(r and r["facility"] == site, "Delivery unavailable.", 404)
        return r
    s = supplier(tx, site, d.get("supplier"))
    return dict(
        listing(tx, "shop-ledger-" + s["id"], page), supplier=dict(s, owed=owed(s))
    )


ACTIONS = {
    "supplier": save_supplier,
    "order": place,
    "decide": decide,
    "close-order": close,
    "receive": receive,
    "pay": pay,
    "send-back": send_back,
}
