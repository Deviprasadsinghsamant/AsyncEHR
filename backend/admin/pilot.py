"""Owner pilot reviews. Return aggregates only, never appointment or chart rows."""

import json
import re
from collections import Counter, defaultdict
from datetime import timedelta
from math import ceil
from statistics import median

from backend.admin import lab_trial
from backend.auth.staff import digest
from backend.billing.reconciliation import PAGE
from backend.clinical.metrics import minutes
from backend.clinical.records import as_date, check, integer, require, string, uid
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import DIRECTORY, OWNERS, default_id, key
from backend.scheduling.queue import day_key

NUMBERS = (
    "price",
    "staff",
    "staffIncluded",
    "aiUsed",
    "aiIncluded",
    "messagesUsed",
    "messagesIncluded",
    "cloud",
    "ai",
    "other",
    "support",
    "supportMinutes",
    "tickets",
    "nearMisses",
    "openIncidents",
    "reads",
    "writes",
    "projectReads",
    "projectWrites",
    "projectCost",
)
OUTCOMES = ("Undecided", "Declined", "Interested", "Agreed", "Renewed")
PAID = ("Agreed", "Renewed")


def reference(value):
    v = string(value, 48)
    require(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{1,47}", v),
        "Use a short internal reference without spaces.",
    )
    return v


def inputs(data, now):
    start, end = as_date(data.get("start")), as_date(data.get("end"))
    length = (end - start).days + 1
    require(
        1 <= length <= 31 and end <= now.date(),
        "Choose up to 31 days ending today or earlier.",
    )
    dates = [str(start + timedelta(days=i)) for i in range(length)]
    days = data.get("scheduled")
    require(
        isinstance(days, list)
        and 0 < len(days) <= length
        and all(day in dates for day in days)
        and len(set(days)) == len(days),
        "Confirm the scheduled clinic days.",
    )
    return dates, sorted(days)


def percentiles(values):
    return {
        "n": len(values),
        "median": round(median(values), 1) if values else None,
        "p90": round(sorted(values)[ceil(len(values) * 0.9) - 1], 1)
        if values
        else None,
    }


def usage(tx, code, site, dates, scheduled, plan):
    keys = [
        key(code, prefix)
        for day in dates
        for prefix in (day_key(as_date(day)), "money-" + day)
    ]
    tx.prefetch(
        keys
        + [
            key(code, "pilot-delivery-" + month)
            for month in sorted({d[:7] for d in dates})
        ]
    )
    weeks = defaultdict(lambda: defaultdict(set))
    summary = Counter()
    deliveries = Counter()
    series = []
    waits = []
    for day in dates:
        daily = tx.get(key(code, day_key(as_date(day))), {})
        money = tx.get(key(code, "money-" + day), {})
        counts = tx.get(key(code, "pilot-delivery-" + day[:7]), {}).get(day)
        if counts:
            deliveries.update(counts)
        controls = money.get("chargeControl", {})
        groups = (
            list(controls.values()) if site == "clinic" else [controls.get(site, {})]
        )
        for group in groups:
            summary["flagged"] += group.get("flags", 0)
            summary["unreviewed"] += (
                group.get("size", 0) + PAGE - 1
            ) // PAGE - group.get("reviewed", 0)
        summary["openShifts"] += money.get("openShifts", 0)
        summary["variances"] += money.get("pilotVariances", 0)
        week = as_date(day)
        roles = weeks[str(week - timedelta(days=week.weekday()))]
        total = left = 0
        for visit in daily.get("closed", []):
            if site != "clinic" and visit.get("facility", plan.get("primary")) != site:
                continue
            if visit["status"] != "Completed":
                left += visit["status"] == "Left"
                continue
            total += 1
            if visit.get("started") and visit.get("arrived"):
                waits.append(minutes(visit["arrived"], visit["started"]))
            for attr, role in (("providerId", "clinicians"), ("readyBy", "intake")):
                if visit.get(attr):
                    roles[role].add(visit[attr])
        for facility, staff in daily.get("pilotTeam", {}).items():
            if site == "clinic" or site == facility:
                for role, ids in staff.items():
                    roles[role].update(ids)
        series.append(
            {
                "day": day,
                "scheduled": day in scheduled,
                "completed": total,
                "left": left,
            }
        )
    active = sum(x["completed"] > 0 and x["scheduled"] for x in series)
    first = next((r["day"] for r in series if r["completed"]), None)
    return {
        "series": series,
        "active": active,
        "scheduled": len(scheduled),
        "first": first,
        "completed": sum(x["completed"] for x in series),
        "left": sum(x["left"] for x in series),
        "weekly": [
            {"start": week, "roles": {r: len(ids) for r, ids in roles.items()}}
            for week, roles in weeks.items()
        ],
        "wait": percentiles(waits),
        "finance": dict(summary),
        "delivery": dict(deliveries),
    }


def pricing(d, visits):
    values = {k: integer(d.get(k), 10**11, 0) for k in NUMBERS}
    require(
        values["price"] and values["staffIncluded"],
        "Enter a positive proposed fee and included staff.",
    )
    require(
        values["reads"] <= values["projectReads"]
        and values["writes"] <= values["projectWrites"]
        and values["cloud"] <= values["projectCost"],
        "Facility allocations cannot exceed project usage.",
    )
    require(
        d.get("outcome") in OUTCOMES and d.get("basis") in ("Estimated", "Measured"),
        "Select the cost basis and partner decision.",
    )
    values.update(
        outcome=d["outcome"], basis=d["basis"], reference=reference(d.get("reference"))
    )
    cost = sum(values[k] for k in ("cloud", "ai", "other", "support"))
    overages = {
        k: max(0, values[k] - values[included])
        for k, included in (
            ("staff", "staffIncluded"),
            ("aiUsed", "aiIncluded"),
            ("messagesUsed", "messagesIncluded"),
        )
    }
    return {
        "input": values,
        "cost": cost,
        "margin": values["price"] - cost,
        "perVisit": round(cost / visits) if visits else None,
        "overages": overages,
    }


def decision(rows):
    blockers = []
    if len(rows) != 2 or len({r["clinic"] for r in rows}) != 2:
        blockers.append("Choose two independent partner clinics.")
    if len({(r["start"], r["end"]) for r in rows}) != 1:
        blockers.append("Compare the same dates.")
    if any(r["stats"]["active"] * 2 <= r["stats"]["scheduled"] for r in rows):
        blockers.append("Usage must exceed half of scheduled days at each site.")
    if not any(r["input"]["outcome"] in PAID for r in rows):
        blockers.append("No paid continuation recorded.")
    if any(
        r["input"]["basis"] != "Measured"
        or r["margin"] < 0
        or not r["stats"]["completed"]
        for r in rows
    ):
        blockers.append("Check measured costs against the proposed fees.")
    if any(r["input"]["openIncidents"] for r in rows):
        blockers.append("Resolve open safety incidents.")
    if any(
        r["stats"]["finance"].get(k)
        for r in rows
        for k in ("flagged", "unreviewed", "variances")
    ):
        blockers.append("Finish outstanding finance reviews.")
    if any(any(r["overages"].values()) for r in rows):
        blockers.append("Revisit the proposed allowances.")
    if len(rows) == 2:
        a, b = [r["input"] for r in rows]
        if any(
            a[p] != b[p] or a[k] + b[k] > a[p]
            for k, p in (
                ("reads", "projectReads"),
                ("writes", "projectWrites"),
                ("cloud", "projectCost"),
            )
        ):
            blockers.append("Reconcile shared project usage and allocations.")
    return {
        "blockers": blockers,
        "paid": sum(r["input"]["outcome"] in PAID for r in rows),
        "renewed": sum(r["input"]["outcome"] == "Renewed" for r in rows),
    }


def location(tx, d):
    code = d.get("clinic")
    check(
        code in [default_id(), *tx.get(DIRECTORY, {"codes": []})["codes"]],
        "Unknown clinic.",
        404,
    )
    plan = tx.get(key(code, DIRECTORY_KEY), {})
    sites = [
        {"id": x["id"], "name": x["name"]}
        for x in plan.get("items", {}).values()
        if x["kind"] == "facility" and x["active"]
    ]
    if not sites:
        sites = [{"id": "clinic", "name": "Clinic"}]
    return code, plan, sites


def audit(tx, actor, now, action, target):
    tx.put(
        key(OWNERS, "pilot-event-" + uid()),
        {
            "actor": actor["id"],
            "at": now.isoformat(),
            "action": action,
            "target": target,
        },
    )


def control(tx, actor, d, now):
    action = d["action"]
    stamp = now.isoformat()
    if action == "pilot-history":
        return tx.get(key(OWNERS, "pilot-recent"), {"items": []})
    if action == "pilot-publications":
        return {"items": list(tx.get(key(OWNERS, "pilot-publications"), {}).values())}
    if action in (
        "pilot-compare",
        "pilot-allow",
        "pilot-withdraw",
        "pilot-study",
        "pilot-publish",
    ):
        ids = d.get("ids")
        require(
            isinstance(ids, list)
            and len(ids) == 2
            and all(isinstance(i, str) and re.fullmatch("[a-f0-9]{32}", i) for i in ids)
            and ids[0] != ids[1],
            "Choose two saved reviews.",
        )
        rows = [tx.get(key(OWNERS, "pilot-review-" + i)) for i in sorted(ids)]
        check(all(rows), "Review missing.", 404)
        result = decision(rows)
        study = digest("|".join(sorted(ids)))
        permission = key(OWNERS, "pilot-permission-" + study)
        old = tx.get(permission, {"revision": 0, "allowed": False})
        if action == "pilot-compare":
            return dict(result, rows=rows, permission=old, asOf=stamp)
        check(
            len({r["clinic"] for r in rows}) == 2
            and len({(r["start"], r["end"]) for r in rows}) == 1,
            "Choose two clinics for the same period.",
        )
        check(
            old["revision"] == d.get("revision"), "Permission changed. Compare again."
        )
        audit(tx, actor, now, action, study)
        if action in ("pilot-study", "pilot-publish"):
            check(old["allowed"], "Both partners must permit publication.", 403)
            excerpt = {
                "start": rows[0]["start"],
                "end": rows[0]["end"],
                "sites": [
                    {
                        name: r["stats"][name]
                        for name in ("active", "scheduled", "completed")
                    }
                    for r in rows
                ],
                "paid": result["paid"],
                "partners": len(rows),
            }
            if action == "pilot-study":
                return excerpt
            require(d.get("confirmed") is True, "Confirm sharing this excerpt.")
            check(not old.get("link"), "Already published. Compare again.")
            token = uid()
            registry = tx.get(key(OWNERS, "pilot-publications"), {})
            check(
                len(registry) < 100,
                "Withdraw an older publication before adding another.",
            )
            registry[token] = {
                "ids": sorted(ids),
                "at": stamp,
                "start": excerpt["start"],
                "end": excerpt["end"],
                "link": token,
            }
            tx.put(key(OWNERS, "pilot-publications"), registry)
            tx.put(key(OWNERS, "pilot-public-" + token), excerpt)
            published = dict(old, link=token, revision=old["revision"] + 1, at=stamp)
            tx.put(permission, published)
            return published
        allow = action == "pilot-allow"
        check(allow != old["allowed"], "Permission already changed. Compare again.")
        if old.get("link"):
            registry = tx.get(key(OWNERS, "pilot-publications"), {})
            registry.pop(old["link"], None)
            tx.put(key(OWNERS, "pilot-publications"), registry)
            tx.put(key(OWNERS, "pilot-public-" + old["link"]), {})
        refs = [reference(d.get("first")), reference(d.get("second"))] if allow else []
        if allow:
            require(
                refs[0] != refs[1] and d.get("confirmed") is True,
                "Record both partners’ separate permission references.",
            )
        new = {
            "allowed": allow,
            "at": stamp,
            "revision": old["revision"] + 1,
            "references": refs,
        }
        tx.put(permission, new)
        tx.put(
            key(OWNERS, "pilot-consent-" + study + "-" + str(new["revision"])),
            dict(new, actor=actor["id"]),
        )
        return new
    code, plan, sites = location(tx, d)
    if action == "pilot-sites":
        return {"sites": sites}
    site = d.get("facility")
    check(
        site in [x["id"] for x in sites],
        "Choose an active facility for this clinic.",
        403,
    )
    if action.startswith("pilot-lab-"):
        return lab_trial.run(tx, actor, d, now, code, site)
    require(action in ("pilot-fetch", "pilot-save"), "Choose a pilot operation.")
    dates, scheduled = inputs(d, now)
    stats = usage(tx, code, site, dates, scheduled, plan)
    signature = digest(json.dumps([code, site, stats], sort_keys=True))
    if action == "pilot-fetch":
        return {"stats": stats, "stamp": signature, "asOf": stamp}
    check(signature == d.get("stamp"), "Usage changed. Fetch the report again.")
    result = pricing(d, stats["completed"])
    version = digest(json.dumps([signature, result], sort_keys=True))[:32]
    name = key(OWNERS, "pilot-review-" + version)
    prior = tx.get(name)
    if prior:
        return prior
    row = dict(
        result,
        id=version,
        stats=stats,
        clinic=code,
        facility=site,
        site=next(x["name"] for x in sites if x["id"] == site),
        start=dates[0],
        end=dates[-1],
        asOf=stamp,
    )
    tx.put(name, row)
    recent = tx.get(key(OWNERS, "pilot-recent"), {"items": []})
    recent["items"] = [
        {
            k: row[k]
            for k in ("clinic", "site", "facility", "start", "end", "asOf", "id")
        },
        *recent["items"][:29],
    ]
    tx.put(key(OWNERS, "pilot-recent"), recent)
    audit(tx, actor, now, action, version)
    return row
