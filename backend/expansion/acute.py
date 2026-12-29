"""Isolated acute pathway and shared calendar reservations."""

from datetime import timedelta

from backend.clinical.records import check, integer, ref, register
from backend.expansion.common import (
    D,
    N,
    R,
    field,
    guard,
    identify,
    lock,
    option,
    patient,
    require,
    staff,
    stay,
)
from backend.facilities.bootstrap import practitioner_id, stable
from backend.infrastructure.tenants import clinic, default_id
from backend.scheduling.calendar import claims
from backend.wards import admissions, directory
from backend.wards.medicines import point


def future(d, now):
    due = point(d.get("due"), now)
    check(due > now, "Choose a future reassessment time.")
    return due.isoformat()


def emergency(tx, c, a, d, u, now, config):
    if a == "create":
        c.update(
            status="Arrived",
            title="ED-" + c["id"][-10:].upper(),
            arrived=now.isoformat(),
            arrival=field(d, "arrival", 120),
        )
        return
    if a in ("link", "register"):
        check(not c.get("patient"), "Identity already resolved.")
        if a == "register":
            require(u["role"] == R)
            p = register(tx, d, u, now)
        else:
            p = patient(tx, d)
        lock(tx, "emergency-" + p["id"], c)
        c.update(patient=p["id"], label=p["name"], verified=field(d, "verified"))
        return
    if a == "unidentified-exit":
        check(not c.get("patient"), "Chart already linked.")
        c.update(
            status="Closed",
            departed=now.isoformat(),
            disposition=option(
                d, "departure", ("Left unidentified", "Transferred unidentified")
            ),
            reference=field(d, "reference"),
            reason=field(d, "reason"),
        )
        return
    if a in ("triage", "reassess"):
        c.update(
            triage=field(d, "triage", 60),
            assessment=field(d, "assessment"),
            due=future(d, now),
            observed=now.isoformat(),
        )
        if a == "triage":
            c.update(
                status="In care",
                owner=staff(tx, config, "emergency", d.get("owner"), D),
            )
    elif a == "handover":
        c.update(
            handoff=field(d, "handoff"),
            receiving=staff(tx, config, "emergency", d.get("receiving"), N),
            status="Handover",
        )
    elif a == "accept":
        require(u["id"] == c["receiving"])
        c.update(status="In care", nurse=u["id"], accepted=now.isoformat())
        c.pop("receiving")
    elif a == "cancel-handover":
        c.update(status="In care", reason=field(d, "reason"))
        c.pop("receiving")
    else:
        require(u["id"] == c["owner"])
        identify(c, d)
        if a == "admit":
            w = ref(d.get("ward"))
            result = admissions.command(
                tx,
                tx.get(directory.KEY),
                u,
                "request",
                dict(
                    source="Emergency",
                    patient=c["patient"],
                    identity=d["identity"],
                    reference=c["title"],
                    ward=w,
                    doctor=u["id"],
                    nurse=d.get("nurse"),
                    kind=field(d, "kind", 40),
                    reason=field(d, "reason"),
                    pending=c["assessment"],
                ),
                now,
            )
            c.update(status="Awaiting admission", admission=result["id"], ward=w)
            return
        if a == "reconcile":
            row = tx.get("admission-" + c["admission"])
            check(
                row
                and row["patient"] == c["patient"]
                and row["status"] in ("Admitted", "Departed", "Declined", "Withdrawn"),
                "Wait for an admission decision and allocation.",
            )
            if not row.get("stay"):
                c["status"] = "In care"
                return
            c.update(disposition="Admitted", stay=row["stay"])
        else:
            c.update(
                disposition=option(
                    d, "disposition", ("Home", "Onward transfer", "Left", "Death")
                ),
                instructions=field(d, "instructions"),
            )
        lock(tx, "emergency-" + c["patient"], c, True)
        c.update(status="Closed", departed=now.isoformat())


def schedule(tx, c, d, now, config):
    start = point(d.get("start"), now)
    duration = integer(d.get("duration"), 600, 15)
    check(
        start >= now.replace(second=0, microsecond=0)
        and not (
            start.minute % 15 or start.second or start.microsecond or duration % 15
        ),
        "Use a current or future 15-minute slot and duration.",
    )
    end = start + timedelta(minutes=duration + 15)
    check(
        start.date() == (end - timedelta(seconds=1)).date(),
        "Include 15 minutes for cleanup within the same day.",
    )
    room = option(d, "room", ("Theatre 1", "Theatre 2"))
    team = staff(tx, config, "theatre", d.get("nurse"), N)
    tenant = clinic.get() or default_id()
    appt = dict(
        id=c["id"],
        patient=c["patient"],
        assignment=c["id"],
        room=stable(tenant, room),
        practitioner=practitioner_id(tenant, c["owner"]),
        equipment=[stable(tenant, "theatre-nurse-" + team)],
        time=start.strftime("%H:%M"),
        duration=duration,
        cleanup=15,
    )
    claims(tx, appt, str(start.date()))
    c.update(
        booking=appt,
        room=room,
        nurse=team,
        start=start.isoformat(),
        until=end.isoformat(),
        duration=duration,
        status="Booked",
    )


def theatre(tx, c, a, d, u, now, config):
    if a == "create":
        c.update(
            owner=u["id"], title=field(d, "procedure", 120), site=field(d, "site", 100)
        )
        schedule(tx, c, d, now, config)
        return
    require(u["id"] in (c["owner"], c["nurse"]))
    if a in ("move", "cancel"):
        claims(tx, c["booking"], c["start"][:10], True)
        c["reason"] = field(d, "reason")
        if a == "move":
            schedule(tx, c, d, now, config)
        else:
            c["status"] = "Cancelled"
    elif a == "prepare":
        identify(c, d)
        check(
            c["start"][:10] == str(now.date()) and now.isoformat() < c["until"],
            "Rebook outside the scheduled day or after the reserved window.",
        )
        lock(tx, "theatre-patient-" + c["patient"], c)
        claim = tx.get("admission-claim-" + c["patient"], {})
        if claim.get("stay"):
            r = stay(tx, c, u, now)
            check(
                r["doctor"] == c["owner"],
                "Book the assigned doctor for this inpatient.",
            )
            guard(tx, r, c)
            c["ward"] = r["ward"]
        c.update(
            status="Ready",
            verification=field(d, "verification"),
            consent=field(d, "consent"),
        )
    elif a == "start":
        identify(c, d)
        check(
            c["start"] <= now.isoformat() < c["until"], "Outside this room reservation."
        )
        check(
            not tx.get("occupant-providerId-" + u["id"])
            and not tx.get("occupant-patient-" + c["patient"]),
            "Visit in progress.",
        )
        if c.get("stay"):
            stay(tx, c, u, now)
        for key in (c["room"], c["nurse"], c["owner"]):
            lock(tx, "theatre-" + key, c)
        c.update(
            status="Operating", timeOut=field(d, "timeOut"), started=now.isoformat()
        )
    elif a == "finish":
        lock(tx, "theatre-" + c["owner"], c, True)
        c.update(
            status="Recovery",
            operativeNote=field(d, "operativeNote", 1500),
            recovery=field(d, "recovery"),
        )
    elif a in ("recover", "abort"):
        if c.get("stay"):
            guard(tx, stay(tx, c, u, now), c, True)
        lock(tx, "theatre-patient-" + c["patient"], c, True)
        if a == "abort":
            claims(tx, c["booking"], c["start"][:10], True)
            c.update(reason=field(d, "reason"), status="Cancelled")
        else:
            lock(tx, "theatre-" + c["nurse"], c, True)
            c.update(status="Cleaning", handoff=field(d, "handoff"))
    else:
        lock(tx, "theatre-" + c["room"], c, True)
        c.update(status="Closed", cleaning=field(d, "cleaning"))
