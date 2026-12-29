"""Reserve an invoice share. Only reconciled receipts reduce its balance."""

from backend.billing import accounts
from backend.clinical.records import check, integer, record_key, ref
from backend.expansion.common import field, unique


def apply(tx, c, a, d, u, now, site):
    p = tx.get(record_key(c["patient"]))
    acc = accounts.account(tx, site, p["id"])
    key = c.get("invoice") or ref(d.get("invoice"))
    inv = acc["invoices"].get(key)
    check(inv and inv["balance"] > 0, "Choose an outstanding facility invoice.")
    if a == "create":
        check(not inv.get("claim"), "An active claim already covers this invoice.")
        amount = integer(d.get("amount"), inv["balance"])
        inv.update(claim=c["id"], reserved=amount)
        c.update(
            invoice=key,
            title=field(d, "payer", 80),
            coverage=field(d, "coverage"),
            amount=amount,
            paid=0,
            status="Coverage checked",
        )
    else:
        check(inv.get("claim") == c["id"], "Invoice claim changed.")
        if a == "authorise":
            c.update(status="Authorised", authorisation=field(d, "authorisation", 100))
        elif a == "submit":
            reference = field(d, "reference", 100)
            unique(tx, "claim", reference, c["id"])
            c.update(status="Submitted", submission=reference)
        elif a == "deny":
            c.update(status="Denied", denial=field(d, "reason"))
        elif a == "appeal":
            c.update(status="Authorised", appeal=field(d, "appeal"))
        elif a == "approve":
            amount = integer(d.get("amount"), inv["reserved"])
            c.update(status="Approved", approved=amount, decision=field(d, "decision"))
            inv["reserved"] = amount
        elif a == "release":
            c.update(status="Closed", release=field(d, "reason"))
            inv.pop("claim")
            inv.pop("reserved")
        elif a == "remit":
            amount = integer(d.get("amount"), inv["reserved"])
            reference = field(d, "reference", 100)
            unique(tx, "remittance", reference, c["id"])
            c.update(status="Remitted", remittance=reference, incoming=amount)
        elif a == "dispute":
            c.update(status="Approved", discrepancy=field(d, "reason"))
        else:
            check(
                field(d, "reference", 100) == c["remittance"]
                and d.get("amount") == c["incoming"],
                "Match the reported remittance and transfer.",
            )
            inv["reserved"] -= c["incoming"]
            c["paid"] += c["incoming"]
            c["status"] = "Approved" if inv["reserved"] else "Reconciled"
            if not inv["reserved"]:
                inv.pop("claim")
                inv.pop("reserved")
            receipt = accounts.posting(
                tx,
                site,
                u,
                "receive",
                dict(
                    shift=d.get("shift"),
                    patient=p["id"],
                    version=acc["version"],
                    amount=c["incoming"],
                    method="Transfer",
                    confirmed=True,
                    reference=c["remittance"],
                    invoice=key,
                ),
                now,
                payer=c["title"],
            )
            c["receipt"] = receipt["id"]
    c.update(
        payerRemaining=inv.get("reserved", 0),
        patientRemaining=inv["balance"] - inv.get("reserved", 0),
    )
    if a != "reconcile":
        accounts.save(tx, acc, p, now)
