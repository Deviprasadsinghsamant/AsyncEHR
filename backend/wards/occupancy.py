"""Half-open bed intervals in facility local time. Monetary values are preview paise."""

import re
from datetime import datetime, timedelta

from backend.clinical.records import check, uid

HOUR = 3600000000


def label(name):
    """Sort key for bed names, so that Bed 2 comes before Bed 10."""
    parts = re.split(r"(\d+)", name.casefold())
    return [int(x) if n % 2 else x for n, x in enumerate(parts)]


def micros(delta):
    return (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds


def bed(name, kind, now):
    return dict(
        id=uid(),
        name=name,
        kind=kind,
        state="Available",
        version=1,
        since=now.isoformat(),
        occupied=0,
        capacity=0,
    )


def state(b, now):
    if b["state"] == "Held" and b["expires"] <= now.isoformat():
        return "Available"
    return b["state"]


def counters(b, now):
    elapsed = micros(now - datetime.fromisoformat(b["since"]))
    check(elapsed >= 0, "Check the facility clock before changing this bed.")
    return (
        b["occupied"] + (elapsed if b["state"] == "Occupied" else 0),
        b["capacity"] + (elapsed if b["state"] != "Blocked" else 0),
    )


def change(tx, w, b, now, actor, to, reason="", **extra):
    before = b["state"]
    occupied, capacity = counters(b, now)
    version = b["version"] + 1
    tx.put(
        f"bed-event-{b['id']}-{version}",
        dict(
            ward=w["id"],
            bed=b["id"],
            previous=before,
            state=to,
            fromTime=b["since"],
            at=now.isoformat(),
            actor=actor["id"],
            reason=reason,
            priorAdmission=b.get("admission"),
            admission=extra.get("admission"),
            expires=b.get("expires"),
        ),
    )
    for key in ("admission", "expires", "owner", "reason", "cleaned", "again"):
        b.pop(key, None)
    b.update(
        occupied=occupied,
        capacity=capacity,
        state=to,
        since=now.isoformat(),
        version=version,
        reason=reason,
        **extra,
    )


def split(start, end, rates):
    """Split once at each rate change or midnight. Round the running amount half up."""
    t = datetime.fromisoformat(start)
    stop = datetime.fromisoformat(end)
    check(
        t <= stop and rates and rates[0]["effective"] <= start,
        "Missing or inconsistent rate history.",
    )
    i = 0
    accrued = rounded = 0
    pieces = []
    while t < stop:
        while i + 1 < len(rates) and rates[i + 1]["effective"] <= t.isoformat():
            i += 1
        boundary = (t + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        if i + 1 < len(rates):
            boundary = min(boundary, datetime.fromisoformat(rates[i + 1]["effective"]))
        right = min(stop, boundary)
        rate = rates[i]
        accrued += micros(right - t) * rate["price"]
        total = (accrued + HOUR // 2) // HOUR
        pieces.append(
            dict(
                start=t.isoformat(),
                end=right.isoformat(),
                price=rate["price"],
                version=rate["version"],
                amount=total - rounded,
            )
        )
        t = right
        rounded = total
    return pieces


def start(r, w, b, now):
    at = now.isoformat()
    check(
        not r["movements"] or r["movements"][-1].get("end") == at,
        "Occupancy history has a gap.",
    )
    move = dict(
        id=uid(),
        ward=w["id"],
        wardName=w["name"],
        bed=b["id"],
        bedName=b["name"],
        start=at,
    )
    r["movements"].append(move)
    r.update(ward=w["id"], bed=b["id"])


def end(tx, r, w, b, now):
    check(r["movements"], "Missing bed movement. Reconcile this stay.")
    move = r["movements"][-1]
    check(
        move["ward"] == w["id"] and move["bed"] == b["id"] and "end" not in move,
        "Movement mismatch.",
    )
    key = "occupancy-" + move["id"]
    check(not tx.get(key), "Occupancy interval already closed.")
    move["end"] = now.isoformat()
    pieces = split(move["start"], move["end"], w["rates"])
    move["amount"] = sum(x["amount"] for x in pieces)
    tx.put(key, dict(move, stay=r["stay"], account=r["account"], windows=pieces))
    r["closedAmount"] += move["amount"]


def preview(tx, r, w, now):
    history = r["movements"]
    if not history:
        return dict(
            amount=0,
            windows=[],
            issues=["Missing bed movement"] if r.get("stay") else [],
        )
    issues = []
    for before, after in zip(history, history[1:]):
        if before.get("end") != after["start"]:
            issues.append("Non-contiguous movement history")
    last = history[-1]
    active = r["status"] == "Admitted"
    if active == bool(last.get("end")):
        issues.append("Last movement and admission disagree")
    if active and w:
        b = w["beds"].get(last["bed"], {})
        if b.get("admission") != r["id"] or b.get("state") != "Occupied":
            issues.append("Bed claim differs from the stay")
    windows = split(last["start"], now.isoformat(), w["rates"]) if active and w else []
    return dict(
        amount=r["closedAmount"] + sum(x["amount"] for x in windows),
        windows=windows,
        issues=issues,
    )
