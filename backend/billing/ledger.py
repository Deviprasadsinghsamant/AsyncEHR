"""INR self-pay ledger. All amounts in paise, no floats or payment gateway."""

from backend.admin.support import manages
from backend.clinical.records import (
    FDI,
    as_date,
    catalogue,
    check,
    document,
    find,
    integer,
    issue,
    ref,
    require,
    rows,
    string,
)


def report(tx, day):
    return tx.get(
        "money-" + str(day),
        {
            "billed": 0,
            "captured": 0,
            "credits": 0,
            "refunded": 0,
            "entries": [],
            "cash": 0,
        },
    )


def day_view(tx, day):
    from backend.billing.reconciliation import closing

    daily = report(tx, day)
    return {
        **{k: v for k, v in daily.items() if k != "chargeControl"},
        "reconciliation": closing(daily),
    }


def close_day(tx, d, actor, now):
    check(manages(actor), "The dentist or a manager closes the day.", 403)
    day = as_date(d.get("day"))
    require(day <= now.date(), "Cannot close a future day.")
    daily = report(tx, day)
    check(
        not daily.get("close") and d.get("count") == len(daily["entries"]),
        "Ledger changed or already closed. Refresh totals first.",
    )
    check(
        not daily.get("openShifts"),
        "Close all open shifts and approve variances first.",
    )
    check(
        d.get("shiftRevision", 0) == daily.get("shiftRevision", 0),
        "Refresh shift totals before closing.",
    )
    from backend.billing.reconciliation import closing

    controls = closing(daily)
    check(
        d.get("chargeRevision", 0) == controls["revision"],
        "Source charges changed. Refresh the ledger.",
    )
    if controls["unreviewed"]:
        controls["followUp"] = string(d.get("followUp"), 300)
    opening = integer(d.get("opening"), minimum=0)
    counted = integer(d.get("counted"), minimum=0)
    expected = opening + daily.get("cash", 0)
    daily["close"] = {
        "reconciliation": controls,
        "opening": opening,
        "counted": counted,
        "expected": expected,
        "variance": counted - expected,
        "reason": string(d.get("reason", ""), 300, counted == expected),
        "actor": actor["name"],
        "at": now.isoformat(),
    }
    tx.put("money-" + str(day), daily)


def bill(tx, p, action, d, actor, now):
    is_doctor = actor["role"] == "Dentist"
    if action == "quote":
        check(is_doctor, "Dentist approval required.", 403)
        lines = []
        for line in rows(d.get("lines")):
            item = find(catalogue(tx)["procedures"], ref(line.get("id")))
            check(
                item["active"] and item["price"] == line.get("price"),
                "Fee changed. Review the estimate.",
            )
            qty = integer(line.get("qty"), 100)
            site = line.get("site")
            require(
                type(site) is int and (site in FDI or site == 0),
                "Choose a valid treatment site.",
            )
            discount = integer(line.get("discount", 0), item["price"] * qty, 0)
            lines.append(
                dict(
                    procedure=item["id"],
                    name=item["name"],
                    price=item["price"],
                    qty=qty,
                    site=site,
                    discount=discount,
                    total=item["price"] * qty - discount,
                )
            )
        expires = as_date(d.get("expires"))
        require(lines and expires >= now.date(), "Add a procedure and check expiry.")
        q = issue(
            tx,
            p,
            "Quote",
            dict(
                expires=str(expires),
                lines=lines,
                total=sum(l["total"] for l in lines),
                terms=string(d.get("terms", ""), 500, True),
            ),
            actor,
            now,
        )
        q.update(accepted=[], billed=[])
        return
    doc = document(tx, p, d.get("id"))
    check(
        not doc.get("accountSite"),
        "Manage this invoice at the assigned billing desk.",
        403,
    )
    meta = find(p["timeline"], doc["id"])
    if action in ("accept", "invoice"):
        require(
            doc["kind"] == "Quote"
            and meta["status"] == "Issued"
            and as_date(doc["content"]["expires"]) >= now.date(),
            "Use a current quotation.",
        )
        lines = doc["content"]["lines"]
        selected = d.get("selected")
        require(
            isinstance(selected, list)
            and selected
            and all(type(i) is int and 0 <= i < len(lines) for i in selected)
            and len(set(selected)) == len(selected),
            "Select distinct procedure lines.",
        )
        evidence = string(d.get("evidence"), 500)
        if action == "accept":
            check(
                not set(selected).intersection(meta["accepted"]),
                "Line already accepted.",
            )
            meta["accepted"] += selected
            issue(
                tx,
                p,
                "Acceptance",
                dict(quote=meta["id"], selected=selected, evidence=evidence),
                actor,
                now,
            )
            return
        check(is_doctor, "Dentist must record the work performed.", 403)
        check(
            set(selected).issubset(meta["accepted"])
            and not set(selected).intersection(meta["billed"]),
            "Only accepted, unbilled procedures may be completed.",
        )
        meta["billed"] += selected
        performed = [lines[i] for i in selected]
        work = issue(
            tx,
            p,
            "Procedure",
            dict(quote=doc["id"], lines=performed, consent=evidence),
            actor,
            now,
        )
        amount = sum(x["total"] for x in performed)
        output = issue(
            tx,
            p,
            "Invoice",
            dict(work=work["id"], quote=meta["id"], lines=performed, total=amount),
            actor,
            now,
        )
        output.update(balance=amount, paid=0, credits=0)
        if meta.get("course"):
            output["course"] = meta["course"]
        key = "billed"
    else:
        amount = integer(d.get("amount"))
        if action == "refund":
            check(
                is_doctor and doc["kind"] == "Receipt",
                "Dentist must authorize this refund.",
                403,
            )
            check(
                amount <= doc["content"]["amount"] - meta["refunded"],
                "Amount exceeds the remaining payment.",
            )
            invoice = find(p["timeline"], doc["content"]["invoice"])
            invoice["paid"] -= amount
            invoice["balance"] += amount
            meta["refunded"] += amount
            output = issue(
                tx,
                p,
                "Refund",
                dict(
                    receipt=doc["id"],
                    invoice=invoice["id"],
                    amount=amount,
                    reason=string(d.get("reason")),
                    method=doc["content"]["method"],
                ),
                actor,
                now,
            )
            key = "refunded"
        else:
            check(
                doc["kind"] == "Invoice" and amount <= meta["balance"],
                "Amount exceeds the invoice balance.",
            )
            meta["balance"] -= amount
            if action == "pay":
                method = d.get("method")
                require(
                    method in ("Cash", "Card", "UPI", "Transfer")
                    and d.get("confirmed") is True,
                    "Confirm that payment has already been received.",
                )
                reference = string(d.get("reference", ""), 100, method == "Cash")
                if method != "Cash":
                    from backend.auth.staff import digest

                    k = "tender-" + digest(method + ":" + reference.casefold())
                    check(not tx.get(k), "Payment reference already posted.")
                    tx.put(k, {"invoice": doc["id"]})
                meta["paid"] += amount
                output = issue(
                    tx,
                    p,
                    "Receipt",
                    dict(
                        invoice=doc["id"],
                        amount=amount,
                        method=method,
                        reference=reference,
                        balance=meta["balance"],
                    ),
                    actor,
                    now,
                )
                output["refunded"] = 0
                key = "captured"
            else:
                check(
                    is_doctor and action == "credit", "Dentist approval required.", 403
                )
                meta["credits"] += amount
                output = issue(
                    tx,
                    p,
                    "Credit",
                    dict(
                        invoice=doc["id"], amount=amount, reason=string(d.get("reason"))
                    ),
                    actor,
                    now,
                )
                key = "credits"
    summary = report(tx, now.date())
    check(
        not summary.get("close"),
        "Today's ledger is closed. Post changes on a new business day.",
    )
    summary[key] += amount
    if key in ("captured", "refunded"):
        method = tx.get("document-" + output["id"])["content"]["method"]
        if method == "Cash":
            summary["cash"] = summary.get("cash", 0) + (
                amount if key == "captured" else -amount
            )
    summary["entries"].append(
        dict(
            id=output["id"],
            kind=output["kind"],
            patient=p["id"],
            amount=amount,
            time=now.isoformat(),
            by=actor["name"],
        )
    )
    tx.put("money-" + str(now.date()), summary)
    from backend.scheduling.queue import day_key, empty_day, empty_live

    daily = tx.get(day_key(now.date()), empty_day())
    daily["net"] = summary["captured"] - summary["refunded"]
    tx.put(day_key(now.date()), daily)
    live = tx.get("live", empty_live())
    live["version"] += 1
    tx.put("live", live)
