"""One page per source. Never copy report text, phone numbers or clinical notes."""

from backend.features import policy as features
from backend.operations import diagnostics as dx
from backend.operations.common import CLINICIANS, OPERATOR, PAGE, VERIFY, listing


def finished(key, row):
    if key.startswith("accounts-"):
        return not any(
            row.get(k) for k in ("unbilled", "due", "needsPricing", "charges")
        )
    if key.startswith("shifts-"):
        return row["state"] == "Closed"
    return (
        row["review"] == "Action recorded"
        and not row.get("chase")
        and (row["status"] != "Final" or row.get("released") is True)
    )


def page(tx, key, before):
    head = tx.get(key, {})
    last = (head.get("size", 0) - 1) // PAGE
    closed = head.get("settled", {})

    def previous(n):
        while n >= 0 and str(n) in closed:
            n -= 1
        return n

    current = previous(min(last, before))
    if current < 0:
        return [], -1
    return listing(tx, key, current)["items"], previous(current - 1)


def orders(tx, actor, site, now, rows, add, first):
    # Critical work is pinned irrespective of the active history page.
    records = {r["id"]: r for r in rows}
    if first:
        records.update(tx.get("critical-" + site, {}))
    role = actor["role"]
    staff = actor["id"]
    team = (
        dx.clinicians(tx, site, now)
        if role == VERIFY
        or (role in CLINICIANS and any(r.get("cover") for r in records.values()))
        else {}
    )
    # Only older page rows lack the release flag. Reconcile the current page only.
    if role in CLINICIANS:
        legacy = [
            r
            for r in records.values()
            if r["status"] == "Final"
            and r["review"] == "Action recorded"
            and "released" not in r
            and dx.assigned(r, actor, now, tx)
        ]
        if legacy:
            tx.prefetch(["order-" + r["id"] for r in legacy])
            for r in legacy:
                records[r["id"]] = dict(
                    r, released=tx.get("order-" + r["id"], {}).get("released", False)
                )
    for r in records.values():
        contact = role == VERIFY and r["urgent"] and not r.get("contact")
        if not dx.assigned(r, actor, now, tx) or (
            finished("orders-", r) and not contact
        ):
            continue
        status, review = r["status"], r["review"]
        owner = r["requestedBy"]
        due = (
            (r.get("reviewDue") or r.get("updated"))
            if review in ("Pending", "Acknowledged", "Awaiting verification")
            else r.get("scheduled")
        )
        if review == "Action recorded":
            due = r.get("chase")
        priority = r["urgent"] or r["priority"] == "Urgent"
        title = ""
        if role in CLINICIANS:
            offer = r.get("handover") if dx.offer_active(r, now) else None
            if dx.handed_over(r, actor, now, team) and not (
                offer and staff == offer["to"]
            ):
                continue
            if r["cover"] in team and r["through"] >= str(now.date()):
                owner = r.get("coverName", "Covering clinician")
            if offer and staff == offer["to"]:
                title = "Accept or decline handover"
                owner = offer["by"]
                due = due or offer["through"]
            elif r.get("refused") and status in dx.PRE:
                title = "Patient refused the test · decide"
            elif r.get("safetyHold") and status in dx.PRE:
                title = "Clear safety answers before the test"
            elif review in ("Pending", "Acknowledged"):
                title = (
                    "Review result" if review == "Pending" else "Record review outcome"
                )
                if status == "Declined":
                    title = "Review declined request"
                if offer:
                    title += " · awaiting " + offer["name"]
            elif status == "External":
                title = (
                    "Review uploaded report"
                    if r.get("uploadDue")
                    else "Check external report"
                )
                if (
                    r.get("partnerState")
                    and r["partnerState"] != "Permission withdrawn"
                ):
                    title = "Partner lab · " + r["partnerState"]
                due = r.get("uploadDue") or r.get("partnerDue")
            elif (
                status == "Final"
                and review == "Action recorded"
                and r.get("released") is not True
                and (
                    r.get("allowRelease", True)
                    or features.enabled(
                        tx.get("live", {}), "diagnostics.release", now, site
                    )
                )
            ):
                title = "Review patient release"
            if r.get("chase") and not (offer and staff == offer["to"]):
                add(
                    "order",
                    r["id"],
                    "Complete follow-up"
                    + (" · awaiting " + offer["name"] if offer else ""),
                    r["label"],
                    owner,
                    r["chase"],
                    priority,
                    r["name"],
                    suffix="follow",
                    handover=bool(offer),
                    escalated=r["chase"] < str(now.date()),
                )
        elif role == VERIFY:
            owner = "Result verifier"
            if status == "Preliminary":
                title = "Verify report"
            elif contact:
                title = "Record direct contact"
                due = r.get("reviewDue") or r.get("updated")
            elif (
                review in ("Pending", "Acknowledged")
                or r.get("chase")
                or r.get("uploadDue")
            ) and dx.needs_cover(r, team, now):
                title = "Arrange clinical cover"
            elif r.get("partnerDue") and r["partnerDue"] < str(now.date()):
                title = "Escalate overdue partner result"
                due = r["partnerDue"]
            elif r.get("uploadDue") and r["uploadDue"] < now.isoformat():
                title = "Escalate overdue report · arrange cover"
                due = r["uploadDue"]
            elif (
                (review in ("Pending", "Acknowledged") or r.get("chase"))
                and due
                and (due < (str(now.date()) if len(due) == 10 else now.isoformat()))
            ):
                title = "Escalate overdue review · arrange cover"
        elif role in OPERATOR:
            owner = r.get("operatorName") or role
            title = {
                "Ordered": "Accept request",
                "Accepted": "Book scan"
                if r["category"] == "Imaging"
                else "Collect specimen",
                "Collected": "Receive specimen",
                "Received": "Perform test",
                "Scheduled": "Perform scan",
                "Performed": "Draft report",
            }.get(status)
            if title and r.get("operator") and r["operator"] != staff:
                title = "Review takeover · " + title
        if title:
            add(
                "order",
                r["id"],
                title,
                r["label"],
                owner,
                due,
                priority,
                r["name"] + " · " + status,
                handover=dx.offer_active(r, now),
                unassigned=title == "Arrange clinical cover",
                escalated=title.startswith("Escalate")
                or bool(r.get("partnerDue") and r["partnerDue"] < str(now.date()))
                or bool(
                    due
                    and role in CLINICIANS
                    and review in ("Pending", "Acknowledged")
                    and due < now.isoformat()
                ),
            )


def finance(actor, kind, rows, add, alone=False):
    supervisor = actor["role"] == "Finance supervisor"
    for r in rows:
        if finished(kind + "-", r):
            continue
        if kind == "shifts":
            if actor.get("directoryScope") and r.get("desk") == "Pharmacy":
                # Managers find these in their pharmacy list.
                continue
            if not supervisor and r["operator"] != actor["id"]:
                continue
            if r["state"] == "Variance" and (
                not supervisor
                or (actor["id"] in (r["operator"], r.get("countedBy")) and not alone)
            ):
                continue
            title = (
                "Review till variance" if r["state"] == "Variance" else "Close shift"
            )
            add(
                "shift",
                r["id"],
                title,
                r["till"],
                r["name"],
                r["day"],
                r["state"] == "Variance",
            )
        else:
            if supervisor and r["needsPricing"]:
                add(
                    "account",
                    r["id"],
                    "Review pricing",
                    r["name"],
                    "Finance supervisor",
                    detail=f"{r['needsPricing']} pending",
                    suffix="pricing",
                )
            if r["unbilled"] or (r.get("charges") and not r["needsPricing"]):
                add(
                    "account",
                    r["id"],
                    "Prepare invoice",
                    r["name"],
                    "Billing team",
                    detail=f"₹{r['unbilled'] / 100:,.2f} unbilled",
                    suffix="invoice",
                )
            if r["due"]:
                add(
                    "account",
                    r["id"],
                    "Review balance",
                    r["name"],
                    "Billing team",
                    detail=f"₹{r['due'] / 100:,.2f} due",
                    suffix="balance",
                )
