"""On-demand B2B operations. No chart reads, external charges or entitlement changes."""

import re
from copy import deepcopy
from uuid import uuid4

from backend.admin import invoices
from backend.auth.staff import digest
from backend.clinical.records import as_date, integer, ref, require, string
from backend.facilities.directory import fingerprint
from backend.infrastructure.tenants import DIRECTORY, OWNERS, default_id, key
from backend.scheduling.queue import check

STEPS = (
    "Clinic contacts and escalation owner",
    "Roles, MFA and access review",
    "Directory, tariffs and devices",
    "Migration and duplicate review",
    "Clinical templates and prescribing",
    "Privacy, consent and retention",
    "Reminder delivery and fallback",
    "Backup verification and recovery drill",
    "Staff training and pilot acceptance",
    "Offboarding and export handover",
)
CATEGORIES = (
    "Access",
    "Availability",
    "Billing",
    "Migration",
    "Training",
    "Privacy incident",
    "Clinical incident",
    "Other",
)
SEVERITIES = ("Routine", "High", "Critical")
DOCUMENT = "business-operations-v1"


def reference(value):
    require(
        isinstance(value, str)
        and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{2,47}", value),
        "Use a non-clinical reference of 3–48 characters.",
    )
    return value


def control(tx, actor, payload, now):
    code = payload.get("clinic")
    check(
        code in [default_id(), *tx.get(DIRECTORY, {}).get("codes", [])],
        "Clinic unavailable.",
        404,
    )
    action = payload["action"]
    doc = key(OWNERS, DOCUMENT + "-" + code)
    state = tx.get(doc, {"revision": 0, "checks": {}, "open": {}, "closed": []})
    period = string(payload.get("month"), 7)
    require(
        bool(re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", period))
        and period[:4] != "0000",
        "Choose a month.",
    )
    ledger = key(OWNERS, "subscription-period-" + code + "-" + period)
    bill = tx.get(ledger)
    profile = tx.get(invoices.PROFILE)
    if action == "ops-read":
        return {
            **state,
            "invoice": bill,
            "asOf": now.isoformat(),
            "steps": STEPS,
            "categories": CATEGORIES,
            "severities": SEVERITIES,
            "profile": profile,
            "states": invoices.STATES,
        }
    token = ref(payload.get("request_id"))
    receipt = key(OWNERS, "business-event-" + token)
    previous = tx.get(receipt)
    signature = fingerprint([actor["id"], payload])
    if previous:
        check(previous["signature"] == signature, "Request already used.")
        return {"saved": True}
    check(
        state["revision"] == payload.get("revision"),
        "Operations changed. Refresh before saving.",
    )
    data = payload.get("data")
    require(isinstance(data, dict), "Select an operation.")
    details = action in ("ops-profile", "ops-customer")
    evidence = action if details else reference(data.get("reference"))
    event = {
        "by": actor["id"],
        "at": now.isoformat(),
        "action": action,
        "clinic": code,
        "reference": evidence,
        "month": period,
        "signature": signature,
    }
    target = ""
    if action == "ops-check":
        step = data.get("step")
        require(
            step in STEPS and type(data.get("complete")) is bool,
            "Choose a checklist item.",
        )
        state["checks"][step] = {**event, "complete": data["complete"]}
        target = step
    elif action == "ops-open":
        category, severity = data.get("category"), data.get("severity")
        require(
            category in CATEGORIES and severity in SEVERITIES,
            "Choose the issue and priority.",
        )
        check(len(state["open"]) < 100, "Resolve older tickets before opening more.")
        check(
            not any(i["reference"] == evidence for i in state["open"].values()),
            "Reference already open.",
        )
        target = uuid4().hex
        state["open"][target] = {
            **event,
            "category": category,
            "severity": severity,
            "owner": actor["name"],
            "id": target,
        }
    elif action in ("ops-take", "ops-resolve"):
        target = ref(data.get("id"))
        item = state["open"].get(target)
        check(item, "Ticket no longer open.")
        if action == "ops-take":
            item.update(by=actor["id"], owner=actor["name"], handover=evidence)
        else:
            check(item["by"] == actor["id"], "Take ownership before resolving.", 403)
            item = state["open"].pop(target)
            state["closed"] = [
                {**item, "resolution": evidence, "closedAt": now.isoformat()},
                *state["closed"][:19],
            ]
    elif action == "ops-customer":
        state["customer"] = invoices.party(data)
    elif action == "ops-profile":
        check(
            (profile or {}).get("revision", 0) == data.get("profileRevision"),
            "Business details changed. Refresh before saving.",
        )
        tx.put(
            invoices.PROFILE,
            dict(invoices.seller(data), revision=data["profileRevision"] + 1),
        )
    elif action == "ops-issue":
        check(
            not bill or bill["status"] == "Void", "This month already has an invoice."
        )
        due = as_date(data.get("due"))
        require(str(due) >= str(now.date()), "Choose a current or future due date.")
        price = integer(data.get("amount"), 100000000)
        customer = state.get("customer")
        total, tax = invoices.charges(price, profile, customer)
        # The payment form has the same limit, so a larger total could never be paid.
        integer(total, 100000000)
        target = uuid4().hex
        bill = {
            **event,
            "id": target,
            "status": "Outstanding",
            "amount": total,
            "tax": tax,
            "date": str(now.date()),
            "due": str(due),
            "number": invoices.serial(tx, now.date()),
            # A copy, so later changes never alter an invoice already sent.
            "seller": profile,
            "buyer": customer,
        }
        tx.put(ledger, bill)
    elif action in ("ops-payment", "ops-void", "ops-reverse"):
        target = ref(data.get("id"))
        expected = "Paid" if action == "ops-reverse" else "Outstanding"
        check(
            bill and bill["id"] == target and bill["status"] == expected,
            "Review the current invoice first.",
        )
        if action == "ops-payment":
            paid = integer(data.get("amount"), 100000000)
            require(paid == bill["amount"], "Confirm the exact amount received.")
            unique = key(OWNERS, "business-payment-" + digest(evidence.upper()))
            check(not tx.get(unique), "Payment reference already recorded.")
            tx.put(unique, {"invoice": target, "clinic": code})
            bill.update(status="Paid", payment=evidence, paidAt=now.isoformat())
        elif action == "ops-reverse":
            bill.pop("payment")
            bill.pop("paidAt")
            bill.update(status="Outstanding", reversed=evidence)
        else:
            bill.update(status="Void", void=evidence)
        tx.put(ledger, bill)
    else:
        require(False, "Unknown operation.")
    state["revision"] += 1
    tx.put(doc, state)
    tx.put(
        receipt,
        {
            **event,
            "target": target,
            "revision": state["revision"],
            "invoice": deepcopy(bill) if bill and target == bill["id"] else None,
            "ticket": state["open"].get(target),
            "check": state["checks"].get(target),
        },
    )
    return {"saved": True}
