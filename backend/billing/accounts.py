"""Event-linked OPD charges, immutable postings and cash reconciliation in paise."""

from backend.auth.jobs import others
from backend.auth.staff import digest
from backend.billing import reconciliation
from backend.billing.ledger import report
from backend.clinical.records import (
    check,
    find,
    integer,
    issue,
    record_key,
    ref,
    require,
    string,
    uid,
)
from backend.facilities.directory import DIRECTORY_KEY
from backend.operations.common import SUPERVISOR, publish
from backend.scheduling.queue import day_key, empty_day


def account(tx, site, pid):
    return tx.get(
        "account-" + site + "-" + pid,
        dict(
            id=pid,
            facility=site,
            version=0,
            charges={},
            invoices={},
            deposits=0,
            received=0,
            refunded=0,
            billed=0,
            credits=0,
        ),
    )


def totals(a):
    outstanding = list(a["invoices"].values())
    return dict(
        invoiced=a["billed"] - a["credits"],
        allocated=sum(x["paid"] for x in outstanding),
        deposit=a["deposits"],
        due=sum(x["balance"] for x in outstanding),
        net=a["received"] - a["refunded"],
        unbilled=sum(x["total"] or 0 for x in a["charges"].values()),
        needsPricing=sum(x["total"] is None for x in a["charges"].values()),
    )


def save(tx, a, patient, now):
    a["version"] += 1
    a["updated"] = now.isoformat()
    summary = dict(
        id=a["id"],
        name=patient["name"],
        ending=patient["phone"][-4:],
        updated=a["updated"],
        charges=len(a["charges"]),
        **totals(a),
    )
    publish(tx, "accounts-" + a["facility"], a, summary)
    tx.put("account-" + a["facility"] + "-" + a["id"], a)


def capture(tx, row, kind, price, now):
    # Performed services have a unique business key independent of request receipts.
    key = "source-" + kind + "-" + row["id"]
    prior = tx.get(key)
    if prior:
        check(
            prior.get("patient") == row["patient"]
            and prior.get("facility") == row["facility"],
            "Source assigned to a different account.",
        )
        return
    site = row["facility"]
    a = account(tx, site, row["patient"])
    pid = a["id"]
    item = dict(
        id=uid(),
        source=key,
        encounter=row.get("encounter", row["id"]),
        facility=site,
        performed=now.isoformat(),
        category=kind,
        department=price.get("department", row.get("serviceName", "")),
        name=price["name"],
        code=price.get("code", ""),
        version=price.get("version"),
        qty=1,
        price=price.get("price"),
        total=price.get("price"),
        discount=0,
        tax=0,
        taxBasis="No additional tax",
        status="Needs pricing"
        if price.get("price") is None
        else price.get("status", "Pending"),
    )
    if price.get("package"):
        item["package"] = price["package"]
    marker = {
        "id": item["id"],
        "patient": pid,
        "facility": site,
        "original": dict(item),
    }
    reconciliation.captured(tx, row, kind, marker, item, now)
    a["charges"][item["id"]] = item
    save(tx, a, tx.get(record_key(pid)), now)


def consultation(tx, row, now):
    site = row["facility"]
    if not tx.get(DIRECTORY_KEY).get("operations", {}).get(site, {}).get("enabled"):
        return
    rate = row.get("consultationPrice") or dict(
        name=row["serviceName"],
        code=row["service"],
        price=row.get("tariff"),
        version=row.get("directoryRevision"),
    )
    capture(tx, row, "Consultation", rate, now)


def shift(tx, site, sid):
    s = tx.get("shift-" + ref(sid))
    check(s and s["facility"] == site, "Till unavailable.", 403)
    return s


def save_shift(tx, s):
    publish(
        tx,
        "shifts-" + s["facility"],
        s,
        {
            k: s.get(k)
            for k in (
                "countedBy",
                "id",
                "till",
                "day",
                "operator",
                "name",
                "state",
                "version",
                "cash",
                "opening",
                "variance",
                "reason",
                "desk",
            )
        },
    )
    tx.put("shift-" + s["id"], s)


def approver(tx, s, actor, day):
    """A second person approves a till. One person running a clinic approves their own."""
    own = actor["id"] in (s.get("countedBy"), s["operator"])
    return (
        actor["role"] == SUPERVISOR
        and s["state"] == "Variance"
        and not (
            own
            and others(
                tx, tx.get(DIRECTORY_KEY, {}), actor, SUPERVISOR, s["facility"], day
            )
        )
    )


def manage_shift(tx, site, actor, action, d, now, desk="Billing"):
    day = str(now.date())
    if action == "open":
        check(not report(tx, day).get("close"), "Business day already closed.")
        till = string(d.get("till"), 40)
        key = "till-" + site + "-" + digest(till.casefold())
        check(not tx.get(key), "Till already open or pending approval.")
        s = dict(
            id=uid(),
            operator=actor["id"],
            name=actor["name"],
            facility=site,
            till=till,
            desk=desk,
            lock=key,
            day=day,
            opened=now.isoformat(),
            opening=integer(d.get("opening"), minimum=0),
            cash=0,
            receipts=0,
            refunds=0,
            variance=0,
            state="Open",
            version=1,
        )
        tx.put(key, {"shift": s["id"]})
        daily = report(tx, day)
        daily["openShifts"] = daily.get("openShifts", 0) + 1
        tx.put("money-" + day, daily)
    else:
        s = shift(tx, site, d.get("shift"))
        check(
            s["version"] == d.get("version"), "Shift changed. Refresh before closing."
        )
        supervisor = actor["role"] == SUPERVISOR
        if action == "close":
            check(
                s["state"] == "Open" and (s["operator"] == actor["id"] or supervisor),
                "Only the operator or a supervisor may count this till.",
                403,
            )
            counted = integer(d.get("counted"), 10**12, 0)
            expected = s["opening"] + s["cash"]
            require(
                counted == expected or str(d.get("reason") or "").strip(),
                "The cash does not match the till. Count again, or write the reason.",
            )
            s.update(
                counted=counted,
                expected=expected,
                variance=counted - expected,
                reason=string(d.get("reason", ""), 300, counted == expected),
                countedBy=actor["id"],
                countedAt=now.isoformat(),
                state="Variance" if counted != expected else "Closed",
            )
        else:
            check(
                action == "approve" and approver(tx, s, actor, day),
                "A separate finance supervisor must approve this variance.",
                403,
            )
            s.update(
                state="Closed",
                approvedBy=actor["id"],
                approval=string(d.get("reason"), 300),
            )
            if actor["id"] in (s["countedBy"], s["operator"]):
                # Nobody else at this clinic could approve it.
                s["approvedAlone"] = True
        s["version"] += 1
        if s["state"] == "Variance" or action == "approve":
            daily = report(tx, s["day"])
            daily["pilotVariances"] = max(
                0,
                daily.get("pilotVariances", 0)
                + (1 if s["state"] == "Variance" else -1),
            )
            daily["shiftRevision"] = daily.get("shiftRevision", 0) + 1
            tx.put("money-" + s["day"], daily)
        if s["state"] == "Closed":
            s["closed"] = now.isoformat()
            tx.put(s["lock"], {})
            daily = report(tx, s["day"])
            daily["openShifts"] -= 1
            tx.put("money-" + s["day"], daily)
    save_shift(tx, s)
    return {"id": s["id"]}


def daily_post(tx, s, kind, amount, method, now):
    day = now.date()
    key = "money-" + str(day)
    ledger = report(tx, day)
    check(
        not ledger.get("close") and s["day"] == str(day) and s["state"] == "Open",
        "Use an open shift for today.",
    )
    column = {
        "Invoice": "billed",
        "Receipt": "captured",
        "Credit": "credits",
        "Refund": "refunded",
    }.get(kind)
    if column:
        ledger["shiftRevision"] = ledger.get("shiftRevision", 0) + 1
        ledger[column] += amount
        if kind in ("Receipt", "Refund"):
            net = amount if kind == "Receipt" else -amount
            s["receipts" if kind == "Receipt" else "refunds"] += amount
            hours = ledger.setdefault("shiftHours", {})
            h = str(now.hour)
            hours[h] = hours.get(h, 0) + net
            if method == "Cash":
                s["cash"] += net
                ledger["cash"] = ledger.get("cash", 0) + net
        counts = ledger.setdefault("shiftCounts", {})
        counts[kind] = counts.get(kind, 0) + 1
        tx.put(key, ledger)
        daily = tx.get(day_key(day), empty_day())
        daily["net"] = ledger["captured"] - ledger["refunded"]
        tx.put(day_key(day), daily)
    s["version"] += 1
    save_shift(tx, s)


def posting(tx, site, actor, action, d, now, *, payer=None):
    pid = ref(d.get("patient"))
    p = tx.get(record_key(pid))
    check(p, "Patient unavailable.", 404)
    a = account(tx, site, pid)
    check(
        a["version"] == d.get("version"), "Account changed. Check the statement first."
    )
    s = shift(tx, site, d.get("shift"))
    check(s["operator"] == actor["id"], "Open your own till.", 403)
    supervisor = actor["role"] == SUPERVISOR
    method = ""
    amount = 0
    content = {
        "facility": tx.get(DIRECTORY_KEY)["items"][site]["name"],
        "till": s["till"],
    }
    if action == "price":
        check(supervisor, "Finance supervisor required.", 403)
        line = a["charges"].get(ref(d.get("line")))
        check(line, "Charge unavailable.")
        mode = d.get("mode")
        require(
            mode in ("Priced", "Included", "Waived", "External"),
            "Choose how to bill this service.",
        )
        price = integer(d.get("amount")) if mode == "Priced" else 0
        discount = integer(d.get("discount", 0), price, 0)
        line.update(
            price=price,
            discount=discount,
            total=price - discount,
            status=mode,
            reason=string(d.get("reason"), 300),
        )
        content.update(line=dict(line))
        kind = "Pricing"
    elif action == "invoice":
        selected = d.get("lines")
        require(
            isinstance(selected, list)
            and 1 <= len(selected) <= 40
            and all(isinstance(k, str) for k in selected)
            and len(set(selected)) == len(selected),
            "Choose distinct pending charges.",
        )
        lines = []
        for k in selected:
            line = a["charges"].pop(ref(k), None)
            check(
                line and line["total"] is not None, "Already invoiced or needs pricing."
            )
            lines.append(line)
        amount = sum(x["total"] for x in lines)
        a["billed"] += amount
        content.update(lines=lines, total=amount, payer="Self-pay")
        kind = "Invoice"
    elif action == "settle-stay":
        check(supervisor, "Finance supervisor required.", 403)
        stay = ref(d.get("stay"))
        entry = a.get("departures", {}).get(stay)
        check(
            entry and entry["state"] == "Open" and not a.get("inpatientStay"),
            "Choose an open departure.",
        )
        check(
            not a["charges"] and not totals(a)["due"] and not a["deposits"],
            "Resolve pending charges, outstanding invoices and deposits first.",
        )
        keys = ["order-" + k for k in entry.get("investigations", [])]
        tx.prefetch(keys)
        for key in keys:
            order = tx.get(key)
            check(
                order
                and order["patient"] == pid
                and (
                    order.get("performed")
                    or order["status"] in ("Cancelled", "Declined")
                ),
                "Resolve unperformed in-house investigations before closing the account.",
            )
        entry.update(state="Settled", by=actor["name"], settled=now.isoformat())
        kind = "Statement"
        content.update(totals(a), stay=stay, status="Settled")
    elif action == "statement":
        check(
            not totals(a)["needsPricing"],
            "Complete pricing before issuing the statement.",
        )
        kind = "Statement"
        content.update(totals(a), pendingServices=list(a["charges"].values()))
    else:
        amount = integer(d.get("amount"))
        content["amount"] = amount
        if action in ("credit", "refund", "reverse"):
            check(supervisor, "Finance supervisor required.", 403)
            content["reason"] = string(d.get("reason"), 300)
        if action in ("receive", "refund"):
            method = d.get("method")
            require(
                method in ("Cash", "Card", "UPI", "Transfer")
                and d.get("confirmed") is True,
                "Confirm the actual transfer of funds.",
            )
            reference = string(d.get("reference", ""), 100, method == "Cash")
            if reference:
                key = "tender-" + digest(method + ":" + reference.casefold())
                check(not tx.get(key), "Reference already posted.")
                tx.put(key, dict(patient=pid, shift=s["id"]))
            content.update(method=method, reference=reference)
            if action == "refund":
                check(a["deposits"] >= amount, "Refund exceeds unapplied credit.")
                a["deposits"] -= amount
                a["refunded"] += amount
                kind = "Refund"
            else:
                a["received"] += amount
                a["deposits"] += amount
                kind = "Receipt"
        if action in ("apply", "reverse", "credit") or (
            action == "receive" and d.get("invoice")
        ):
            iid = ref(d.get("invoice"))
            inv = a["invoices"].get(iid)
            check(inv, "Select an invoice from this account.")
            meta = find(p["timeline"], iid)
            content["invoice"] = iid
            if inv.get("claim"):
                check(
                    action not in ("credit", "reverse"),
                    "Resolve the payer claim before adjusting this invoice.",
                )
                check(
                    amount <= inv["balance"] - inv["reserved"],
                    "Payment exceeds the unreserved patient share.",
                )
            if action == "credit":
                check(
                    amount <= inv["balance"] + inv["paid"],
                    "Credit exceeds invoice net.",
                )
                excess = max(amount - inv["balance"], 0)
                inv["credits"] += amount
                inv["paid"] -= excess
                a["credits"] += amount
                a["deposits"] += excess
                content["returnedToDeposit"] = excess
                kind = "Credit"
            elif action == "reverse":
                check(amount <= inv["paid"], "Reversal exceeds active allocations.")
                inv["paid"] -= amount
                a["deposits"] += amount
                kind = "Reversal"
            else:
                check(
                    amount <= min(inv["balance"], a["deposits"]),
                    "Allocation exceeds balance or available funds.",
                )
                inv["paid"] += amount
                a["deposits"] -= amount
                kind = "Receipt" if action == "receive" else "Allocation"
            inv["balance"] = inv["total"] - inv["paid"] - inv["credits"]
            meta.update(
                balance=inv["balance"], paid=inv["paid"], credits=inv["credits"]
            )
            content["balance"] = inv["balance"]
        else:
            require(action in ("receive", "refund"), "Invalid posting.")
    if payer:
        content.update(payer=payer)
    daily_post(tx, s, kind, amount, method, now)
    content.update(
        ledger="Facility" if a.get("departures") or a.get("inpatientStay") else "OPD",
        depositBalance=a["deposits"],
    )
    out = issue(tx, p, kind, content, actor, now)
    out["accountSite"] = site
    if kind in ("Pricing", "Invoice"):
        for charge in [content["line"]] if kind == "Pricing" else content["lines"]:
            reconciliation.posted(tx, site, pid, charge, out, actor, now)
    if kind == "Invoice":
        inv = dict(id=out["id"], total=amount, paid=0, credits=0, balance=amount)
        a["invoices"][out["id"]] = inv
        out.update(inv)
    doc = tx.get("document-" + out["id"])
    entry = dict(
        id=out["id"],
        kind=kind,
        patient=pid,
        amount=amount,
        method=method,
        shift=s["id"],
        by=actor["name"],
        time=now.isoformat(),
    )
    publish(tx, "postings-" + s["id"], {"id": out["id"]}, entry)
    tx.put(
        "posting-" + out["id"],
        dict(entry, facility=site, version=a["version"] + 1, document=doc["id"]),
    )
    p["version"] += 1
    tx.put(record_key(pid), p)
    save(tx, a, p, now)
    return dict(id=out["id"], totals=totals(a))
