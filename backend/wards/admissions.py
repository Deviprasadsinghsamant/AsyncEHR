"""Admission and transfer commands. A request never occupies a bed."""

from datetime import timedelta

from backend.admin.subscription import check_intake
from backend.auth.permissions import CLINICIANS
from backend.billing import accounts
from backend.clinical.records import (
    check,
    integer,
    record_key,
    ref,
    register,
    string,
    uid,
)
from backend.operations.common import publish
from backend.wards import directory as directory
from backend.wards import infection, kitchen, medicines, occupancy

FINAL = ("Declined", "Withdrawn", "Ended", "Departed")
SETUP = ("create", "pause", "grant", "rate", "add-bed")
BED_ACTIONS = ("block", "unblock", "clean", "reclean")
NOTES = ("orders", "carePlan", "observations", "medications", "alerts")


def allowed(test):
    check(test, "Your assignment does not permit this action.", 403)


def reason(d):
    return string(d.get("reason"), 500)


def handoff(d):
    return {k: string(d.get(k, ""), 500, True) for k in NOTES} | {
        "summary": string(d.get("summary"), 1000)
    }


def match(d, p):
    check(
        d.get("patient") == p["id"]
        and string(d.get("identity"), 6).upper() == p["id"][-6:].upper(),
        "Recheck the patient's identity and chart code.",
    )


def responsible(tx, book, wid, doctor, nurse, now):
    team = directory.team(tx, book, wid, now)
    check(
        team.get(doctor, {}).get("role") in CLINICIANS
        and team.get(nurse, {}).get("role") == "Nurse",
        "Choose a covered clinician and nurse.",
    )
    return team


def bed(w, bid, expected):
    b = w["beds"].get(ref(bid))
    check(
        b and type(expected) is int and b["version"] == expected,
        "Bed changed. Refresh and check availability.",
    )
    return b


def record(tx, r, actor, action, now, details):
    r["revision"] += 1
    r["updated"] = now.isoformat()
    event = dict(
        id=uid(),
        action=action,
        at=now.isoformat(),
        actor=actor["id"],
        by=actor["name"],
        ward=r["ward"],
        revision=r["revision"],
        details=details,
    )
    publish(tx, "adt-history-" + r["id"], {"id": event["id"]}, event)
    tx.put("adt-event-" + event["id"], dict(event, admission=r["id"]))
    if r.get("meds"):
        medicines.sync(tx, r, tx.get(record_key(r["patient"])))
    tx.put("admission-" + r["id"], r)
    return dict(id=r["id"], version=r["revision"], stay=r.get("stay"), ward=r["ward"])


def snapshot(r, patient):
    return dict(
        id=r["id"],
        label=patient["name"],
        suffix=patient["id"][-6:].upper(),
        status=r["status"],
        source=r["source"],
        requested=r["requested"],
        doctor=r["doctor"],
        nurse=r["nurse"],
        hold=r.get("hold"),
        bed=r.get("bed"),
        revision=r["revision"],
        transfer=(r.get("transfer") or {}).get("ward"),
        handover=(r.get("offer") or {}).get("to"),
        stage=r.get("stage"),
        tasks=len(r.get("tasks", {})),
        due=min(
            [t["due"] for t in r.get("tasks", {}).values()]
            + [
                s["due"]
                for m in r.get("meds", {}).values()
                if m["state"] == "Dispensed"
                for s in m["doses"]
                if s["status"] == "Scheduled"
            ],
            default=None,
        ),
        isolation=(r.get("isolation") or {}).get("kind"),
        devices=infection.brief(r),
        diet=r.get("diet"),
        review=bool(r.get("correction")),
        escalated=bool((r.get("offer") or {}).get("escalated")),
    )


def claim(tx, r):
    key = "admission-claim-" + r["patient"]
    check(
        tx.get(key, {}).get("id") == r["id"],
        "Patient claim changed. Reconcile the admission.",
    )
    return key


def request(tx, book, w, actor, d, now):
    check_intake(tx.get("live"), now.date())
    check(not book["paused"], "New admissions are paused.")
    allowed(actor["role"] == "Reception" or actor["role"] in CLINICIANS)
    source = d.get("source")
    check(
        source in ("Outpatient", "Emergency", "External referral", "Direct"),
        "Choose the referral source.",
        422,
    )
    if d.get("new"):
        allowed(actor["role"] == "Reception" and source != "Outpatient")
        p = register(tx, d, actor, now)
    else:
        p = tx.get(record_key(d.get("patient")))
        check(p, "Patient unavailable.", 404)
        match(d, p)
    pid = p["id"]
    check(
        not tx.get("admission-claim-" + pid),
        "This patient already has an open admission or request.",
    )
    encounter = None
    if source == "Outpatient":
        encounter = tx.get("encounter-" + ref(d.get("encounter")))
        check(
            encounter
            and encounter["facility"] == book["facility"]
            and encounter["patient"] == pid
            and encounter.get("signed"),
            "Select a signed outpatient visit for this patient.",
        )
        allowed(actor["role"] == "Reception" or encounter["owner"] == actor["id"])
    doctor = ref(d.get("doctor"))
    nurse = ref(d.get("nurse"))
    responsible(tx, book, w["id"], doctor, nurse, now)
    check(
        any(b["kind"] == d.get("kind") for b in w["beds"].values()),
        "Unknown bed type for this ward.",
    )
    r = dict(
        id=uid(),
        patient=pid,
        requested=now.isoformat(),
        requestedBy=actor["id"],
        source=source,
        reference=string(
            d.get("reference", ""),
            120,
            source not in ("External referral", "Emergency"),
        ),
        encounter=(encounter or {}).get("id"),
        doctor=doctor,
        nurse=nurse,
        ward=w["id"],
        status="Requested",
        revision=0,
        reason=reason(d),
        pending=string(d.get("pending", ""), 500, True),
        kind=string(d.get("kind"), 40),
        movements=[],
        closedAmount=0,
    )
    tx.put("admission-claim-" + pid, dict(id=r["id"], facility=book["facility"]))
    return r, p


def get(tx, book, actor, wid, key, now):
    allowed(directory.access(tx, book, actor, wid, now))
    r = tx.get("admission-" + ref(key))
    allowed(r and wid in (r["ward"], (r.get("transfer") or {}).get("ward")))
    return r


def drop_hold(tx, w, r, actor, now, why):
    hold = r.pop("hold", None)
    if not hold:
        return
    b = w["beds"][hold["bed"]]
    if (
        b["state"] == "Held"
        and b["admission"] == r["id"]
        and b["version"] == hold["version"]
    ):
        occupancy.change(tx, w, b, now, actor, "Available", why)
    else:
        check(hold["expires"] <= now.isoformat(), "Hold changed. Refresh the ward.")


def handle_bed(tx, w, actor, action, d, now):
    allowed(actor["role"] in (*CLINICIANS, "Nurse"))
    b = bed(w, d.get("bed"), d.get("bedVersion"))
    if action == "reclean":
        # Housekeeping said it was clean, and the nurse found that it is not.
        check(
            b["state"] == "Cleaning" and b.get("cleaned"),
            "Check bed status before continuing.",
        )
        b.pop("cleaned")
        b["again"] = reason(d)
        directory.save(tx, w, now)
        return {"id": b["id"], "version": b["version"]}
    old, new = {
        "block": ("Available", "Blocked"),
        "unblock": ("Blocked", "Available"),
        "clean": ("Cleaning", "Available"),
    }[action]
    check(occupancy.state(b, now) == old, "Check bed status before continuing.")
    occupancy.change(
        tx,
        w,
        b,
        now,
        actor,
        new,
        reason(d) if action != "clean" else "Cleaning confirmed",
    )
    directory.save(tx, w, now)
    return {"id": b["id"], "version": b["version"]}


def assign(tx, book, w, r, p, actor, action, d, now, details):
    incoming = r.get("transfer")
    team = incoming or r
    allowed(w["id"] == team["ward"] and actor["id"] in (team["doctor"], team["nurse"]))
    check(team["status"] == "Accepted", "Awaiting clinician acceptance.")
    if action == "release":
        check(r.get("hold"), "No active hold.")
        details["reason"] = reason(d)
        drop_hold(tx, w, r, actor, now, details["reason"])
        return
    responsible(tx, book, w["id"], team["doctor"], team["nurse"], now)
    b = bed(w, d.get("bed"), d.get("bedVersion"))
    check(
        b["kind"] == team["kind"],
        "This bed does not match the requested resource type.",
    )
    details["bed"] = b["name"]
    if action == "hold":
        check(
            not r.get("hold") or r["hold"]["expires"] <= now.isoformat(),
            "Cancel the current hold first.",
        )
        check(occupancy.state(b, now) == "Available", "Bed is no longer available.")
        until = (now + timedelta(minutes=integer(d.get("minutes"), 120))).isoformat()
        occupancy.change(
            tx,
            w,
            b,
            now,
            actor,
            "Held",
            owner=actor["id"],
            expires=until,
            admission=r["id"],
        )
        details["expires"] = until
        r["hold"] = dict(
            bed=b["id"], version=b["version"], expires=until, owner=actor["id"]
        )
        return
    check(
        (action == "move") == bool(incoming),
        "Check whether this is an admission or transfer.",
    )
    match(d, p)
    hold = r.get("hold") or {}
    check(
        occupancy.state(b, now) == "Held"
        and b["admission"] == r["id"]
        and hold.get("bed") == b["id"]
        and hold["version"] == b["version"],
        "Place or renew the matching bed hold first.",
    )
    details["suitability"] = string(d.get("suitability"), 240)
    details["handover"] = handoff(d)
    if incoming:
        source = directory.ward(tx, r["ward"])
        check(
            d.get("sourceVersion") == incoming["sourceVersion"],
            "Review the sending bed again.",
        )
        old = bed(source, r["bed"], incoming["sourceVersion"])
        check(
            old.get("admission") == r["id"] and old["state"] == "Occupied",
            "Source bed no longer belongs to this stay.",
        )
        medicines.transfer(tx, r, w["id"], actor, now)
        occupancy.end(tx, r, source, old, now)
        infection.leave(tx, r, now)
        reason_ = infection.cleaning(r, "Transferred")
        occupancy.change(tx, source, old, now, actor, "Cleaning", reason_)
        source["queue"].pop(r["id"])
        directory.save(tx, source, now)
        details.update(fromWard=source["name"], fromBed=old["name"], transfer=incoming)
        r.update(
            doctor=incoming["doctor"], nurse=incoming["nurse"], kind=incoming["kind"]
        )
        r.pop("transfer")
    else:
        check(
            not tx.get("occupant-patient-" + p["id"])
            and not tx.get("unit-lock-theatre-patient-" + p["id"]),
            "Finish the active outpatient visit first.",
        )
        site = book["facility"]
        a = accounts.account(tx, site, p["id"])
        r.update(
            status="Admitted",
            stay=uid(),
            admitted=now.isoformat(),
            account="account-" + site + "-" + p["id"],
        )
        check(not a.get("inpatientStay"), "Check the existing inpatient account link.")
        a["inpatientStay"] = r["stay"]
        accounts.save(tx, a, p, now)
        tx.put(
            "stay-" + r["stay"],
            {"id": r["id"], "patient": p["id"], "account": r["account"]},
        )
    r.pop("hold")
    r["handover"] = details["handover"]
    occupancy.change(tx, w, b, now, actor, "Occupied", admission=r["id"])
    occupancy.start(r, w, b, now)
    details.update(
        movement=dict(r["movements"][-1]), doctor=r["doctor"], nurse=r["nurse"]
    )
    tx.put(
        claim(tx, r),
        dict(
            id=r["id"],
            stay=r["stay"],
            ward=w["id"],
            bed=b["id"],
            facility=book["facility"],
        ),
    )


def shift(tx, book, w, r, actor, action, d, now, details):
    check(
        r["status"] == "Admitted" and not r.get("transfer"),
        "Complete the pending movement first.",
    )
    team = directory.team(tx, book, w["id"], now)
    offer = r.get("offer")
    guards = r.get("unitCases", {})
    check(
        "theatre" not in guards.values(),
        "Complete theatre recovery before changing the ward team.",
    )
    if action in ("offer", "escalate"):
        escalation = action == "escalate"
        role = d.get("role")
        check(role in ("doctor", "nurse"), "Choose the duty to hand over.", 422)
        allowed(actor["id"] == r[role] or escalation and actor["role"] in CLINICIANS)
        check(
            not offer or escalation and offer["role"] == role,
            "A handover is already pending.",
        )
        target = ref(d.get("to"))
        check(
            target != r[role]
            and team.get(target, {}).get("role")
            in (CLINICIANS if role == "doctor" else ("Nurse",)),
            "Choose another covered team member.",
        )
        if guards and role == "doctor":
            check(
                team[target]["role"] == "Doctor",
                "An active specialist episode requires a doctor.",
            )
        r["offer"] = dict(
            role=role,
            sender=r[role],
            to=target,
            by=actor["id"],
            at=now.isoformat(),
            escalated=escalation,
            reason=reason(d) if escalation else "",
            notes=handoff(d),
        )
        details.update(r["offer"])
    else:
        check(offer and r[offer["role"]] == offer["sender"], "No pending handover.")
        allowed(actor["id"] == offer["to"])
        details.update(offer)
        if action == "receive-shift":
            r[offer["role"]] = actor["id"]
            r["handover"] = offer["notes"]
        else:
            details["declined"] = reason(d)
        r.pop("offer")


def amend(tx, r, actor, action, d, now):
    allowed(actor["role"] in directory.CLINICAL)
    pending = r.get("correction")
    if action == "correct":
        event = tx.get("adt-event-" + ref(d.get("event")))
        check(
            event and event["admission"] == r["id"] and not pending,
            "Choose an event with no pending correction.",
        )
        r["correction"] = dict(
            event=event["id"],
            revision=event["revision"],
            proposer=actor["id"],
            reason=reason(d),
            correction=string(d.get("correction"), 1000),
        )
        return dict(r["correction"])
    allowed(
        pending and pending["proposer"] != actor["id"] and actor["role"] in CLINICIANS
    )
    change = r.pop("correction")
    change["review"] = reason(d)
    if action == "approve-correction":
        r["lastCorrection"] = dict(change, reviewer=actor["id"], at=now.isoformat())
    return change


def command(tx, book, actor, action, d, now):
    if action in SETUP:
        return directory.configure(tx, book, actor, action, d, now)
    wid = ref(d.get("ward"))
    allowed(directory.access(tx, book, actor, wid, now))
    w = directory.ward(tx, wid)
    if action in BED_ACTIONS:
        return handle_bed(tx, w, actor, action, d, now)
    if action == "meals":
        allowed(actor["role"] in directory.CLINICAL)
        return kitchen.serve(tx, w, actor, d, now)
    details = {}
    if action == "request":
        r, p = request(tx, book, w, actor, d, now)
        details.update(
            doctor=r["doctor"],
            nurse=r["nurse"],
            reason=r["reason"],
            pending=r["pending"],
        )
    else:
        r = get(tx, book, actor, wid, d.get("id"), now)
        check(
            type(d.get("version")) is int and r["revision"] == d["version"],
            "Admission changed. Refresh before acting.",
        )
        p = tx.get(record_key(r["patient"]))
        if action in ("correct", "approve-correction", "reject-correction"):
            allowed(wid == r["ward"])
            details = amend(tx, r, actor, action, d, now)
            result = record(tx, r, actor, action, now, details)
            if r["status"] not in FINAL:
                w["queue"][r["id"]]["revision"] = r["revision"]
                w["queue"][r["id"]]["review"] = bool(r.get("correction"))
                directory.save(tx, w, now)
            return result
        check(p and r["status"] not in FINAL, "Admission closed.")
        current = tx.get(claim(tx, r))
        if r.get("stay"):
            check(
                all(current.get(k) == r.get(k) for k in ("ward", "bed", "stay")),
                "Patient claim differs from current bed.",
            )
        tr = r.get("transfer")
        sender = wid == r["ward"]
        receiver = tr or r
        check(
            not r.get("summary")
            or action in ("offer", "escalate", "receive-shift", "decline-shift")
            and (d.get("role") or (r.get("offer") or {}).get("role")) == "nurse",
            "Revise the signed discharge before changing care.",
        )
        if action in ("transfer", "receive-shift") and r.get("plan"):
            r["stage"] = "Review plan"
        if action in ("accept", "decline"):
            allowed(actor["id"] == receiver["doctor"] and wid == receiver["ward"])
            check(receiver["status"] == "Requested", "Request already processed.")
            if action == "accept":
                responsible(tx, book, wid, receiver["doctor"], receiver["nurse"], now)
                receiver.update(
                    status="Accepted", acceptedBy=actor["id"], accepted=now.isoformat()
                )
            else:
                details["reason"] = reason(d)
                if tr:
                    r.pop("transfer")
                else:
                    r["status"] = "Declined"
        elif action == "withdraw":
            allowed(
                sender
                and actor["id"] in (r["requestedBy"], r["doctor"])
                and r["status"] in ("Requested", "Accepted")
            )
            details["reason"] = reason(d)
            drop_hold(tx, w, r, actor, now, details["reason"])
            r["status"] = "Withdrawn"
        elif action in ("hold", "release", "admit", "move"):
            assign(tx, book, w, r, p, actor, action, d, now, details)
        elif action == "transfer":
            check(
                not r.get("unitCases"),
                "Finish linked specialist or theatre work before moving the patient.",
            )
            allowed(sender and actor["id"] in (r["doctor"], r["nurse"]))
            check(
                r["status"] == "Admitted" and not tr and not r.get("offer"),
                "Resolve existing handovers first.",
            )
            if r.get("meds"):
                details["reconciliation"] = string(d.get("reconciliation"), 500)
            target = ref(d.get("target"))
            check(target in book["wards"] and target != wid, "Select another ward.")
            check(
                any(
                    b["kind"] == d.get("kind")
                    for b in directory.ward(tx, target)["beds"].values()
                ),
                "Unknown bed type for the receiving ward.",
            )
            old = bed(w, r["bed"], d.get("sourceVersion"))
            check(
                old.get("admission") == r["id"] and old["state"] == "Occupied",
                "Check the current bed.",
            )
            doctor, nurse = ref(d.get("doctor")), ref(d.get("nurse"))
            responsible(tx, book, target, doctor, nurse, now)
            r["transfer"] = dict(
                ward=target,
                status="Requested",
                doctor=doctor,
                nurse=nurse,
                sourceVersion=old["version"],
                kind=string(d.get("kind"), 40),
                reason=reason(d),
                notes=handoff(d),
                fromWard=w["name"],
                fromBed=old["name"],
            )
            r["transfer"]["reconciliation"] = details.get("reconciliation", "")
            details.update(r["transfer"])
        elif action == "cancel-transfer":
            allowed(tr and sender and actor["id"] in (r["doctor"], r["nurse"]))
            details["reason"] = reason(d)
            drop_hold(
                tx, directory.ward(tx, tr["ward"]), r, actor, now, details["reason"]
            )
            r.pop("transfer")
        elif action in ("offer", "escalate", "receive-shift", "decline-shift"):
            shift(tx, book, w, r, actor, action, d, now, details)
        else:
            check(False, "Unknown admission action.", 422)
        if tr and not r.get("transfer") and tr["ward"] != r["ward"]:
            other = directory.ward(tx, tr["ward"])
            other["queue"].pop(r["id"], None)
            directory.save(tx, other, now)
    result = record(tx, r, actor, action, now, details)
    here = directory.ward(tx, r["ward"])
    if r["status"] in FINAL:
        tx.put(claim(tx, r), {})
        here["queue"].pop(r["id"], None)
        publish(tx, "adt-archive-" + here["id"], {"id": r["id"]}, snapshot(r, p))
    else:
        here["queue"][r["id"]] = snapshot(r, p)
        check(len(here["queue"]) <= 160, "Ward request queue full.")
        if r.get("transfer"):
            incoming = directory.ward(tx, r["transfer"]["ward"])
            incoming["queue"][r["id"]] = dict(
                snapshot(r, p),
                status="Transfer " + r["transfer"]["status"].lower(),
                doctor=r["transfer"]["doctor"],
                nurse=r["transfer"]["nurse"],
                bed=None,
            )
            check(len(incoming["queue"]) <= 160, "Receiving queue full.")
            directory.save(tx, incoming, now)
    directory.save(tx, here, now)
    return result
