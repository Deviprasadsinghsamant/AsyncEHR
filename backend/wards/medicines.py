"""One-site simulated dispensary. Quantities are whole base units, prices in paise."""

from datetime import datetime, timedelta

from backend.clinical.records import as_date, check, integer, ref, string, uid
from backend.operations.common import publish

PHARMACY = ("verify-rx", "reject-rx", "dispense", "return-stock", "waste-dose")
STOCK = ("receive-stock", "waste-stock")
CLINICAL = ("prescribe", "replace-rx", "stop-rx", "dose")
ACTIVE = ("Ordered", "Verified", "Dispensed")


def point(value, now):
    try:
        t = datetime.fromisoformat(string(value, 40))
    except ValueError:
        check(False, "Enter a date and time.", 422)
    check(t.tzinfo, "Include the time zone.", 422)
    return t.astimezone(now.tzinfo)


def log(tx, b, action, actor, now, units, **extra):
    b["version"] += 1
    check(0 <= b["reserved"] <= b["onHand"], "Insufficient unreserved stock.")
    entry = dict(
        id=uid(),
        batch=b["id"],
        lot=b["lot"],
        medicine=b["medicine"],
        action=action,
        units=units,
        unit=b["unit"],
        by=actor["name"],
        actor=actor["id"],
        at=now.isoformat(),
        balance=b["onHand"],
        reserved=b["reserved"],
        **extra,
    )
    publish(tx, "stock-history", entry, dict(entry))
    tx.put("stock-event-" + entry["id"], entry)
    return entry["id"]


def stock(tx, actor, action, d, now):
    batches = tx.get("stock-batches", {})
    if action == "receive-stock":
        lot = string(d.get("lot"), 60)
        name = string(d.get("medicine"), 120)
        expiry = as_date(d.get("expiry"))
        check(expiry >= now.date(), "Cannot receive expired stock.")
        check(
            len(batches) < 300
            and all(
                (name.casefold(), lot.casefold())
                != (b["medicine"].casefold(), b["lot"].casefold())
                for b in batches.values()
            ),
            "Duplicate medicine lot or pilot batch limit reached.",
        )
        packs = integer(d.get("packs"), 10000)
        size = integer(d.get("size"), 1000)
        b = dict(
            id=uid(),
            medicine=name,
            lot=lot,
            unit=string(d.get("unit"), 24),
            packs=packs,
            size=size,
            expiry=str(expiry),
            price=integer(d.get("price"), minimum=0),
            onHand=packs * size,
            reserved=0,
            version=0,
        )
        batches[b["id"]] = b
        log(tx, b, action, actor, now, b["onHand"])
    else:
        b = batches.get(ref(d.get("batch")))
        check(
            b and b["version"] == d.get("batchVersion"), "Stock changed. Refresh first."
        )
        units = integer(d.get("units"))
        b["onHand"] -= units
        log(tx, b, action, actor, now, units, reason=string(d.get("reason"), 300))
    tx.put("stock-batches", batches)
    return {"id": b["id"]}


def pending(m):
    return m["state"] in ACTIVE or m.get("remaining", 0) > 0


def sync(tx, r, p):
    queue = tx.get("pharmacy-queue", {})
    for key, m in r.get("meds", {}).items():
        if pending(m):
            queue[key] = dict(
                id=r["id"],
                rx=key,
                version=r["revision"],
                ward=r["ward"],
                name=p["name"],
                suffix=p["id"][-6:].upper(),
                **{k: v for k, v in m.items() if k not in ("id", "doses", "version")},
                orderVersion=m["version"],
            )
        else:
            queue.pop(key, None)
    check(len(queue) <= 300, "Pharmacy worklist full.")
    tx.put("pharmacy-queue", queue)


def movement(tx, r, m, b, actor, action, now, units, **extra):
    key = log(
        tx,
        b,
        action,
        actor,
        now,
        units,
        stay=r["stay"],
        order=m["id"],
        ward=r["ward"],
        **extra,
    )
    tx.put("stock-batches", tx.get("stock-batches"))
    return key


def transfer(tx, r, target, actor, now):
    for m in r.get("meds", {}).values():
        if m.get("remaining"):
            b = tx.get("stock-batches")[m["batch"]]
            movement(
                tx, r, m, b, actor, "ward-transfer", now, m["remaining"], target=target
            )


def apply(tx, r, p, actor, action, d, now):
    from backend.wards.admissions import allowed, match

    meds = r.setdefault("meds", {})
    if action in PHARMACY:
        allowed(actor["role"] == "Pharmacist")
    elif action == "dose":
        allowed(actor["id"] == r["nurse"])
    else:
        allowed(actor["id"] == r["doctor"])
    m = None
    if action != "prescribe":
        m = meds.get(ref(d.get("rx")))
        check(
            m and m["version"] == d.get("orderVersion"),
            "Choose the current order version.",
        )
    if action in ("replace-rx", "stop-rx", "reject-rx"):
        check(m["state"] in ACTIVE, "This order is no longer active.")
        if action == "reject-rx":
            check(m["state"] == "Ordered", "Order already processed.")
        if m["state"] == "Verified":
            b = tx.get("stock-batches")[m["batch"]]
            b["reserved"] -= m["total"]
            movement(tx, r, m, b, actor, "unreserve", now, m["total"])
        m.update(
            state={
                "replace-rx": "Superseded",
                "stop-rx": "Stopped",
                "reject-rx": "Rejected",
            }[action],
            reason=string(d.get("reason"), 300),
        )
        for slot in m["doses"]:
            if slot["status"] == "Scheduled":
                slot["status"] = "Cancelled"
        if action != "replace-rx":
            return dict(rx=m["id"], reason=m["reason"])
    if action in ("prescribe", "replace-rx"):
        check(len(meds) < 60, "Simulation order limit reached.")
        start = point(d.get("start"), now)
        count = integer(d.get("count"), 60)
        check(
            sum(len(x["doses"]) for x in meds.values()) + count <= 600,
            "Simulation dose limit reached.",
        )
        interval = integer(d.get("interval"), 168)
        units = integer(d.get("units"), 100)
        check(
            start >= now.replace(second=0, microsecond=0),
            "Schedule from this minute onwards.",
        )
        item = dict(
            id=uid(),
            version=m["version"] + 1 if m else 1,
            previous=m["id"] if m else "",
            state="Ordered",
            prescriber=actor["name"],
            ordered=now.isoformat(),
            medicine=string(d.get("medicine"), 120),
            dose=string(d.get("dose"), 60),
            route=string(d.get("route"), 60),
            directions=string(d.get("directions"), 300),
            unit=string(d.get("unit"), 24),
            units=units,
            interval=interval,
            total=units * count,
            start=start.isoformat(),
            doses=[
                dict(
                    id=uid(),
                    due=(start + timedelta(hours=i * interval)).isoformat(),
                    status="Scheduled",
                )
                for i in range(count)
            ],
        )
        meds[item["id"]] = item
        return {k: v for k, v in item.items() if k != "doses"}
    if action == "verify-rx":
        check(m["state"] == "Ordered", "Review the current order.")
        b = tx.get("stock-batches", {}).get(ref(d.get("batch")))
        check(
            b
            and b["version"] == d.get("batchVersion")
            and b["medicine"].casefold() == m["medicine"].casefold()
            and b["unit"].casefold() == m["unit"].casefold(),
            "Choose the matching batch and unit.",
        )
        check(
            b["expiry"] >= max(str(now.date()), m["doses"][-1]["due"][:10]),
            "Batch expires before the last dose.",
        )
        b["reserved"] += m["total"]
        m.update(
            batch=b["id"],
            lot=b["lot"],
            expiry=b["expiry"],
            price=b["price"],
            state="Verified",
            verifiedBy=actor["name"],
        )
        movement(tx, r, m, b, actor, "reserve", now, m["total"])
    else:
        check(m.get("batch"), "Order has not been verified.")
        b = tx.get("stock-batches")[m["batch"]]
        if action == "dispense":
            check(
                m["state"] == "Verified" and b["expiry"] >= str(now.date()),
                "Check verification and expiry.",
            )
            b["reserved"] -= m["total"]
            b["onHand"] -= m["total"]
            event = movement(tx, r, m, b, actor, "dispense", now, m["total"])
            m.update(state="Dispensed", remaining=m["total"], issued=event, returned=0)
        elif action == "dose":
            match(d, p)
            check(m["state"] == "Dispensed", "Check the current dispensed order.")
            slot = next((x for x in m["doses"] if x["status"] == "Scheduled"), None)
            check(
                slot and slot["id"] == d.get("slot") and slot["due"] <= now.isoformat(),
                "Only the next due dose can be recorded.",
            )
            outcome = d.get("outcome")
            check(
                outcome in ("Given", "Held", "Omitted", "Refused"),
                "Select an outcome.",
                422,
            )
            if outcome == "Given":
                check(
                    m["remaining"] >= m["units"] and b["expiry"] >= str(now.date()),
                    "Check remaining stock and expiry.",
                )
                m["remaining"] -= m["units"]
                movement(
                    tx,
                    r,
                    m,
                    b,
                    actor,
                    "administer",
                    now,
                    m["units"],
                    dispense=m["issued"],
                )
            slot.update(
                status=outcome,
                at=now.isoformat(),
                author=actor["name"],
                actor=actor["id"],
                reason=string(d.get("reason", ""), 300, outcome == "Given"),
            )
            if not any(x["status"] == "Scheduled" for x in m["doses"]):
                m["state"] = "Completed"
            event = dict(
                slot,
                patient=p["id"],
                stay=r["stay"],
                order=m["id"],
                version=m["version"],
                medicine=m["medicine"],
                dose=m["dose"],
                route=m["route"],
                lot=b["lot"],
            )
            tx.put("administration-" + slot["id"], event)
            return event
        else:
            check(
                action in ("return-stock", "waste-dose") and m["state"] not in ACTIVE,
                "Stop or complete the order before reconciliation.",
            )
            amount = integer(d.get("units"), m.get("remaining", 0))
            m["remaining"] -= amount
            if action == "return-stock":
                b["onHand"] += amount
                m["returned"] += amount
            movement(
                tx,
                r,
                m,
                b,
                actor,
                action,
                now,
                amount,
                dispense=m["issued"],
                reason=string(d.get("reason"), 300),
                credit=amount * b["price"] if action == "return-stock" else 0,
            )
    return dict(
        rx=m["id"],
        state=m["state"],
        batch=b["lot"],
        units=d.get("units", m["total"]),
        reason=d.get("reason", ""),
    )
