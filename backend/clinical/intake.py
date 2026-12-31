"""Lane-scoped nursing tasks and append-only measurements in original units."""

from datetime import datetime
from math import isfinite
from uuid import uuid4

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import check, ref, rows, string
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.scheduling.queue import find
from backend.scheduling.roster import roster

UNITS = {
    "Temperature": ["°C", "°F"],
    "Pulse": ["beats/min"],
    "Respiratory rate": ["breaths/min"],
    "Systolic BP": ["mmHg"],
    "Diastolic BP": ["mmHg"],
    "Oxygen saturation": ["%"],
    "Height": ["cm", "m"],
    "Weight": ["kg", "g"],
    "Pain": ["0–10"],
}


def duties(tx, actor, now):
    plan = tx.get(DIRECTORY_KEY, {})
    check(plan.get("outpatientV2"), "Enable outpatient care first.")
    if actor["role"] in CLINICIANS:
        return roster(tx, now.date(), actor)
    check(actor["role"] == "Nurse", "Clinical intake access required.", 403)
    coverage = plan.get("nurses", {}).get(actor["id"], {})
    if coverage.get("through", "") < str(now.date()):
        return {}
    return {
        uid: l
        for uid, l in roster(tx, now.date(), {"role": "Reception"}).items()
        if uid in coverage["lanes"] and l["state"] == "Active"
    }


def header(p):
    return {k: p.get(k) for k in ("id", "name", "dob", "age", "ageAt")} | {
        "mobileEnding": p["phone"][-4:]
    }


def context(tx, actor, uid, now):
    ticket = tx.get("ticket-" + ref(uid))
    check(
        ticket and ticket["status"] in ("Intake", "Waiting", "In consultation"),
        "Intake unavailable.",
        403,
    )
    lane = duties(tx, actor, now).get(ticket["assignment"])
    check(lane and lane["state"] == "Active", "No current coverage for this duty.", 403)
    head = tx.get("lane-" + lane["id"])
    item = find(head["active"], uid)
    check(item["patient"] == ticket["patient"], "Patient changed.")
    check(not tx.get("encounter-" + uid, {}).get("signed"), "Visit already signed.")
    data = tx.get(
        "intake-" + uid,
        dict(revision=0, values=[], patient=item["patient"], ticket=uid),
    )
    check(data["patient"] == item["patient"], "Intake mismatch.")
    return lane, head, item, data


def append(data, values, actor, now):
    for raw in rows(values, 30):
        code = raw.get("code")
        check(isinstance(code, str) and code in UNITS, "Unknown measurement.", 422)
        reason = string(raw.get("skipped", ""), 300, True)
        unit = raw.get("unit")
        value = raw.get("value")
        if reason:
            check(value is None, "A skipped measurement cannot have a value.", 422)
            unit = None
        else:
            check(
                unit in UNITS[code]
                and type(value) in (int, float)
                and isfinite(value)
                and abs(value) <= 1000000,
                "Enter a value and matching unit.",
                422,
            )
            check(
                not (code == "Pain" and not 0 <= value <= 10)
                and not (code == "Oxygen saturation" and not 0 <= value <= 100),
                "Check the scale.",
                422,
            )
            check(
                code in ("Pain", "Temperature") or value >= 0,
                "Check the sign of this measurement.",
                422,
            )
        try:
            observed = datetime.fromisoformat(
                string(raw.get("observed", now.isoformat()), 40)
            )
        except ValueError:
            check(False, "Check the observation timestamp.", 422)
        check(
            observed.tzinfo and observed <= now,
            "Record a past or current measurement with a time zone.",
            422,
        )
        prior = raw.get("supersedes")
        correction = ""
        if prior:
            old = find(data["values"], ref(prior))
            check(
                old["code"] == code
                and not any(x["supersedes"] == prior for x in data["values"]),
                "Correct the latest matching observation.",
            )
            correction = string(raw.get("correction"), 300)
        flag = raw.get("flag") is True
        record = dict(
            id=uuid4().hex,
            code=code,
            unit=unit,
            value=value,
            observed=observed.isoformat(),
            at=now.isoformat(),
            actor=actor["id"],
            author=actor["name"],
            flag=flag,
            skipped=reason,
            supersedes=prior,
            correction=correction,
            method=string(raw.get("method", ""), 80, True),
            site=string(raw.get("site", ""), 80, True),
        )
        data["values"].append(record)
        if flag:
            data.setdefault("pending", []).append(record["id"])
    check(len(data["values"]) <= 180, "Observation limit reached. Review this intake.")


def update(tx, actor, uid, d, now):
    from backend.scheduling.lanes import write_lane

    lane, head, item, data = context(tx, actor, uid, now)
    check(not tx.get(DIRECTORY_KEY).get("pausedCare"), "Outpatient changes paused.")
    check(
        d.get("patient") == item["patient"]
        and data["revision"] == d.get("revision")
        and d.get("ticketRevision") == item["revision"],
        "Patient or intake changed. Reopen and verify.",
    )
    action = d.get("action")
    check(
        action in ("record", "ready", "escalate", "acknowledge", "bypass"),
        "Unknown intake action.",
        422,
    )
    if action == "acknowledge":
        check(
            actor["id"] == lane["providerId"]
            and (data.get("pending") or data.get("escalation")),
            "Assigned clinician required.",
            403,
        )
        acknowledge(tx, item, actor, now, data)
        item.update(acknowledged=now.isoformat(), acknowledgedBy=actor["name"])
    else:
        values = d.get("values", [])
        check(
            action != "record" or values, "Enter a measurement or skipped reason.", 422
        )
        append(data, values, actor, now)
        if action in ("ready", "bypass"):
            check(item["status"] == "Intake", "This intake is already complete.")
            if action == "bypass":
                check(
                    actor["id"] == lane["providerId"],
                    "Assigned clinician required.",
                    403,
                )
                data["bypass"] = string(d.get("reason"), 300)
            else:
                check(
                    data["values"], "Record a measurement or a reason for skipping it."
                )
            data.update(readyAt=now.isoformat(), readyBy=actor["id"])
            head.setdefault("pilotIntake", {})[item["id"]] = actor["id"]
            item.update(status="Waiting", eligible=now.isoformat())
        if action == "escalate" or any(r.get("flag") for r in values):
            data["escalation"] = dict(at=now.isoformat(), by=actor["id"])
            item.update(
                urgent=True,
                priority=True,
                escalatedAt=now.isoformat(),
                escalatedBy=actor["name"],
            )
            item.pop("acknowledged", None)
            item.pop("acknowledgedBy", None)
            notify(tx, "staff-" + lane["providerId"], "incoming", now)
        data["revision"] += 1
    item["revision"] += 1
    tx.put("intake-" + uid, data)
    tx.put("ticket-" + uid, item)
    write_lane(tx, lane, head)
    return {"revision": data["revision"]}


def acknowledge(tx, item, actor, now, data=None):
    key = "intake-" + item["id"]
    data = data or tx.get(key, {})
    if data.get("pending") or data.get("escalation"):
        data.setdefault("acknowledgements", []).append(
            dict(
                actor=actor["id"],
                at=now.isoformat(),
                observations=data.get("pending", []),
                escalation=data.pop("escalation", None),
            )
        )
        data["pending"] = []
        data["revision"] += 1
        tx.put(key, data)
