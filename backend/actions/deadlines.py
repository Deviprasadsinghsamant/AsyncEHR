"""Prioritise open diagnostic obligations without scanning the order collection."""

from datetime import timedelta

from backend.operations.common import PAGE


def review_due(tx, row, now):
    policy = tx.get("workflow-settings", {}).get("sites", {}).get(row["facility"], {})
    minutes = policy.get("urgent", 0) if row["urgent"] else policy.get("routine", 1440)
    return (now + timedelta(minutes=minutes)).isoformat()


def deadline(row):
    dates = []
    if row.get("partnerDue"):
        dates.append(row["partnerDue"] + "T23:59:59+05:30")
    if row.get("uploadDue"):
        dates.append(row["uploadDue"])
    if row["review"] in ("Pending", "Acknowledged", "Awaiting verification"):
        dates.append(row.get("reviewDue") or row.get("updated") or "0001-01-01")
    if row.get("chase"):
        dates.append(row["chase"] + "T23:59:59+05:30")
    if row.get("handover"):
        dates.append(row["handover"]["at"])
    if row.get("urgent") and not row.get("contact"):
        dates.append(row.get("updated") or "0001-01-01")
    return min(dates, default="")


def mark(tx, key, page):
    head = tx.get(key, {})
    # Absent means the old index hasn't been reconciled. Empty means no open deadlines.
    dates = head.setdefault("deadlines", {})
    rows = tx.get(key + "-" + str(page), {})
    first = min((d for r in rows.values() if (d := deadline(r))), default="")
    if dates.get(str(page)) != first:
        dates[str(page)] = first
        tx.put(key, head)


def priority(tx, key, now):
    head = tx.get(key, {})
    count = (head.get("size", 0) + PAGE - 1) // PAGE
    dates = head.get("deadlines", {})
    missing = [
        n
        for n in range(count)
        if str(n) not in dates and str(n) not in head.get("settled", {})
    ]
    # Reconcile two old pages on demand. New writes maintain the index atomically.
    for n in missing[:2]:
        mark(tx, key, n)
    cutoff = now.replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()
    pages = sorted(
        (d, n) for n, d in head.get("deadlines", {}).items() if d and d <= cutoff
    )
    selected = [key + "-" + n for _, n in pages[:4]]
    tx.prefetch(selected)
    rows = [
        r for address in selected for r in tx.get(address, {}).values() if deadline(r)
    ]
    return rows, max(0, len(missing) - 2), len(pages) > 4
