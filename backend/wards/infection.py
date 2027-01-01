"""Lines and catheters, isolation, and infections caught in hospital.

Device days are counted once a day, at midnight, for the ward the patient is in.
Closed days are added up per month. Days still running come from the ward list.
"""

from datetime import datetime, timedelta

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import as_date, check, ref, require, string, uid
from backend.safety import register
from backend.wards.medicines import point

DEVICES = ("Central line", "Urinary catheter", "Ventilator")
ISOLATION = ("Contact", "Droplet", "Airborne", "Protective")
# Infection and the device it is counted against.
INFECTIONS = {
    "Bloodstream infection from a central line": "Central line",
    "Urine infection from a catheter": "Urinary catheter",
    "Pneumonia from a ventilator": "Ventilator",
    "Surgical site infection": "",
    "Other hospital infection": "",
}
ACTIONS = (
    "device-in",
    "device-out",
    "isolate",
    "end-isolation",
    "infection",
    "withdraw-infection",
)
SAME_DAYS = 14
MONTHS = 13


def midnights(start, end):
    """Midnights between two times, counted in the month of the day that ended."""
    day, last = datetime.fromisoformat(start).date(), datetime.fromisoformat(end).date()
    result = {}
    while day < last:
        month = str(day)[:7]
        result[month] = result.get(month, 0) + 1
        day += timedelta(days=1)
    return result


def book(tx, ward):
    return tx.get("ward-infection-" + ward, {"months": {}})


def tally(tx, ward, group, name, months):
    ledger = book(tx, ward)
    for month, n in months.items():
        row = ledger["months"].setdefault(month, dict(days={}, infections={}))[group]
        row[name] = max(0, row.get(name, 0) + n)
    for old in sorted(ledger["months"])[:-MONTHS]:
        del ledger["months"][old]
    tx.put("ward-infection-" + ward, ledger)


def leave(tx, r, now):
    """Close the day count of the ward the patient is leaving."""
    for x in r.get("devices", {}).values():
        if not x.get("end"):
            tally(
                tx, r["ward"], "days", x["kind"], midnights(x["since"], now.isoformat())
            )
            x.update(since=now.isoformat(), moved=True)


def depart(tx, r, now):
    leave(tx, r, now)
    for x in r.get("devices", {}).values():
        x.setdefault("end", now.isoformat())
    r.pop("isolation", None)


def cleaning(r, text):
    return text + " · clean after isolation" if r.get("isolation") else text


def place(r, moment):
    """The ward this patient was in at that moment."""
    here = r["movements"][0]
    for m in r["movements"]:
        if m["start"] <= moment:
            here = m
    return here


def record(tx, book_, r, p, actor, d, now):
    kind = d.get("kind")
    require(kind in INFECTIONS, "Choose the infection.")
    onset = as_date(d.get("onset"))
    admitted = datetime.fromisoformat(r["admitted"]).date()
    require(admitted <= onset <= now.date(), "Check the date it started.")
    known = r.setdefault("infections", {})
    check(
        not any(
            x["kind"] == kind
            and abs((onset - as_date(x["onset"])).days) < SAME_DAYS
            and not x.get("withdrawn")
            for x in known.values()
        ),
        f"This infection is already recorded within {SAME_DAYS} days.",
    )
    device = INFECTIONS[kind]
    if device:
        # In place for more than two days, and still in or removed the day before.
        near = [
            x
            for x in r.get("devices", {}).values()
            if x["kind"] == device
            and x["start"][:10] <= str(onset - timedelta(days=2))
            and x.get("end", "9999")[:10] >= str(onset - timedelta(days=1))
        ]
        check(
            near,
            f"No {device.lower()} was in place for more than two days before this. "
            "Record the device first, or choose another infection.",
        )
    elif kind != "Surgical site infection":
        check(
            onset >= admitted + timedelta(days=2),
            "It started within two days of admission, so it was not caught here.",
        )
    text = string(d.get("basis"), 500)
    organism = string(d.get("organism", ""), 120, True)
    # A move the same day or the day before counts for the ward the patient left.
    source = place(r, str(onset - timedelta(days=1)))
    c = register.blank(
        register.INCIDENT,
        book_["facility"],
        now,
        category="Infection",
        harm=register.HARM[2] if d.get("serious") else register.HARM[1],
        status="Reported",
        urgent=bool(d.get("serious")),
        label=p["name"],
        patient=p["id"],
        happened=str(onset) + "T00:00",
        place=source["wardName"],
        text=" · ".join(filter(None, [kind, organism, text])),
        action="",
        reporter=actor["id"],
        reportedBy=actor["name"],
    )
    register.save(tx, c, actor["name"], "Opened", now)
    item = dict(
        id=uid(),
        kind=kind,
        onset=str(onset),
        organism=organism,
        basis=text,
        ward=source["ward"],
        wardName=source["wardName"],
        incident=c["id"],
        number=c["number"],
        by=actor["name"],
        at=now.isoformat(),
    )
    known[item["id"]] = item
    tally(tx, item["ward"], "infections", kind, {item["onset"][:7]: 1})
    return dict(item)


def apply(tx, book_, r, p, actor, action, d, now):
    if action == "device-in":
        kind = d.get("kind")
        require(kind in DEVICES, "Choose the device.")
        start = point(d.get("start"), now)
        check(now - timedelta(days=365) <= start <= now, "Check when it was put in.")
        devices = r.setdefault("devices", {})
        check(
            sum(not x.get("end") for x in devices.values()) < 8 and len(devices) < 60,
            "Record the removal of an earlier device first.",
        )
        item = dict(
            id=uid(),
            kind=kind,
            site=string(d.get("site", ""), 80, True),
            start=start.isoformat(),
            since=max(start.isoformat(), r["movements"][-1]["start"]),
            by=actor["name"],
        )
        devices[item["id"]] = item
        return dict(item)
    if action == "device-out":
        item = r.get("devices", {}).get(ref(d.get("device")))
        check(item and not item.get("end"), "Already removed. Refresh the chart.")
        if d.get("mistake"):
            check(
                not item.get("moved"),
                "Days were already counted on another ward. Record the removal.",
            )
            del r["devices"][item["id"]]
            return dict(item, removed="Entered by mistake")
        end = point(d.get("end"), now)
        check(
            datetime.fromisoformat(item["since"]) <= end <= now,
            "Check when it was removed.",
        )
        item.update(end=end.isoformat(), endBy=actor["name"])
        tally(
            tx, r["ward"], "days", item["kind"], midnights(item["since"], item["end"])
        )
        return dict(item)
    if action == "isolate":
        kind = d.get("kind")
        require(kind in ISOLATION, "Choose the precautions.")
        r["isolation"] = dict(
            kind=kind,
            reason=string(d.get("reason"), 300),
            since=now.isoformat(),
            by=actor["name"],
        )
        return dict(r["isolation"])
    if action == "end-isolation":
        check(r.get("isolation"), "Isolation has already ended.")
        return dict(r.pop("isolation"), ended=string(d.get("reason"), 300))
    check(actor["role"] in CLINICIANS, "A doctor records infections.", 403)
    if action == "infection":
        return record(tx, book_, r, p, actor, d, now)
    item = r.get("infections", {}).get(ref(d.get("infection")))
    check(item and not item.get("withdrawn"), "Already withdrawn. Refresh the chart.")
    item["withdrawn"] = string(d.get("reason"), 300)
    tally(tx, item["ward"], "infections", item["kind"], {item["onset"][:7]: -1})
    c = tx.get("safety-" + item["incident"])
    note = "Infection withdrawn: " + item["withdrawn"]
    register.save(tx, c, actor["name"], "comment", now, note)
    return dict(item)


def brief(r):
    """What the ward list needs to show and to count the days still running."""
    return [
        {k: x[k] for k in ("kind", "start", "since")}
        for x in r.get("devices", {}).values()
        if not x.get("end")
    ]


def view(tx, w, now):
    """Rates per 1,000 device days, newest month first."""
    months = {
        k: dict(days=dict(v["days"]), infections=dict(v["infections"]))
        for k, v in book(tx, w["id"])["months"].items()
    }
    current = str(now.date())[:7]
    months.setdefault(current, dict(days={}, infections={}))
    for row in w["queue"].values():
        # An incoming patient is still counted by the ward they are in.
        if not row.get("bed"):
            continue
        for x in row.get("devices", []):
            for month, n in midnights(x["since"], now.isoformat()).items():
                days = months.setdefault(month, dict(days={}, infections={}))["days"]
                days[x["kind"]] = days.get(x["kind"], 0) + n
    result = []
    for month in sorted(months, reverse=True)[:6]:
        found = months[month]
        lines = []
        for kind, device in INFECTIONS.items():
            cases, days = found["infections"].get(kind, 0), found["days"].get(device, 0)
            if device or cases:
                lines.append(
                    dict(
                        kind=kind,
                        device=device,
                        cases=cases,
                        days=days if device else None,
                        rate=round(1000 * cases / days, 1) if days else None,
                    )
                )
        result.append(dict(month=month, rows=lines))
    return dict(months=result, devices=list(DEVICES))
