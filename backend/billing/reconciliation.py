"""Transactional source-day index. Monetary postings stay on their own business day."""

import json
from datetime import timedelta

from backend.auth.staff import digest
from backend.billing.ledger import report
from backend.clinical.records import as_date, check, integer, require, string, uid
from backend.operations.common import SUPERVISOR, listing

PAGE = 12
EXEMPT = ("Waived", "Included", "External")
DIAGNOSTIC = ("Imaging", "Laboratory")


def pointer(site, day, page):
    return f"charge-day-{site}-{day}-{page}"


def summary(daily, site):
    return daily.get("chargeControl", {}).get(site, {})


def state(line, invoiced=False):
    if line["status"] in EXEMPT:
        return line["status"]
    if line.get("total") is None:
        return "Needs pricing"
    return "Billed" if invoiced else "Unbilled"


def adjust(counts, item, delta):
    label = item["state"]
    counts[label] = counts.get(label, 0) + delta
    if not counts[label]:
        del counts[label]


def index(tx, row, kind, status, now, *, marker=None, line=None):
    """Keep one slot per source, including cancelled and outside orders."""
    site = row["facility"]
    day = row.get("ordered", row.get("performed", now.isoformat()))[:10]
    slot = (marker or {}).get("slot") or row.get("financeSlot")
    if slot:
        day = slot["day"]
    daily = report(tx, day)
    head = daily.setdefault("chargeControl", {}).setdefault(
        site,
        {
            "size": 0,
            "states": {},
            "reviewed": 0,
            "flags": 0,
            "revision": 0,
            "billed": 0,
            "pending": 0,
        },
    )
    number = slot["page"] if slot else head["size"] // PAGE
    key = pointer(site, day, number)
    page = tx.get(key, {"items": {}, "revision": 0})
    source = "source-" + kind + "-" + row["id"]
    old = page["items"].get(source)
    if slot:
        check(
            old and old["patient"] == row["patient"],
            "Charge source changed. Reconcile the original service.",
        )
    if old:
        adjust(head["states"], old, -1)
    else:
        head["size"] += 1
    slot = {"day": day, "page": number}
    if kind in DIAGNOSTIC:
        row["financeSlot"] = slot
    if marker is not None:
        marker["slot"] = slot
        tx.put(source, marker)
    item = {
        "id": row["id"],
        "category": kind,
        "patient": row["patient"],
        "state": status,
        "at": now.isoformat(),
        "line": (line or {}).get("id", ""),
        "total": (line or {}).get("total"),
        "invoice": (marker or {}).get("invoice", ""),
    }
    page["items"][source] = item
    adjust(head["states"], item, 1)
    for flag, field in (("Billed", "billed"), ("Unbilled", "pending")):
        head[field] += ((item["total"] or 0) if status == flag else 0) - (
            (old["total"] or 0) if old and old["state"] == flag else 0
        )
    if page.pop("review", None):
        head["reviewed"] -= 1
    head["flags"] -= page.pop("flags", 0)
    page["revision"] += 1
    head["revision"] += 1
    daily["chargeRevision"] = daily.get("chargeRevision", 0) + 1
    tx.put(key, page)
    tx.put("money-" + day, daily)


def order(tx, row, action, now):
    if action not in ("Ordered", "decline", "cancel", "perform"):
        return
    if action == "perform" and tx.get("source-" + row["category"] + "-" + row["id"]):
        return
    status = (
        "Missing"
        if action == "perform"
        else "Cancelled"
        if action != "Ordered"
        else "External"
        if row["destination"] == "External"
        else "Pending"
    )
    index(tx, row, row["category"], status, now)


def captured(tx, row, kind, marker, line, now):
    index(tx, row, kind, state(line), now, marker=marker, line=line)


def posted(tx, site, pid, line, document, actor, now):
    source = line["source"]
    marker = tx.get(source)
    check(
        marker
        and marker["patient"] == pid
        and marker["facility"] == site
        and marker["id"] == line["id"]
        and not marker.get("invoice"),
        "Charge is missing, mismatched or already invoiced.",
    )
    kind = line["category"]
    token = source.removeprefix("source-" + kind + "-")
    original = marker["original"]
    check(
        original["source"] == source
        and original["category"] == kind
        and line["facility"] == site,
        "Incorrect charge origin.",
    )
    if document["kind"] == "Pricing":
        check(actor["role"] == SUPERVISOR, "Finance supervisor required.", 403)
        marker.update(pricing=document["id"], approvedBy=actor["id"])
    else:
        if line["status"] in EXEMPT and not included(tx, line, marker):
            check(
                marker.get("pricing")
                and marker.get("approvedBy")
                and line.get("reason")
                and line["total"] == 0,
                "Review the waiver with a supervisor before invoicing.",
            )
        marker["invoice"] = document["id"]
    origin = {
        "id": token,
        "patient": pid,
        "facility": site,
        "performed": original["performed"],
    }
    # A price or invoice can be the first change to a pre-upgrade charge.
    legacy_order = kind in DIAGNOSTIC and not marker.get("slot")
    if legacy_order:
        origin = tx.get("order-" + token)
        check(
            origin
            and origin.get("performed")
            and origin["facility"] == site
            and origin["patient"] == pid
            and origin["category"] == kind,
            "Check the original order before posting.",
        )
    index(
        tx,
        origin,
        kind,
        state(line, bool(marker.get("invoice"))),
        now,
        marker=marker,
        line=line,
    )
    if legacy_order:
        tx.put("order-" + token, origin)


def included(tx, line, marker):
    """Free because its package was charged, not because someone changed the price."""
    from backend.billing.packages import genuine

    return line == marker["original"] and genuine(tx, line)


def matches(doc, pid, kind):
    return bool(
        doc and doc.get("kind") == kind and doc.get("subject", {}).get("id") == pid
    )


def inspect(tx, site, source, r):
    pid, kind = r["patient"], r["category"]
    marker = tx.get(source)
    if kind in DIAGNOSTIC:
        order = tx.get("order-" + r["id"])
        if (
            not order
            or order["patient"] != pid
            or order["facility"] != site
            or order["category"] != kind
        ):
            return "Order missing or mismatched"
        if not order.get("performed"):
            expected = (
                "Cancelled"
                if order["status"] in ("Declined", "Cancelled")
                else "External"
                if order["destination"] == "External"
                else "Pending"
            )
            return (
                ""
                if not marker and expected == r["state"]
                else "Unexpected charge or order state"
            )
    elif kind == "Consultation":
        visit = tx.get("encounter-" + r["id"])
        if (
            not visit
            or visit["patient"] != pid
            or visit["facility"] != site
            or visit["status"] != "Completed"
        ):
            return "Consultation not completed or mismatched"
    elif kind == "Package":
        package = tx.get("package-" + r["id"])
        if not package or package["patient"] != pid or package["facility"] != site:
            return "Package missing or mismatched"
        if not any(
            (tx.get("order-" + k) or {}).get("performed") for k in package["orders"]
        ):
            return "Package charged before any test was done"
    if not marker:
        return "Missing charge"
    if (
        marker.get("facility") != site
        or marker.get("patient") != pid
        or marker.get("id") != r["line"]
        or marker.get("original", {}).get("source") != source
    ):
        return "Charge does not match the source"
    account = tx.get("account-" + site + "-" + pid, {})
    pending = [
        x
        for x in account.get("charges", {}).values()
        if x.get("source") == source or x.get("id") == r["line"]
    ]
    invoice = marker.get("invoice", "")
    if invoice != r["invoice"]:
        return "Invoice link changed"
    if invoice:
        doc = tx.get("document-" + invoice)
        event = tx.get("posting-" + invoice)
        if (
            not matches(doc, pid, "Invoice")
            or invoice not in account.get("invoices", {})
            or not event
            or event.get("facility") != site
            or event.get("patient") != pid
        ):
            return "Invoice or posting missing"
        lines = doc["content"].get("lines", [])
        billed = [
            x for x in lines if x.get("source") == source or x.get("id") == r["line"]
        ]
        if pending or len(billed) > 1:
            return "Duplicate charge"
        if (
            sum(x["total"] for x in lines) != event.get("amount")
            or event["amount"] != account["invoices"][invoice]["total"]
        ):
            return "Invoice totals differ"
        found = billed
    else:
        found = pending
    if len(found) != 1:
        return "Duplicate charge" if found else "Missing charge line"
    line = found[0]
    if (
        line["id"] != r["line"]
        or line["source"] != source
        or line["facility"] != site
        or line["category"] != kind
        or line.get("total") != r["total"]
        or state(line, bool(invoice)) != r["state"]
    ):
        return "Charge amount or identity mismatch"
    if marker.get("pricing"):
        approval = tx.get("document-" + marker["pricing"])
        if (
            not matches(approval, pid, "Pricing")
            or not marker.get("approvedBy")
            or marker["approvedBy"] != approval.get("actor")
            or approval["content"].get("line") != line
            or not line.get("reason")
        ):
            return "Pricing authorisation missing"
    elif line != marker["original"] or (
        line["status"] in EXEMPT and not included(tx, line, marker)
    ):
        return "Unapproved price change"
    if r["state"] == "Needs pricing":
        return "Needs pricing"
    return ""


def coverage(tx, site, page, now):
    """Independent check from the existing diagnostic register to the new index."""
    result = listing(tx, "orders-" + site, page)
    register = result.pop("items")
    tx.prefetch(["order-" + x["id"] for x in register])
    pages = set()
    for item in register:
        row = tx.get("order-" + item["id"])
        if not row or row["facility"] != site:
            continue
        if slot := row.get("financeSlot"):
            pages.add(pointer(site, row["ordered"][:10], slot["page"]))
        elif row.get("performed"):
            pages.add("source-" + row["category"] + "-" + item["id"])
    tx.prefetch(list(pages))
    checks = []
    for summary_row in register:
        key = summary_row["id"]
        row = tx.get("order-" + key)
        if not row or row["facility"] != site or row["id"] != key:
            checks.append({"id": key, "issue": "Order missing or facility mismatch"})
            continue
        source = "source-" + row["category"] + "-" + key
        day = row["ordered"][:10]
        slot = row.get("financeSlot")
        item = {
            "id": key,
            "day": day,
            "category": row["category"],
            "patient": row["patient"],
        }
        if not slot:
            issue = "Outside tracking · check original account"
            if row.get("performed") and not tx.get(source):
                issue = "Performed with no charge"
            checks.append(dict(item, issue=issue))
            continue
        entry = (
            tx.get(pointer(site, day, slot["page"]), {}).get("items", {}).get(source)
        )
        if (
            slot["day"] != day
            or not entry
            or entry["patient"] != row["patient"]
            or entry["id"] != key
        ):
            checks.append(dict(item, issue="Source index mismatch"))
    return dict(result, checked=len(register), exceptions=checks, asOf=now.isoformat())


def history(tx, site, d, now):
    until = as_date(d.get("day"))
    require(until <= now.date() and until.year >= 1900, "Choose a valid business date.")
    days = [str(until - timedelta(days=n)) for n in range(14)]
    tx.prefetch(["money-" + date for date in days])
    result = []
    for day in days:
        daily = report(tx, day)
        h = summary(daily, site)
        size = h.get("size", 0)
        result.append(
            {
                "day": day,
                "size": size,
                "flags": h.get("flags", 0),
                "unreviewed": (size + PAGE - 1) // PAGE - h.get("reviewed", 0),
                "closed": bool(daily.get("close")),
            }
        )
    return {"days": result, "asOf": now.isoformat()}


def details(tx, site, d, now):
    day = str(as_date(d.get("day")))
    require(day <= str(now.date()), "Choose today or a previous date.")
    daily = report(tx, day)
    head = summary(daily, site)
    last = max(0, (head.get("size", 0) - 1) // PAGE)
    number = integer(d.get("page", 0), last, 0)
    page = tx.get(pointer(site, day, number), {})
    rows = page.get("items", {})
    expected = min(PAGE, head.get("size", 0) - number * PAGE)
    check(len(rows) == expected, "Incomplete charge index. Run the recovery check.")
    tx.prefetch(
        list(rows)
        + ["order-" + x["id"] for x in rows.values() if x["category"] in DIAGNOSTIC]
        + [
            "encounter-" + x["id"]
            for x in rows.values()
            if x["category"] == "Consultation"
        ]
        + ["package-" + x["id"] for x in rows.values() if x["category"] == "Package"]
    )
    tx.prefetch(
        list(
            {
                "account-" + site + "-" + x["patient"]
                for x in rows.values()
                if x.get("line")
            }
            | {"document-" + x["invoice"] for x in rows.values() if x["invoice"]}
            | {"posting-" + x["invoice"] for x in rows.values() if x["invoice"]}
            | {
                "document-" + tx.get(source)["pricing"]
                for source in rows
                if (tx.get(source) or {}).get("pricing")
            }
        )
    )
    items = []
    for source, r in sorted(rows.items()):
        issue = inspect(tx, site, source, r)
        items.append({**r, "issue": issue})
    revision = page.get("revision", 0)
    stamp = digest(json.dumps([site, day, number, revision, items], sort_keys=True))
    return {
        "day": day,
        "page": number,
        "last": last,
        "items": items,
        "totals": head,
        "revision": revision,
        "stamp": stamp,
        "review": page.get("review"),
        "asOf": now.isoformat(),
        "closed": bool(daily.get("close")),
    }


def review(tx, site, d, actor, now):
    check(actor["role"] == SUPERVISOR, "Finance supervisor required.", 403)
    result = details(tx, site, d, now)
    check(
        result["items"] and result["stamp"] == d.get("stamp"),
        "Charges changed. Reload the report.",
    )
    day = result["day"]
    key = pointer(site, day, result["page"])
    page = tx.get(key)
    daily = report(tx, day)
    head = summary(daily, site)
    flags = sum(bool(x["issue"]) for x in result["items"])
    note = string(
        d.get("reason", ""),
        300,
        not flags and not any(x["state"] == "Unbilled" for x in result["items"]),
    )
    if not page.get("review"):
        head["reviewed"] += 1
    head["flags"] += flags - page.get("flags", 0)
    page["flags"] = flags
    page["revision"] += 1
    event = {
        "id": uid(),
        "by": actor["name"],
        "at": now.isoformat(),
        "reason": note,
        "flags": flags,
    }
    page["review"] = event
    tx.put(
        "charge-review-" + event["id"],
        dict(
            event,
            actor=actor["id"],
            facility=site,
            day=day,
            page=result["page"],
            stamp=result["stamp"],
        ),
    )
    daily["chargeRevision"] = daily.get("chargeRevision", 0) + 1
    tx.put(key, page)
    tx.put("money-" + day, daily)
    # The page was rechecked within the transaction. Avoid another full read
    # of the same orders, invoices, price approvals and account documents.
    return {
        "id": event["id"],
        "review": event,
        "totals": head,
        "last": result["last"],
        "closed": result["closed"],
    }


def closing(daily):
    groups = list(daily.get("chargeControl", {}).values())
    return {
        "sources": sum(x["size"] for x in groups),
        "unreviewed": sum(
            (x["size"] + PAGE - 1) // PAGE - x["reviewed"] for x in groups
        ),
        "flags": sum(x["flags"] for x in groups),
        "outstanding": sum(x["states"].get("Unbilled", 0) for x in groups),
        "pricing": sum(x["states"].get("Needs pricing", 0) for x in groups),
        "revision": daily.get("chargeRevision", 0),
    }
