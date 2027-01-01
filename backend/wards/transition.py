"""Clinical discharge, physical departure, post-stay work and financial handoff."""

from backend.auth.permissions import CLINICIANS
from backend.billing import accounts
from backend.clinical import library
from backend.clinical.records import (
    check,
    find,
    issue,
    record_key,
    ref,
    string,
)
from backend.notifications.reminders import notify
from backend.operations import diagnostics
from backend.wards import directory, infection, medicines, occupancy

FINAL_ACTIONS = (
    "release-summary",
    "withdraw-summary",
    "follow-up-stay",
    "communicate",
    "reassign-review",
)
ACTIONS = ("plan", "sign-discharge", "revise", "depart", *FINAL_ACTIONS)
FIELDS = (
    "diagnoses",
    "procedures",
    "course",
    "investigations",
    "condition",
    "reconciliation",
    "prescription",
    "destination",
    "instructions",
    "followUp",
    "contact",
    "references",
)
DISPOSITIONS = ("Home", "Onward transfer", "Self-discharge", "Death")


def future(a, now):
    return a.get("status") == "Scheduled" and (a["day"], a["time"]) > (
        str(now.date()),
        now.strftime("%H:%M"),
    )


def orders(tx, r):
    keys = list(r.get("tests", []))
    if r.get("encounter"):
        keys += tx.get("encounter-" + r["encounter"]).get("orders", [])
    tx.prefetch(["order-" + k for k in keys])
    items = [tx.get("order-" + k) for k in keys]
    check(
        all(x and x["patient"] == r["patient"] for x in items), "Check linked orders."
    )
    return items


def reviewer(tx, book, r, actor, d, now):
    team = directory.team(tx, book, r["ward"], now)
    owner, backup = ref(d.get("owner")), ref(d.get("backup"))
    check(
        owner != backup
        and all(team.get(k, {}).get("role") in CLINICIANS for k in (owner, backup)),
        "Assign a reviewing clinician and a separate backup.",
    )
    return dict(owner=owner, backup=backup)


def follow_index(tx, r, now):
    key = "ward-follow-" + r["ward"]
    work = tx.get(key, {})
    index = r["id"]
    if r.get("reviewers") and (not r.get("followed") or r.get("pendingResults")):
        work[index] = dict(
            id=index,
            label=r["label"],
            due=r["due"],
            pending=len(r.get("pendingResults", [])),
            **r["reviewers"],
        )
    else:
        work.pop(index, None)
    check(len(work) <= 300, "Review outstanding follow-ups first.")
    tx.put(key, work)


def changed_result(tx, row, now):
    link = row.get("wardReview")
    if not link:
        return
    r = tx.get("admission-" + link["admission"])
    check(r and r["patient"] == row["patient"], "Check result assignment.")
    if row["review"] != "Action recorded":
        r.setdefault("pendingResults", {})[row["id"]] = row["revision"]
        follow_index(tx, r, now)
        tx.put("admission-" + r["id"], r)


def estimate(r):
    return sum(
        m["price"] * (m["total"] - m["returned"])
        for m in r.get("meds", {}).values()
        if m.get("issued")
    )


def reconcile(r):
    check(not r.get("unitCases"), "Complete hospital unit handovers before discharge.")
    check(
        not r.get("transfer") and not r.get("offer") and not r.get("correction"),
        "Resolve handovers or corrections first.",
    )
    check(
        not any(medicines.pending(m) for m in r.get("meds", {}).values()),
        "Stop or complete orders and reconcile all remaining units with pharmacy.",
    )
    check(not r.get("tasks"), "Resolve remaining care tasks.")


def finish(tx, book, r, p, w, actor, d, now):
    from backend.wards.admissions import bed, match

    match(d, p)
    reconcile(r)
    b = bed(w, r["bed"], d.get("sourceVersion"))
    check(
        b.get("admission") == r["id"] and b["state"] == "Occupied",
        "Bed ownership changed.",
    )
    occupancy.end(tx, r, w, b, now)
    reason = infection.cleaning(r, "Departed")
    occupancy.change(tx, w, b, now, actor, "Cleaning", reason)
    infection.depart(tx, r, now)
    a = tx.get(r["account"])
    check(a.get("inpatientStay") == r["stay"], "Account link changed.")
    a.pop("inpatientStay")
    a.setdefault("departures", {})[r["stay"]] = dict(
        at=now.isoformat(),
        state="Open",
        investigations=[
            x["id"] for x in orders(tx, r) if x["destination"] == "In-house"
        ],
    )
    accounts.save(tx, a, p, now)

    def charge(key, kind, name, amount):
        if amount:
            accounts.capture(
                tx,
                dict(
                    id=key,
                    patient=p["id"],
                    facility=book["facility"],
                    encounter=r["stay"],
                ),
                kind,
                dict(name=name, price=amount, department="Inpatient"),
                now,
            )

    for m in r["movements"]:
        charge(
            m["id"], "Occupancy", m["wardName"] + " · Bed " + m["bedName"], m["amount"]
        )
    for m in r.get("meds", {}).values():
        if m.get("issued"):
            units = m["total"] - m["returned"]
            charge(
                m["issued"],
                "Pharmacy",
                m["medicine"] + " × " + str(units),
                m["price"] * units,
            )
    r.update(status="Departed", stage="Departed", ended=now.isoformat(), bed=None)
    return dict(stay=r["stay"], occupancy=r["closedAmount"], medicines=estimate(r))


def assign_results(tx, r, items, actor, now):
    # Save the link before publishing a diagnostic revision, including later corrections.
    tx.put("admission-" + r["id"], r)
    for x in items:
        if x["status"] == "Cancelled":
            continue
        link = x.get("wardReview")
        check(
            not link or link["admission"] == r["id"],
            "Result already assigned to another discharge.",
        )
        x["wardReview"] = dict(admission=r["id"], ward=r["ward"], **r["reviewers"])
        diagnostics.save(tx, x, actor, now, "Assigned discharge review")
    follow_index(tx, r, now)


def apply(tx, book, r, p, w, actor, action, d, now):
    from backend.wards.admissions import allowed

    role = actor["id"]
    signed = r.get("summary")
    if action == "depart":
        allowed(role in (r["doctor"], r["nurse"]))
        check(
            signed and r.get("stage") == "Clinically discharged",
            "Sign the discharge summary first.",
        )
        return finish(tx, book, r, p, w, actor, d, now)
    allowed(actor["role"] in CLINICIANS)
    if action in ("communicate", "follow-up-stay"):
        allowed(signed and role in r["reviewers"].values())
        info = dict(
            by=actor["name"], at=now.isoformat(), contact=string(d.get("contact"), 500)
        )
        if action == "communicate":
            key = ref(d.get("order"))
            row = tx.get("order-" + key)
            check(
                key in r["pendingResults"]
                and row["revision"] == d.get("revision")
                and row["review"] == "Action recorded",
                "Review the current result in Diagnostics before recording contact.",
            )
            info.update(
                order=key, revision=row["revision"], released=row.get("released", False)
            )
            r["pendingResults"].pop(key)
        else:
            check(
                r["status"] == "Departed" and not r.get("followed"),
                "Check the follow-up status.",
            )
            r["followed"] = info
        follow_index(tx, r, now)
        return info
    if action == "reassign-review":
        allowed(
            signed
            and (
                role == r["doctor"]
                or role in r["reviewers"].values()
                or directory.manager(actor, book)
            )
        )
        r["reviewers"] = reviewer(tx, book, r, actor, d, now)
        assign_results(tx, r, orders(tx, r), actor, now)
        return r["reviewers"]
    allowed(role == r["doctor"])
    if action in ("release-summary", "withdraw-summary"):
        check(
            signed and signed == d.get("document"), "Select the current signed summary."
        )
        meta = find(p["timeline"], signed)
        share = action == "release-summary"
        check(
            meta["released"] != share
            and (not share or r["plan"]["disposition"] != "Death"),
            "Restricted release or unchanged sharing state.",
        )
        meta["released"] = share
        meta["patientOnly"] = True
        r["released"] = share
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
        notify(tx, p["id"], "update", now)
        return dict(
            document=signed, recipient=string(d.get("recipient"), 150), shared=share
        )
    if action == "revise":
        check(signed and not r.get("released"), "Withdraw the previous summary first.")
        r["prior"] = r.pop("summary")
        r["stage"] = "Discharge planned"
        r["amendment"] = string(d.get("reason"), 300)
        return dict(reason=r["amendment"], previous=r["prior"])
    check(
        not signed and not r.get("transfer") and not r.get("offer"),
        "Resolve handovers or revise the signed summary.",
    )
    items = orders(tx, r)
    if action == "plan":
        plan = {
            k: string(
                d.get(k, ""), 1000, k in ("references", "procedures", "prescription")
            )
            for k in FIELDS
        }
        check(d.get("disposition") in DISPOSITIONS, "Choose a disposition.", 422)
        plan["disposition"] = d["disposition"]
        plan["coded"] = library.chosen(tx, d.get("coded", []))
        if d.get("appointment"):
            appointment = p.get("appointments", {}).get(ref(d["appointment"]))
            check(
                appointment and future(appointment, now),
                "Choose a future appointment on this chart.",
            )
            plan["appointment"] = dict(appointment)
        plan["notifications"] = string(
            d.get("notifications", ""), 500, plan["disposition"] == "Home"
        )
        due = medicines.point(d.get("due"), now)
        check(due > now, "Choose a future review time.")
        r.update(
            label=p["name"],
            plan=plan,
            stage="Discharge planned",
            reviewers=reviewer(tx, book, r, actor, d, now),
            due=due.isoformat(),
            plannedOrders={x["id"]: x["revision"] for x in items},
        )
        return dict(plan=plan, reviewers=r["reviewers"], due=r["due"])
    reconcile(r)
    check(
        r.get("stage") == "Discharge planned"
        and r.get("plan")
        and r["due"] > now.isoformat()
        and r["plannedOrders"] == {x["id"]: x["revision"] for x in items},
        "Update the plan and review current reports and due time.",
    )
    appointment = r["plan"].get("appointment")
    if appointment:
        check(
            appointment == p["appointments"].get(appointment["id"])
            and future(appointment, now),
            "Follow-up appointment changed. Update the plan.",
        )
    reviewer(tx, book, r, actor, r["reviewers"], now)
    r["pendingResults"] = {
        x["id"]: x["revision"]
        for x in items
        if x["review"] != "Action recorded" or x["id"] in r.get("pendingResults", {})
    }
    data = dict(
        r["plan"],
        attending=actor["name"],
        registration=actor.get("registration", ""),
        admitted=r["admitted"],
        clinicalDischarge=now.isoformat(),
        followUpTime=r["due"],
        pendingTests=[x["name"] for x in items if x["id"] in r["pendingResults"]],
        version=len(r.get("summaries", [])) + 1,
        amendment=r.get("amendment", ""),
    )
    data.pop("notifications", None)
    meta = issue(tx, p, "Discharge", data, actor, now)
    if not r.get("prior"):
        library.signed(tx, p, data.get("coded", []), book["facility"], actor, now)
    meta["patientOnly"] = True
    if r.get("prior"):
        find(p["timeline"], r["prior"])["status"] = "Superseded"
    r.update(stage="Clinically discharged", summary=meta["id"], released=False)
    r.setdefault("summaries", []).append(meta["id"])
    p["version"] += 1
    tx.put(record_key(p["id"]), p)
    assign_results(tx, r, items, actor, now)
    return dict(document=meta["id"], version=data["version"], reviewers=r["reviewers"])
