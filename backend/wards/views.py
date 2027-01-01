"""Server projections keep staff census data out of portal and display endpoints."""

from datetime import datetime

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import (
    check,
    integer,
    phone_index,
    record_key,
    ref,
    string,
)
from backend.operations.common import listing
from backend.safety import implants
from backend.wards import admissions as ad
from backend.wards import care, infection, kitchen, occupancy
from backend.wards import directory as dr

# Reception manages beds. Isolation is the only care detail it needs.
HIDDEN = ("escalated", "handover", "review", "due", "tasks", "devices", "diet")


def header(p):
    return {k: p[k] for k in ("id", "name", "age", "ageAt", "dob") if k in p} | {
        "ending": p["phone"][-4:],
        "legal": list(p.get("legal", {}).values()),
    }


def project(tx, book, actor, w, now):
    counters = [occupancy.counters(b, now) for b in w["beds"].values()]
    capacity = sum(x[1] for x in counters)
    occupied = sum(x[0] for x in counters)
    beds = []
    for b in w["beds"].values():
        state = occupancy.state(b, now)
        entry = {k: b[k] for k in ("id", "version", "name", "kind", "since")}
        entry["state"] = state
        if state in ("Occupied", "Held"):
            entry.update(admission=b["admission"], expires=b.get("expires"))
            if b["admission"] not in w["queue"]:
                entry["issue"] = "Missing admission in census"
        if state == "Cleaning" and b.get("cleaned"):
            entry["cleaned"] = b["cleaned"]
        if state == "Blocked" and actor["role"] != "Reception":
            entry["reason"] = b.get("reason")
        beds.append(entry)
    # The cloud database does not keep the order of entries within a record. Beds must
    # not change places on the board between two refreshes.
    beds.sort(key=lambda b: (occupancy.label(b["name"]), b["id"]))
    queue = []
    for s in w["queue"].values():
        row = dict(s)
        if row.get("hold") and row["hold"]["expires"] <= now.isoformat():
            row["hold"] = None
        if actor["role"] == "Reception":
            for key in HIDDEN:
                row.pop(key, None)
        queue.append(row)
    return dict(
        ward=w["id"],
        name=w["name"],
        asOf=now.isoformat(),
        updated=w["updated"],
        beds=beds,
        queue=queue,
        version=w["version"],
        rate=w["rates"][-1],
        capacityMinutes=round(capacity / 60000000, 2),
        occupiedMinutes=round(occupied / 60000000, 2),
        occupancy=round(100 * occupied / capacity, 1) if capacity else None,
    )


def clinical_context(tx, r):
    if not r.get("encounter"):
        return {}
    visit = tx.get("encounter-" + r["encounter"])
    intake = tx.get("intake-" + r["encounter"], {})
    check(
        visit
        and visit["patient"] == r["patient"]
        and intake.get("patient", r["patient"]) == r["patient"],
        "Check the linked outpatient chart.",
    )
    replaced = {v["supersedes"] for v in intake.get("values", [])}
    ids = visit.get("orders", [])
    tx.prefetch(["order-" + k for k in ids])
    orders = [tx.get("order-" + k) for k in ids]
    return dict(
        lastObserved=max(
            (
                v["observed"]
                for v in intake.get("values", [])
                if not v["skipped"] and v["id"] not in replaced
            ),
            key=datetime.fromisoformat,
            default=None,
        ),
        orders=[
            {k: o[k] for k in ("name", "status", "review", "urgent", "updated")}
            for o in orders
            if o and o["patient"] == r["patient"]
        ],
    )


def query(tx, book, actor, action, d, now):
    if action == "home":
        manager = dr.manager(actor, book)
        visible = sorted(
            (k for k in book["wards"] if dr.access(tx, book, actor, k, now)),
            key=lambda k: (book["wards"][k]["name"].casefold(), k),
        )
        ad.allowed(manager or visible)
        return dict(
            staff=actor,
            facility=book["facility"],
            manager=manager,
            version=book["version"],
            today=str(now.date()),
            paused=book["paused"],
            wards={k: v["name"] for k, v in book["wards"].items()},
            visible=visible,
            kinds={k: v.get("kinds", ["Standard"]) for k, v in book["wards"].items()},
            teams={k: dr.team(tx, book, k, now) for k in book["wards"]},
            people=dr.people(tx) if manager else {},
            grants={k: v["grants"] for k, v in book["wards"].items()}
            if manager
            else {},
        )
    wid = ref(d.get("ward"))
    ad.allowed(dr.access(tx, book, actor, wid, now))
    w = dr.ward(tx, wid)
    if action == "census":
        return project(tx, book, actor, w, now)
    if action in ("search", "outpatient"):
        ad.allowed(actor["role"] == "Reception" or actor["role"] in CLINICIANS)
        if action == "search":
            people = tx.get(phone_index(string(d.get("phone"), 24)), {}).get(
                "people", []
            )
            return dict(items=[header(p) for p in people])
        v = tx.get("encounter-" + ref(d.get("encounter")))
        check(
            v
            and v["facility"] == book["facility"]
            and v.get("signed")
            and (v["owner"] == actor["id"] or actor["role"] == "Reception"),
            "Choose a signed visit from this facility.",
            403,
        )
        return dict(
            patient=header(tx.get(record_key(v["patient"]))),
            service=v["serviceName"],
            day=v["day"],
        )
    if action in ("infection", "meals"):
        ad.allowed(actor["role"] in dr.CLINICAL)
        if action == "infection":
            return infection.view(tx, w, now)
        return kitchen.sheet(tx, book, actor, d, now)
    if action == "follow":
        ad.allowed(actor["role"] in CLINICIANS)
        return dict(items=list(tx.get("ward-follow-" + wid, {}).values()))
    if action == "archive":
        ad.allowed(actor["role"] in dr.CLINICAL)
        return listing(
            tx, "adt-archive-" + wid, integer(d.get("page", -1), 1000000, -1)
        )
    r = ad.get(tx, book, actor, wid, d.get("id"), now)
    p = tx.get(record_key(r["patient"]))
    if actor["role"] == "Reception":
        check(action == "detail", "Clinical team required.", 403)
        item = ad.snapshot(r, p)
        if item["hold"] and item["hold"]["expires"] <= now.isoformat():
            item["hold"] = None
        for field in HIDDEN:
            item.pop(field, None)
        return dict(
            item, patient=header(p), ward=r["ward"], requestedBy=r["requestedBy"]
        )
    if action == "chart":
        return listing(
            tx, "ward-chart-" + r["id"], integer(d.get("page", -1), 100000, -1)
        )
    if action == "events":
        return listing(
            tx, "adt-history-" + r["id"], integer(d.get("page", -1), 1000000, -1)
        )
    if action == "interval":
        key = ref(d.get("movement"))
        ad.allowed(
            wid == r["ward"]
            and any(m["id"] == key and "end" in m for m in r["movements"])
        )
        interval = tx.get("occupancy-" + key)
        check(
            interval and interval["stay"] == r["stay"],
            "Missing ledger interval. Review the movement.",
        )
        return dict(windows=interval["windows"])
    check(action == "detail", "Invalid view.", 422)
    item = dict(
        r,
        patient=dict(header(p), implants=implants.carried(p)),
        context=clinical_context(tx, r),
    )
    item["teamNames"] = {
        m["id"]: m["name"]
        for m in tx.get("org-staff", {}).values()
        if m["role"] in dr.CLINICAL
    }
    if r.get("hold") and r["hold"]["expires"] <= now.isoformat():
        item["hold"] = None
    if r["ward"] == wid:
        if r.get("stay"):
            item["care"] = care.detail(tx, r, p, actor, now)
        item["preview"] = occupancy.preview(tx, r, w, now)
        if (
            r["status"] not in ad.FINAL
            and tx.get("admission-claim-" + p["id"], {}).get("id") != r["id"]
        ):
            item["preview"]["issues"].append("Patient claim missing")
    return item
