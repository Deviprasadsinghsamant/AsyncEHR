"""Ward chart, assigned care tasks and coordination of stay-scoped commands."""

from backend.auth.permissions import CLINICIANS
from backend.clinical import intake
from backend.clinical.records import (
    check,
    document,
    integer,
    record_key,
    ref,
    string,
    uid,
)
from backend.operations import alerts, diagnostics
from backend.operations.common import listing, publish
from backend.safety import diseases
from backend.wards import directory, infection, kitchen
from backend.wards import medicines as rx
from backend.wards import transition as dc

ACTIONS = (
    "note",
    "observe",
    "fluid",
    "task",
    "complete-task",
    "escalate-task",
    "investigate",
    "diet",
    *infection.ACTIONS,
    *rx.CLINICAL,
    *rx.PHARMACY,
    *dc.ACTIONS,
)


def detail(tx, r, p, actor, now):
    items = dc.orders(tx, r)
    data = dict(
        stage=r.get("stage", "Admitted"),
        tests=[
            {k: x[k] for k in ("id", "name", "status", "review", "revision", "urgent")}
            for x in items
        ],
        appointments=[
            a for a in p.get("appointments", {}).values() if dc.future(a, now)
        ],
        pharmacy=dc.estimate(r),
        today=now.isoformat(),
        units=intake.UNITS,
        meals=kitchen.eaten(tx, r, now),
        allergies=(p.get("profile") or {}).get("allergies", ""),
        choices=dict(
            devices=infection.DEVICES,
            isolation=infection.ISOLATION,
            infections=list(infection.INFECTIONS),
            diets=kitchen.DIETS,
            food=kitchen.FOOD,
            needs=kitchen.NEEDS,
        ),
    )
    if r.get("summary"):
        data["document"] = document(tx, p, r["summary"])
    elif actor["id"] == r["doctor"]:
        data["orderAlerts"] = alerts.context(tx, p, now)
        data["reporting"] = diseases.hints()
    return data


def pharmacy(tx, actor, book, action, d):
    from backend.wards.admissions import allowed

    allowed(actor["role"] == "Pharmacist")
    if action == "stock-history":
        return listing(tx, "stock-history", integer(d.get("page", -1), 100000, -1))
    return dict(
        staff=actor,
        batches=tx.get("stock-batches", {}),
        queue=tx.get("pharmacy-queue", {}),
        wards={k: v["name"] for k, v in book["wards"].items()},
    )


def chart(tx, r, actor, d, action, now):
    key = "ward-chart-" + r["id"]
    entry = dict(
        id=uid(),
        by=actor["name"],
        actor=actor["id"],
        at=now.isoformat(),
        ward=r["ward"],
    )
    if action == "observe":
        raw = dict(
            d, observed=rx.point(d.get("observed"), now).isoformat(), supersedes=""
        )
        values = {"values": []}
        intake.append(values, [raw], actor, now)
        entry.update(
            kind="Observation",
            **{
                k: values["values"][0][k]
                for k in ("code", "value", "unit", "observed", "flag")
            },
        )
    elif action == "fluid":
        check(d.get("kind") in ("Intake", "Output"), "Choose intake or output.")
        entry.update(
            kind=d["kind"],
            observed=rx.point(d.get("observed"), now).isoformat(),
            value=integer(d.get("value"), 100000),
            unit="mL",
            note=string(d.get("note", ""), 300, True),
        )
    else:
        check(
            d.get("kind") in ("Assessment", "Progress", "Consultant review", "Round"),
            "Choose a note type.",
        )
        entry.update(kind=d["kind"], note=string(d.get("note"), 1800))
    if entry.get("observed"):
        check(
            r["admitted"][:16] <= entry["observed"][:16]
            and entry["observed"] <= now.isoformat(),
            "Check the observation time.",
        )
        r["lastObserved"] = max(r.get("lastObserved", ""), entry["observed"])
    if d.get("amends"):
        previous = tx.get("ward-note-" + ref(d["amends"]))
        check(
            previous
            and previous["stay"] == r["stay"]
            and previous["kind"] == entry["kind"]
            and previous.get("code") == entry.get("code")
            and not tx.get("ward-replaced-" + previous["id"]),
            "Select the most recent matching entry.",
        )
        entry.update(amends=previous["id"], reason=string(d.get("reason"), 300))
        tx.put("ward-replaced-" + previous["id"], {"by": entry["id"]})
        publish(tx, key, previous, dict(previous, replaced=entry["id"]))
    entry["stay"] = r["stay"]
    publish(tx, key, entry, dict(entry))
    tx.put("ward-note-" + entry["id"], entry)
    return dict(entry)


def task(r, actor, d, action, now):
    tasks = r.setdefault("tasks", {})
    if action == "task":
        check(
            d.get("duty") in ("doctor", "nurse") and len(tasks) < 80,
            "Choose a duty pool or resolve outstanding tasks.",
        )
        due = rx.point(d.get("due"), now)
        item = dict(
            id=uid(),
            duty=d["duty"],
            work=string(d.get("work"), 300),
            due=due.isoformat(),
            status="Open",
            by=actor["name"],
        )
        tasks[item["id"]] = item
    else:
        item = tasks.get(ref(d.get("task")))
        check(item, "Task already resolved.")
        if action == "complete-task":
            check(actor["id"] == r[item["duty"]], "Current duty holder required.", 403)
            item["status"] = "Completed"
            tasks.pop(item["id"])
        else:
            item.update(duty="doctor", status="Escalated")
        item["outcome"] = string(d.get("outcome"), 500)
    return dict(item)


def command(tx, book, actor, action, d, now):
    from backend.wards import admissions as ad

    w = directory.ward(tx, d.get("ward"))
    is_pharmacy = action in rx.PHARMACY
    if is_pharmacy:
        ad.allowed(actor["role"] == "Pharmacist")
        r = tx.get("admission-" + ref(d.get("id")))
    else:
        ad.allowed(actor["role"] in directory.CLINICAL)
        r = ad.get(tx, book, actor, w["id"], d.get("id"), now)
    ad.allowed(r and r["ward"] == w["id"] and r.get("stay"))
    check(
        r["revision"] == d.get("version"), "Stay changed. Refresh the ward or pharmacy."
    )
    p = tx.get(record_key(r["patient"]))
    if r["status"] == "Admitted":
        claim = tx.get(ad.claim(tx, r))
        b = w["beds"].get(r["bed"])
        check(
            claim.get("stay") == r["stay"]
            and claim.get("bed") == r["bed"]
            and b
            and b.get("admission") == r["id"],
            "Reconcile the bed claim.",
        )
    else:
        check(r["status"] == "Departed" and action in dc.FINAL_ACTIONS, "Stay closed.")
    if action in dc.ACTIONS:
        event = dc.apply(tx, book, r, p, w, actor, action, d, now)
    else:
        check(
            not r.get("summary") and not r.get("transfer"),
            "Resolve the transfer or revise the discharge first.",
        )
        if not is_pharmacy:
            ad.allowed(
                actor["id"] in (r["doctor"], r["nurse"])
                or (
                    action == "note"
                    and d.get("kind") == "Consultant review"
                    and actor["role"] in CLINICIANS
                )
            )
        if action in rx.CLINICAL + rx.PHARMACY:
            event = rx.apply(tx, r, p, actor, action, d, now)
        elif action in ("observe", "fluid", "note"):
            if d.get("kind") in ("Round", "Consultant review"):
                ad.allowed(actor["role"] in CLINICIANS)
            event = chart(tx, r, actor, d, action, now)
        elif action == "investigate":
            ad.allowed(actor["id"] == r["doctor"])
            check(len(r.get("tests", [])) < 20, "Stay order limit reached.")
            visit = dict(id=r["stay"], facility=book["facility"], ward=w["name"])
            draft = dict(tests=[string(d.get("name"), 120)])
            diagnostics.details(tx, visit, dict(orderDetails=[d]), draft)
            diagnostics.create(tx, visit, p, draft, actor, now)
            r.setdefault("tests", []).extend(visit["orders"])
            event = dict(orders=visit["orders"], tests=draft["tests"])
        elif action == "diet":
            event = kitchen.order(r, actor, d, now)
        elif action in infection.ACTIONS:
            event = infection.apply(tx, book, r, p, actor, action, d, now)
        else:
            event = task(r, actor, d, action, now)
        # A line out or a last meal does not change the plan the doctor reviewed.
        if r.get("stage") == "Discharge planned" and action not in (
            "diet",
            "device-in",
            "device-out",
            "isolate",
            "end-isolation",
        ):
            r["stage"] = "Review plan"
    result = ad.record(tx, r, actor, action, now, event)
    if r["status"] == "Departed":
        if action == "depart":
            tx.put(ad.claim(tx, r), {})
            w["queue"].pop(r["id"])
            publish(tx, "adt-archive-" + w["id"], {"id": r["id"]}, ad.snapshot(r, p))
            directory.save(tx, w, now)
    else:
        w["queue"][r["id"]] = ad.snapshot(r, p)
        directory.save(tx, w, now)
    return result
