"""Offline control totals for a single tenant. Never return record identifiers."""

import re
from collections import Counter

from backend.billing.reconciliation import PAGE, inspect, pointer


def check_group(rows, site, day, h, indexed):
    pages = [rows[pointer(site, day, n)] for n in range((h["size"] + PAGE - 1) // PAGE)]
    items = [item for page in pages for item in page["items"].values()]
    if (
        len(items) != h["size"]
        or sum("review" in page for page in pages) != h["reviewed"]
        or sum(page.get("flags", 0) for page in pages) != h["flags"]
        or Counter(x["state"] for x in items) != h["states"]
    ):
        raise ValueError("Incomplete service control")
    for status, field in (("Billed", "billed"), ("Unbilled", "pending")):
        if sum(x["total"] for x in items if x["state"] == status) != h[field]:
            raise ValueError("Incorrect source total")
    for n, page in enumerate(pages):
        for source, item in page["items"].items():
            if (
                source in indexed
                or source != "source-" + item["category"] + "-" + item["id"]
            ):
                raise ValueError("Duplicate or incorrect index key")
            indexed[source] = {"day": day, "page": n}
            if inspect(rows, site, source, item) not in ("", "Needs pricing"):
                raise ValueError("Service does not reconcile")
        review = page.get("review")
        if review:
            evidence = rows["charge-review-" + review["id"]]
            if (
                evidence["day"] != day
                or evidence["page"] != n
                or evidence["facility"] != site
                or any(evidence.get(k) != v for k, v in review.items())
            ):
                raise ValueError("Review evidence mismatch")


def totals(rows):
    out = {
        "charts": 0,
        "documents": 0,
        "orders": 0,
        "charges": 0,
        "pending_paise": 0,
        "invoice_paise": 0,
        "deposit_paise": 0,
        "paid_paise": 0,
        "due_paise": 0,
        "staged_batches": 0,
        "migrated_ids": 0,
        "billed_paise": 0,
        "receipts_paise": 0,
        "credits_paise": 0,
        "refunds_paise": 0,
        "reviewed_pages": 0,
        "legacy_sources": 0,
    }
    claimed = {}
    expected = set()
    indexed = {}
    orders = {}
    for key, v in rows.items():
        if re.fullmatch("patient-[0-9a-f]{32}", key):
            out["charts"] += 1
        elif key.startswith("document-"):
            out["documents"] += 1
        elif key == "registration-staged":
            out["staged_batches"] = len(v)
            for bid, job in v.items():
                batch = rows.get("registration-stage-" + bid, {})
                if job["count"] != len(batch.get("rows", [])) or job["by"] != batch.get(
                    "by"
                ):
                    raise ValueError("Broken staging batch")
        elif key.startswith("registration-source-"):
            if "patient-" + v["patient"] not in rows:
                raise ValueError("Broken migration link")
            out["migrated_ids"] += 1
        elif re.fullmatch("order-[0-9a-f]{32}", key):
            out["orders"] += 1
            orders["source-" + v["category"] + "-" + v["id"]] = v.get("financeSlot")
            if v.get("performed"):
                expected.add("source-" + v["category"] + "-" + v["id"])
        elif (
            re.fullmatch("admission-[0-9a-f]{32}", key)
            and v.get("status") == "Departed"
        ):
            # Inpatient charges are captured at physical departure, net of returns.
            for movement in v.get("movements", []):
                if movement.get("amount"):
                    expected.add("source-Occupancy-" + movement["id"])
            for med in v.get("meds", {}).values():
                if med.get("issued") and med["price"] * (
                    med["total"] - med["returned"]
                ):
                    expected.add("source-Pharmacy-" + med["issued"])
        elif (
            re.fullmatch("encounter-[0-9a-f]{32}", key)
            and v.get("operations")
            and v.get("status") == "Completed"
        ):
            expected.add("source-Consultation-" + v["id"])
        elif key.startswith("money-"):
            for field, origin in (
                ("billed_paise", "billed"),
                ("receipts_paise", "captured"),
                ("credits_paise", "credits"),
                ("refunds_paise", "refunded"),
            ):
                out[field] += v.get(origin, 0)
            for site, h in v.get("chargeControl", {}).items():
                check_group(rows, site, key[6:], h, indexed)
                out["reviewed_pages"] += h["reviewed"]
        elif re.fullmatch("account-[0-9a-f]{32}-[0-9a-f]{32}", key):
            out["deposit_paise"] += v["deposits"]

            def claim(line, invoice, account=v):
                source = line["source"]
                marker = rows.get(source, {})
                if (
                    source in claimed
                    or marker.get("id") != line["id"]
                    or marker.get("patient") != account["id"]
                    or marker.get("facility") != account["facility"]
                    or marker.get("invoice", invoice) != invoice
                ):
                    raise ValueError("Missing, duplicate or mismatched charge")
                claimed[source] = True

            for item in v["charges"].values():
                claim(item, "")
                out["pending_paise"] += item["total"] or 0
            for invoice, bill in v["invoices"].items():
                doc = rows["document-" + invoice]
                lines = doc["content"]["lines"]
                if (
                    doc["subject"]["id"] != v["id"]
                    or sum(x["total"] for x in lines) != bill["total"]
                    or bill["total"] != bill["paid"] + bill["credits"] + bill["balance"]
                ):
                    raise ValueError("Invoice control mismatch")
                for line in lines:
                    claim(line, invoice)
                out["invoice_paise"] += bill["total"]
                out["paid_paise"] += bill["paid"]
                out["due_paise"] += bill["balance"]
    sources = {key for key in rows if key.startswith("source-")}
    if not expected <= sources or sources != set(claimed):
        raise ValueError("Service or charge missing from account")
    out["charges"] = len(sources)
    if any(indexed.get(k) != rows[k].get("slot") for k in sources) or any(
        slot and slot != indexed.get(k) for k, slot in orders.items()
    ):
        raise ValueError("Incorrect service pointer")
    out["unindexed_orders"] = sum(k not in indexed for k in orders)
    out["legacy_sources"] = sum("slot" not in rows[key] for key in sources)
    return out
