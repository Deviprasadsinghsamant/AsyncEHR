"""The sales counter: prescriptions to fill, bills, returns and the till.

The server works out every amount. tests/pharmacy_bills.json holds examples that
both this file and the screen must match.
"""

from datetime import timedelta

from backend.auth.staff import digest
from backend.billing import accounts
from backend.billing.ledger import report
from backend.clinical.records import (
    as_date,
    check,
    document,
    integer,
    issue,
    phone_index,
    record_key,
    ref,
    require,
    rows,
    string,
)
from backend.operations.common import PAGE, SUPERVISOR, publish
from backend.pharmacy import books, shop, stock
from backend.scheduling.queue import phone_number

RX, DESK = "Prescription", "Pharmacy"
BILL, CREDIT = "Pharmacy bill", "Pharmacy credit note"
CLINIC, OUTSIDE, NONE = "clinic", "outside", "none"
METHODS = ("Cash", "Card", "UPI", "Transfer")
LINES = 30
LOOKBACK_DAYS = 180
WAITING, PART, GIVEN = "Waiting", "Part given", "Given"
ELSEWHERE, WITHDRAWN = "Bought elsewhere", "Cancelled by the doctor"


# Amounts


def line_amounts(mrp, size, units, percent, rate, registered):
    """One line. A part pack is charged by the unit and never above its MRP."""
    gross = mrp * units // size
    off = gross * percent // 100
    net = gross - off
    taxable = (net * 200 + 100 + rate) // (2 * (100 + rate)) if registered else net
    return dict(gross=gross, discount=off, net=net, taxable=taxable, tax=net - taxable)


def payable(total):
    """Rounded down to a whole rupee, so a bill never passes the MRP."""
    return total - total % 100 if total >= 100 else total


def by_rate(lines):
    found = {}
    for x in lines:
        row = found.setdefault(str(x["rate"]), dict(taxable=0, tax=0))
        row["taxable"] += x["taxable"]
        row["tax"] += x["tax"]
    return found


# Prescriptions


def day_key(site, day):
    return f"shop-day-{site}-{day}"


def follow(tx, t):
    """Keep the day's list in step with one prescription."""
    tx.put("shop-rx-" + t["id"], t)
    key = day_key(t["facility"], t["day"])
    queue = tx.get(key, {})
    queue[t["id"]] = {
        k: t[k]
        for k in ("id", "patient", "name", "suffix", "doctor", "at", "count", "state")
    }
    tx.put(key, queue)


def tracker(tx, site, p, doc):
    """What has been given on one prescription so far."""
    found = tx.get("shop-rx-" + doc["id"])
    if found:
        if found["facility"] != site:
            check(
                found["state"] in (WAITING, ELSEWHERE),
                "Another pharmacy of this clinic has started this prescription.",
            )
            found["state"] = ELSEWHERE
            follow(tx, found)
            found.update(facility=site, state=WAITING)
        return found
    return dict(
        id=doc["id"],
        facility=site,
        patient=p["id"],
        name=p["name"],
        suffix=p["id"][-6:].upper(),
        doctor=doc["author"],
        at=doc["at"],
        day=doc["at"][:10],
        count=len(doc["content"]["rx"]),
        given={},
        state=WAITING,
    )


def arrived(tx, p, key, site, now):
    """A doctor signed a prescription. List it if this facility has a pharmacy."""
    if not site or not tx.get("shop-" + site):
        return
    doc = tx.get("document-" + key)
    if doc and doc["kind"] == RX:
        follow(tx, tracker(tx, site, p, doc))


def withdrawn(tx, key):
    """The doctor cancelled it. Tell them if medicines have already been given."""
    t = tx.get("shop-rx-" + key)
    if not t:
        return False
    supplied = t["state"] in (PART, GIVEN)
    t["state"] = WITHDRAWN
    follow(tx, t)
    return supplied


def person(p):
    return dict(
        id=p["id"],
        name=p["name"],
        phone=p["phone"],
        suffix=p["id"][-6:].upper(),
        allergies=(p.get("profile") or {}).get("allergies", ""),
        address=p.get("pharmacyAddress", ""),
    )


def chart(tx, key):
    p = tx.get(record_key(key))
    check(p, "Patient unavailable.", 404)
    return p


def prescriptions(tx, site, now, d):
    """Recent prescriptions of one patient, without the rest of the chart."""
    p = chart(tx, d.get("patient"))
    since = str(now.date() - timedelta(days=LOOKBACK_DAYS))
    metas = [x for x in p["timeline"] if x["kind"] == RX and x["at"][:10] >= since]
    if d.get("prescription"):
        metas = [x for x in metas if x["id"] == ref(d["prescription"])]
    metas = metas[:8]
    tx.prefetch(
        [f"{kind}-{x['id']}" for x in metas for kind in ("document", "shop-rx")]
    )
    found = []
    for meta in metas:
        doc = document(tx, p, meta["id"])
        t = tx.get("shop-rx-" + meta["id"]) or {}
        found.append(
            dict(
                id=doc["id"],
                at=doc["at"],
                doctor=doc["author"],
                status=doc["status"],
                state=t.get("state", WAITING),
                elsewhere=t.get("facility", site) != site,
                lines=[
                    dict(
                        {
                            k: x.get(k, "")
                            for k in (
                                "dose",
                                "route",
                                "timing",
                                "duration",
                                "quantity",
                                "directions",
                            )
                        },
                        medicine={
                            k: x["medicine"].get(k, "")
                            for k in ("id", "name", "ingredient", "strength", "form")
                        },
                        given=t.get("given", {}).get(str(n)),
                    )
                    for n, x in enumerate(doc["content"]["rx"])
                ],
            )
        )
    return dict(person=person(p), prescriptions=found)


def search(tx, d):
    people = tx.get(phone_index(string(d.get("phone"), 24)), {}).get("people", [])
    return dict(
        items=[
            {k: v for k, v in x.items() if k in ("name", "id", "dob", "age", "ageAt")}
            for x in people
            if not x.get("duplicateOf")
        ]
    )


def queue(tx, site, now, d):
    day = as_date(d.get("day") or str(now.date()))
    require(day <= now.date(), "Choose today or an earlier day.")
    found = tx.get(day_key(site, day), {})
    return dict(day=str(day), items=sorted(found.values(), key=lambda x: x["at"]))


def skip(tx, actor, site, sh, now, d):
    """Clear a prescription that will not be filled here."""
    p = chart(tx, d.get("patient"))
    t = tracker(tx, site, p, signed_rx(tx, p, d.get("prescription")))
    check(t["state"] in (WAITING, PART), "This prescription is already finished.")
    t["state"] = ELSEWHERE if t["state"] == WAITING else GIVEN
    follow(tx, t)
    return {"id": t["id"], "state": t["state"]}


def signed_rx(tx, p, key):
    doc = document(tx, p, key)
    check(doc["kind"] == RX, "Choose a prescription.")
    check(
        doc["status"] == "Issued",
        "The doctor cancelled this prescription. Do not give these medicines.",
    )
    return doc


# The till


def till(tx, site, actor):
    held = tx.get(f"shop-till-{site}-{actor['id']}") or {}
    s = tx.get("shift-" + held["shift"]) if held.get("shift") else None
    return s if s and s["state"] == "Open" else None


def open_till(tx, actor, site, sh, now, d):
    check(not till(tx, site, actor), "Your till is already open.")
    result = accounts.manage_shift(tx, site, actor, "open", d, now, DESK)
    tx.put(f"shop-till-{site}-{actor['id']}", {"shift": result["id"]})
    return result


def close_till(tx, actor, site, sh, now, d):
    s = till(tx, site, actor)
    check(s, "Your till is not open.")
    return accounts.manage_shift(tx, site, actor, "close", dict(d, shift=s["id"]), now)


def approve_till(tx, actor, site, sh, now, d):
    """A manager may approve pharmacy tills. Others need the finance supervisor."""
    check(
        accounts.shift(tx, site, d.get("shift")).get("desk") == DESK,
        "This till belongs to Billing. The finance supervisor approves it there.",
        403,
    )
    return accounts.manage_shift(
        tx, site, dict(actor, role=SUPERVISOR), "approve", d, now
    )


def differences(tx, site):
    """Pharmacy tills counted with a difference that nobody has approved yet.

    The list of tills marks the pages on which every till is closed, so only the
    others are read.
    """
    key = "shifts-" + site
    head = tx.get(key) or {"size": 0}
    closed = head.get("settled", {})
    pages = [n for n in range(-(-head["size"] // PAGE)) if str(n) not in closed][-8:]
    tx.prefetch([f"{key}-{n}" for n in pages])
    found = []
    for x in (x for n in pages for x in tx.get(f"{key}-{n}", {}).values()):
        if x["state"] == "Variance" and x.get("desk") == DESK:
            expected = x["opening"] + x["cash"]
            found.append(dict(x, expected=expected, counted=expected + x["variance"]))
    return sorted(found, key=lambda x: (x["day"], x["slot"]))


def post(tx, s, site, kind, amount, method, now, key, pid, actor):
    sale = kind == BILL
    accounts.daily_post(tx, s, "Invoice" if sale else "Credit", amount, "", now)
    accounts.daily_post(tx, s, "Receipt" if sale else "Refund", amount, method, now)
    ledger = report(tx, now.date())
    share = ledger.setdefault("pharmacy", dict(sales=0, refunds=0))
    share["sales" if sale else "refunds"] += amount
    tx.put("money-" + str(now.date()), ledger)
    publish(
        tx,
        "postings-" + s["id"],
        {"id": key},
        dict(
            id=key,
            kind=kind,
            patient=pid,
            amount=amount,
            method=method,
            shift=s["id"],
            by=actor["name"],
            time=now.isoformat(),
        ),
    )


def tender(tx, d, amount, key):
    """The method and its reference, which may be used once."""
    if not amount:
        return "", ""
    method = d.get("method")
    require(
        method in METHODS and d.get("confirmed") is True,
        "Confirm that the money has changed hands.",
    )
    reference = string(d.get("reference", ""), 100, method == "Cash")
    if reference:
        lock = "tender-" + digest(method + ":" + reference.casefold())
        check(not tx.get(lock), "This payment reference is already used.")
        tx.put(lock, {"sale": key})
    return method, reference


def sale_id(site, number):
    return digest("sale:" + site + ":" + number)[:32]


# Selling


def basket(tx, site, sh, d, now, percent):
    registered = sh["tax"] == "Regular"
    lines, seen = [], set()
    for row in rows(d.get("lines"), LINES):
        x, b = stock.chosen(tx, site, sh, row)
        check(x["active"], f"{x['name']} is no longer sold here.")
        require((x["id"], b["id"]) not in seen, f"{x['name']} is listed twice.")
        seen.add((x["id"], b["id"]))
        check(
            b["expiry"] >= str(now.date()),
            f"{x['name']}, lot {b['lot']}, has expired. Set it aside.",
        )
        units = stock.some(x, row.get("units"), b["units"], "left in this batch")
        require(
            x["loose"] or units % b["size"] == 0,
            f"{x['name']} is sold in full packs of {b['size']}.",
        )
        index = row.get("line")
        require(
            index is None or (type(index) is int and 0 <= index < LINES),
            "Choose a line of the prescription.",
        )
        lines.append(
            dict(
                {k: x[k] for k in ("name", "maker", "unit", "schedule", "hsn")},
                item=x["id"],
                batch=b["id"],
                lot=b["lot"],
                expiry=b["expiry"],
                mrp=b["mrp"],
                size=b["size"],
                units=units,
                rate=x["tax"] if registered else 0,
                rx=index,
                more=row.get("more") is True,
                agreed=string(row.get("agreed", ""), 120, True),
                **line_amounts(
                    b["mrp"], b["size"], units, percent, x["tax"], registered
                ),
            )
        )
    require(lines, "Add at least one medicine.")
    return lines


def match(tx, site, sh, p, doc, lines, d):
    """Check each line against the prescription and note what was given."""
    t = tracker(tx, site, p, doc)
    wanted = doc["content"]["rx"]
    repeat = string(d.get("repeat", ""), 200, True)
    for x in lines:
        if x["rx"] is None:
            check(
                x["schedule"] == shop.OPEN,
                f"{x['name']} needs a prescription. Match it to a line.",
            )
            continue
        require(x["rx"] < len(wanted), "Choose a line of the prescription.")
        asked = wanted[x["rx"]]["medicine"]
        same = shop.item(tx, site, sh, x["item"])["medicine"] == asked["id"]
        require(
            same or x["agreed"],
            f"{x['name']} is not linked to {asked['name']}. Write which doctor agreed "
            "to the change, or link the medicine in Stock.",
        )
        before = t["given"].get(str(x["rx"]))
        require(
            not before or not before["done"] or repeat,
            f"{asked['name']} was already given on this prescription. Write what the "
            "doctor allowed.",
        )
    for x in lines:
        if x["rx"] is not None:
            g = t["given"].setdefault(str(x["rx"]), dict(units=0, unit="", done=False))
            g.update(units=g["units"] + x["units"], unit=x["unit"])
    for n in {x["rx"] for x in lines if x["rx"] is not None}:
        t["given"][str(n)]["done"] = not any(x["more"] for x in lines if x["rx"] == n)
    done = [t["given"].get(str(n), {}).get("done") for n in range(len(wanted))]
    t["state"] = GIVEN if all(done) else PART
    follow(tx, t)
    return repeat


def sell(tx, actor, site, sh, now, d):
    s = till(tx, site, actor)
    check(s, "Open your till first.")
    basis = d.get("basis")
    require(basis in (CLINIC, OUTSIDE, NONE), "Choose how the medicine is being sold.")
    percent = integer(d.get("discount", 0), sh["discount"], 0)
    lines = basket(tx, site, sh, d, now, percent)
    p = chart(tx, d["patient"]) if d.get("patient") else None
    name = p["name"] if p else string(d.get("name", ""), 120, basis == NONE)
    name = name or "Counter sale"
    phone = p["phone"] if p else string(d.get("phone", ""), 24, True)
    if phone and not p:
        phone = phone_number(phone)
    address = string(d.get("address", ""), 200, True)
    needs = [x for x in lines if x["schedule"] != shop.OPEN]
    prescriber, repeat = None, ""
    if basis == CLINIC:
        require(p, "Choose the patient.")
        doc = signed_rx(tx, p, d.get("prescription"))
        repeat = match(tx, site, sh, p, doc, lines, d)
        prescriber = dict(
            name=doc["author"],
            address=doc["content"].get("facility") or doc["clinic"],
            registration=doc["content"].get("registration", ""),
            date=doc["at"][:10],
        )
    else:
        require(
            all(x["rx"] is None for x in lines), "Choose the clinic's prescription."
        )
        if basis == OUTSIDE:
            written = as_date(d.get("written"))
            require(written <= now.date(), "The prescription date is in the future.")
            prescriber = dict(
                name=string(d.get("doctor"), 120),
                address=string(d.get("doctorAddress"), 200),
                registration=string(d.get("doctorNumber", ""), 60, True),
                date=str(written),
            )
        else:
            check(
                not needs,
                f"{needs[0]['name']} needs a prescription." if needs else "",
            )
    require(
        address or not needs,
        "Enter the patient's address. The register needs it for this medicine.",
    )
    total = sum(x["net"] for x in lines)
    amount = payable(total)
    check(d.get("total") == amount, "Prices or stock changed. Check the bill again.")
    number = shop.number(sh, "bill", now)
    shop.save(tx, site, sh)
    key = sale_id(site, number)
    method, reference = tender(tx, d, amount, key)
    for x in lines:
        shelf = shop.item(tx, site, sh, x["item"])
        b = shelf["batches"][x["batch"]]
        x["cost"] = stock.cost(b, x["units"])
        x["returned"] = 0
        stock.note(
            tx, site, shelf, b, "Sold", actor, now, -x["units"],
            ref=number, who=name, phone=phone,
        )  # fmt: skip
        shop.keep(tx, site, shelf)
    c = dict(
        id=key,
        number=number,
        facility=site,
        at=now.isoformat(),
        by=actor["name"],
        actor=actor["id"],
        basis=basis,
        patient=p["id"] if p else "",
        prescription=ref(d["prescription"]) if basis == CLINIC else "",
        name=name,
        phone=phone,
        address=address,
        prescriber=prescriber,
        repeat=repeat,
        lines=lines,
        percent=percent,
        gross=sum(x["gross"] for x in lines),
        discount=sum(x["discount"] for x in lines),
        total=total,
        rounding=amount - total,
        amount=amount,
        tax=by_rate(lines) if sh["tax"] == "Regular" else {},
        method=method,
        reference=reference,
        shop=letterhead(sh),
        refunded=0,
        credits=[],
        revision=1,
    )
    if p and address and p.get("pharmacyAddress") != address:
        p["pharmacyAddress"] = address
        tx.put(record_key(p["id"]), p)
    save_sale(tx, c)
    post(tx, s, site, BILL, amount, method, now, key, c["patient"], actor)
    books.sold(
        tx,
        site,
        now,
        amount=amount,
        method=method,
        taxes=c["tax"],
        bills=1,
        sales=amount,
        discount=c["discount"],
        rounding=c["rounding"],
        cost=sum(x["cost"] for x in lines),
    )
    for n, x in enumerate(lines):
        if x["schedule"] == shop.H1:
            h1(tx, site, now, c, x, f"{key}-{n}", x["units"], number)
    if p:
        issue(tx, p, BILL, printed(c), actor, now, release=True)
        tx.put(record_key(p["id"]), p)
    return {"id": key, "number": number, "amount": amount, "patient": c["patient"]}


def letterhead(sh):
    return {
        k: sh[k]
        for k in (
            "name",
            "address",
            "phone",
            "licence",
            "pharmacist",
            "registration",
            "tax",
            "gstin",
        )
    }


def printed(c):
    """What the patient's copy shows. Costs and stock numbers stay inside."""
    hide = ("item", "batch", "cost", "rx", "more", "returned")
    return dict(
        {
            k: v
            for k, v in c.items()
            if k not in ("facility", "actor", "phone", "revision", "credits", "id")
        },
        lines=[{k: v for k, v in x.items() if k not in hide} for x in c["lines"]],
    )


def save_sale(tx, c):
    publish(
        tx,
        "shop-sales-" + c["facility"],
        c,
        {k: c[k] for k in ("id", "number", "name", "at", "amount", "refunded", "by")},
    )
    tx.put("shop-sale-" + c["id"], c)


def h1(tx, site, now, c, x, key, units, number):
    books.record_h1(
        tx,
        site,
        now,
        key,
        number=number,
        name=c["name"],
        address=c["address"],
        doctor=c["prescriber"]["name"],
        doctorAddress=c["prescriber"]["address"],
        medicine=x["name"],
        maker=x["maker"],
        lot=x["lot"],
        expiry=x["expiry"],
        units=units,
        unit=x["unit"],
    )


def sale(tx, site, d):
    if d.get("number"):
        key = sale_id(site, string(d["number"], 16).upper())
    else:
        key = ref(d.get("id"))
    c = tx.get("shop-sale-" + key)
    check(c and c["facility"] == site, "No bill with this number.", 404)
    return c


# Returns


def give_back(tx, actor, site, sh, now, d):
    """Refund part or all of a bill. Returned medicine is set aside by default."""
    c = sale(tx, site, {"id": d.get("id")})
    check(c["revision"] == d.get("revision"), "This bill changed. Open it again.")
    s = till(tx, site, actor)
    check(s, "Open your till first.")
    days = (now.date() - as_date(c["at"][:10])).days
    check(
        days <= sh["returnDays"],
        f"Returns are taken for {sh['returnDays']} days after the sale.",
    )
    reason = string(d.get("reason"), 300)
    back, seen, cost = [], set(), 0
    for row in rows(d.get("lines"), LINES):
        n = integer(row.get("line"), len(c["lines"]) - 1, 0)
        require(n not in seen, "List each medicine once.")
        seen.add(n)
        x = c["lines"][n]
        left = x["units"] - x["returned"]
        units = stock.some(x, row.get("units"), left, "left to return")
        before = {k: x[k] * x["returned"] // x["units"] for k in ("net", "taxable")}
        spent = x["cost"] * x["returned"] // x["units"]
        x["returned"] += units
        after = {k: x[k] * x["returned"] // x["units"] for k in ("net", "taxable")}
        net = after["net"] - before["net"]
        taxable = after["taxable"] - before["taxable"]
        value = x["cost"] * x["returned"] // x["units"] - spent
        cost += value
        sell_again = row.get("resell") is True
        check(
            not sell_again or x["expiry"] >= str(now.date()),
            f"{x['name']} has expired. It cannot go back on sale.",
        )
        back.append(
            dict(
                {k: x[k] for k in ("name", "maker", "lot", "expiry", "unit", "rate")},
                units=units,
                net=net,
                taxable=taxable,
                tax=net - taxable,
                resell=sell_again,
                line=n,
            )
        )
        shelf = shop.item(tx, site, sh, x["item"])
        open_batch = shelf["batches"].get(x["batch"])
        stock.put_in(
            tx,
            site,
            shelf,
            actor,
            now,
            "Returned by patient",
            x["lot"],
            # The MRP may have changed since the sale.
            **{k: (open_batch or x)[k] for k in ("expiry", "mrp", "size")},
            value=value,
            units=units if sell_again else 0,
            aside=0 if sell_again else units,
            ref=c["number"],
            who=c["name"],
            phone=c["phone"],
            reason=reason,
        )
        shop.keep(tx, site, shelf)
    require(back, "Choose the medicines being returned.")
    # Share the rounding, so a full return gives back exactly what was paid.
    returned = sum(x["net"] * x["returned"] // x["units"] for x in c["lines"])
    amount = (c["amount"] * returned // c["total"] if c["total"] else 0) - c["refunded"]
    check(d.get("total") == amount, "The refund changed. Check it again.")
    number = shop.number(sh, "credit", now)
    shop.save(tx, site, sh)
    method, reference = tender(tx, d, amount, number)
    note = dict(
        number=number,
        bill=c["number"],
        billed=c["at"][:10],
        at=now.isoformat(),
        by=actor["name"],
        name=c["name"],
        lines=back,
        amount=amount,
        method=method,
        reference=reference,
        reason=reason,
        tax=by_rate(back) if c["tax"] else {},
        shop=c["shop"],
    )
    c["credits"].append(note)
    c["refunded"] += amount
    c["revision"] += 1
    save_sale(tx, c)
    post(
        tx,
        s,
        site,
        CREDIT,
        amount,
        method,
        now,
        sale_id(site, number),
        c["patient"],
        actor,
    )
    books.sold(
        tx,
        site,
        now,
        amount=amount,
        method=method,
        taxes=note["tax"],
        sign=-1,
        refunds=1,
        refunded=amount,
        restored=cost,
    )
    for x in back:
        if c["lines"][x["line"]]["schedule"] == shop.H1:
            key = f"{sale_id(site, number)}-{x['line']}"
            h1(tx, site, now, c, c["lines"][x["line"]], key, -x["units"], number)
    if c["patient"]:
        p = chart(tx, c["patient"])
        issue(tx, p, CREDIT, note, actor, now, release=True)
        tx.put(record_key(p["id"]), p)
    return {"id": c["id"], "number": number, "amount": amount, "patient": c["patient"]}


ACTIONS = {
    "skip": skip,
    "open-till": open_till,
    "close-till": close_till,
    "sell": sell,
    "refund": give_back,
}
