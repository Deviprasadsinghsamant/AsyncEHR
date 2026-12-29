"""Clinic dashboard computed from daily operational documents, without patient scans."""

from collections import Counter
from datetime import datetime, timedelta

from backend.clinical.records import as_date, require
from backend.scheduling.queue import day_key, empty_day, empty_live


def record_activity(tx, day, event):
    key = day_key(day)
    daily = tx.get(key, empty_day())
    counts = daily.setdefault("activity", {})
    counts[event] = counts.get(event, 0) + 1
    tx.put(key, daily)


def minutes(start, end):
    return max(
        0,
        (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
        / 60,
    )


def dashboard(tx, data, now):
    kind = data.get("kind")
    require(
        kind in ("overview", "finance", "flow", "appointments", "clinical"),
        "Choose a KPI report.",
    )
    money = kind in ("finance", "overview")
    visits = kind in ("overview", "clinical", "flow")
    start, end = as_date(data.get("start")), as_date(data.get("end"))
    length = (end - start).days + 1
    require(
        1 <= length <= 92 and end <= now.date(),
        "Select 1 to 92 days ending today or earlier.",
    )
    dates = [start + timedelta(days=i) for i in range(length)]
    keys = [day_key(day) for day in dates]
    tx.prefetch(keys)
    # Every ledger posting stamps net (even zero) on the corresponding chair day.
    tx.prefetch(
        [
            "money-" + str(day)
            for day in dates
            if money and "net" in tx.get(day_key(day), {})
        ]
    )
    live = tx.get("live", empty_live()) if visits else empty_live()
    active = live["active"]
    if visits and live.get("outpatientV2"):
        from backend.facilities.directory import DIRECTORY_KEY

        keys = [
            "lane-" + uid
            for uid, row in tx.get(DIRECTORY_KEY)["items"].items()
            if row["kind"] == "assignment" and row["active"]
        ]
        tx.prefetch(keys)
        active = [
            ticket for key in keys for ticket in tx.get(key, {}).get("active", [])
        ]
    total, hours, activity = Counter(), Counter(), Counter()
    series = []
    for day in dates:
        daily = tx.get(day_key(day), empty_day())
        ledger = tx.get("money-" + str(day), {}) if money and "net" in daily else {}
        row = Counter()
        for k in ("captured", "refunded", "billed", "credits", "cash"):
            row[k] = ledger.get(k, 0)
        row["net"] = row["captured"] - row["refunded"]
        row["netBilled"] = row["billed"] - row["credits"]
        row["invoices"] = sum(e["kind"] == "Invoice" for e in ledger.get("entries", []))
        row["payments"] = sum(e["kind"] == "Receipt" for e in ledger.get("entries", []))
        row["payments"] += ledger.get("shiftCounts", {}).get("Receipt", 0)
        row["invoices"] += ledger.get("shiftCounts", {}).get("Invoice", 0)
        if kind == "finance":
            for h, net in ledger.get("shiftHours", {}).items():
                hours[int(h)] += net
        if kind in ("overview", "clinical"):
            activity.update(daily.get("activity", {}))
        if kind == "finance":
            for entry in ledger.get("entries", []):
                if entry["kind"] in ("Receipt", "Refund"):
                    hours[datetime.fromisoformat(entry["time"]).hour] += entry[
                        "amount"
                    ] * (1 if entry["kind"] == "Receipt" else -1)
        for appt in (
            daily["appointments"] if kind in ("overview", "appointments") else []
        ):
            if kind == "appointments":
                hours[int(appt["time"][:2])] += 1
            status = appt["status"]
            row["appointments"] += 1
            if status == "Cancelled":
                row["cancelled"] += 1
            elif status == "Scheduled":
                if (day, appt["time"]) < (now.date(), now.strftime("%H:%M")):
                    row["unconfirmed"] += 1
                else:
                    row["upcoming"] += 1
            else:
                row["attended"] += 1
            if status != "Cancelled":
                row["bookedMinutes"] += appt["duration"]
            row["rescheduled"] += bool(appt.get("history"))
        # Active visits are assigned to their arrival day. Closed visits use the closure day.
        current = [x for x in active if x["day"] == str(day)]
        for visit in daily["closed"] + current if visits else []:
            row["visits"] += 1
            row["walkins"] += not visit.get("appointment")
            row["priority"] += bool(visit.get("priority"))
            row["urgent"] += bool(visit.get("escalatedAt"))
            row["completed"] += visit["status"] == "Completed"
            row["left"] += visit["status"] == "Left"
            row["inCare"] += visit["status"] == "In consultation"
            row["waiting"] += visit["status"] in ("Waiting", "Deferred", "Called")
            hours[datetime.fromisoformat(visit["arrived"]).hour] += 1
            if visit.get("started") and visit["status"] in (
                "Completed",
                "In consultation",
            ):
                row["waitMinutes"] += minutes(visit["arrived"], visit["started"])
                row["waitSamples"] += 1
                if visit.get("ended"):
                    row["chairMinutes"] += minutes(visit["started"], visit["ended"])
                    row["chairSamples"] += 1
        total.update(row)
        series.append(
            dict(
                day=str(day),
                net=row["net"],
                completed=row["completed"],
                visits=row["visits"],
                appointments=row["appointments"],
            )
        )
    return dict(
        kind=kind,
        start=str(start),
        end=str(end),
        asOf=now.isoformat(),
        totals=dict(total),
        series=series,
        activity=dict(activity),
        hours=[hours[i] for i in range(24)],
    )
