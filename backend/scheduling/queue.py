"""One dentist, one chair. All dates and slot minutes use India Standard Time."""

import hashlib
import re
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

IST = ZoneInfo("Asia/Kolkata")


def today():
    return datetime.now(IST)


def phone_number(raw):
    phone = re.sub(r"[ ()-]", "", raw)
    if not re.fullmatch(r"(?:[+]91|91|0)?[6-9][0-9]{9}", phone):
        raise HTTPException(422, "Enter a 10-digit Indian mobile number.")
    return phone[-10:]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID
    version: int = Field(ge=0)
    assignment: str = Field(default="", max_length=32)
    destination: str = Field(default="", max_length=32)
    directoryRevision: int = Field(default=0, ge=0)
    bookingRevision: int = Field(default=0, ge=0)
    reason: str = Field(default="", max_length=200)
    action: Literal[
        "walkin",
        "transfer",
        "recall",
        "book",
        "move",
        "cancel",
        "arrive",
        "priority",
        "escalate",
        "acknowledge",
        "call",
        "start",
        "defer",
        "return",
        "leave",
        "finish",
    ]
    day: date
    target: date | None = None
    id: str = Field(default="", max_length=40)
    name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=24)
    age: int | None = Field(default=None, ge=0, le=125, strict=True)
    registration: dict = Field(default_factory=dict)
    chart: str = Field(default="", max_length=32)
    priority: bool = False
    urgent: bool = False
    time: str = Field(default="", max_length=5)
    duration: Literal[15, 30, 45, 60, 90] = 30
    visit: str = Field(default="Consultation", min_length=1, max_length=60)


def check(ok, message, code=409):
    if not ok:
        raise HTTPException(code, message)


def person(cmd):
    name = " ".join(cmd.name.split())
    check(any(c.isalpha() for c in name), "Enter a patient name.", 422)
    return {"name": name, "phone": phone_number(cmd.phone)}


def empty_day():
    return {"appointments": [], "closed": [], "sequence": 0}


def empty_live():
    return {"active": [], "version": 0}


def day_key(day):
    return "day-" + day.isoformat()


def find(rows, key):
    match = next((row for row in rows if row["id"] == key), None)
    check(match, "This record has changed. Refresh and try again.")
    return match


def minutes(value):
    check(
        re.fullmatch(r"(?:[01][0-9]|2[0-3]):(?:00|15|30|45)", value),
        "Choose a 15-minute slot.",
        422,
    )
    return int(value[:2]) * 60 + int(value[3:])


def schedule(cmd, source, dest, when, now):
    start = minutes(cmd.time)
    check(
        when >= now.date() and when <= now.date() + timedelta(days=365),
        "Choose today or a date within the next year.",
        422,
    )
    check(
        when > now.date() or start > now.hour * 60 + now.minute,
        "Choose a future time.",
        422,
    )
    check(start + cmd.duration <= 1440, "A visit must end on the same day.", 422)
    if cmd.action == "move":
        item = find(source["appointments"], cmd.id)
        check(item["status"] == "Scheduled", "Only scheduled visits can be moved.")
        item["history"].append(
            {
                "day": str(cmd.day),
                "time": item["time"],
                "duration": item["duration"],
                "changed": now.isoformat(),
            }
        )
        source["appointments"].remove(item)
    else:
        item = dict(
            person(cmd), id=uuid4().hex, history=[], visit=cmd.visit, status="Scheduled"
        )
    for other in dest["appointments"]:
        if other["status"] != "Cancelled":
            other_start = minutes(other["time"])
            check(
                start >= other_start + other["duration"]
                or start + cmd.duration <= other_start,
                "The chair is booked at that time. Choose another slot.",
            )
    item.update(time=cmd.time, duration=cmd.duration)
    dest["appointments"].append(item)
    return item


def enqueue(active, current, patient, cmd, now, appointment=None):
    # Two verified charts may share both name and mobile number.
    pid = patient.get("patient") or (cmd.chart if cmd.chart != "new" else "")
    duplicate = any(
        (
            p["patient"] == pid
            if pid and p.get("patient")
            else p["phone"] == patient["phone"]
            and p["name"].casefold() == patient["name"].casefold()
        )
        for p in active
    )
    check(
        not duplicate,
        "This name and number are already in the queue. Check the active visit.",
    )
    current["sequence"] += 1
    item = dict(
        id=uuid4().hex,
        name=patient["name"],
        phone=patient["phone"],
        token=f"A{current['sequence']:02}",
        arrived=now.isoformat(),
        day=str(now.date()),
        priority=cmd.priority,
        status="Waiting",
        appointment=appointment,
        visit=patient.get("visit", "Walk-in"),
    )
    if cmd.action == "walkin" and "outage" in cmd.registration:
        from backend.registration.recovery import slip

        data = cmd.registration["outage"]
        check(isinstance(data, dict), "Invalid downtime slip.", 422)
        _, item["arrived"] = slip(data, now)
        item["enteredAt"] = now.isoformat()
    active.append(item)
    return item


TRANSITIONS = {
    "call": (["Waiting"], "Called"),
    "start": (["Waiting", "Called"], "In consultation"),
    "defer": (["Waiting", "Called"], "Deferred"),
    "return": (["Deferred", "Called", "In consultation"], "Waiting"),
    "leave": (["Waiting", "Called", "Deferred", "In consultation"], "Left"),
    "finish": (["In consultation"], "Completed"),
}


def transition(cmd, live, current, origin, now, actor):
    item = find(live["active"], cmd.id)
    if item["status"] == "In consultation" and cmd.action in ("return", "leave"):
        check(
            actor["role"] in ("Doctor", "Dentist"),
            "Only a clinician can release a visit.",
            403,
        )
    if cmd.action == "escalate":
        check(
            not item.get("urgent") and item["status"] != "In consultation",
            "Already escalated or in care.",
        )
        if item["status"] == "Deferred":
            item["status"] = "Waiting"
        return item
    if item.get("urgent"):
        if cmd.action in ("acknowledge", "start") and not item.get("acknowledged"):
            check(
                actor["role"] in ("Doctor", "Dentist"),
                "Only a clinician can acknowledge.",
                403,
            )
            item.update(acknowledged=now.isoformat(), acknowledgedBy=actor["name"])
            if cmd.action == "acknowledge":
                return item
        if cmd.action in ("priority", "defer", "leave"):
            check(
                actor["role"] in ("Doctor", "Dentist") and item.get("acknowledged"),
                "Clinical acknowledgement and review required.",
                403,
            )
            if cmd.action == "priority" and not cmd.priority:
                item.update(urgent=False, clearedAt=now.isoformat())
    check(cmd.action != "acknowledge", "No pending escalation.")
    if cmd.action == "priority":
        check(item["status"] in ("Waiting", "Deferred"), "Patient already called.")
        item["priority"] = cmd.priority
        return item
    valid, new = TRANSITIONS[cmd.action]
    check(item["status"] in valid, "That action is no longer available.")
    if cmd.action in ("call", "start"):
        check(
            not any(
                p != item and p["status"] in ("Called", "In consultation")
                for p in live["active"]
            ),
            "Finish the current visit first.",
        )
        item["started"] = now.isoformat()
    if cmd.action == "return":
        item.pop("started", None)
    item["status"] = new
    if new in ("Completed", "Left"):
        # Reuse the closing-day write. Only aggregate counts leave the tenant.
        team = current.setdefault("pilotTeam", {}).setdefault(
            item.get("facility", "clinic"), {}
        )
        role = "clinicians" if actor["role"] in ("Doctor", "Dentist") else actor["role"]
        team.setdefault(role, {})[actor["id"]] = True
        for group, name in (("pilotDesk", "Reception"), ("pilotIntake", "intake")):
            contributor = live.get(group, {}).pop(item["id"], None)
            if contributor:
                team.setdefault(name, {})[contributor] = True
        item["ended"] = now.isoformat()
        current["closed"].append(item)
        live["active"].remove(item)
        if item["appointment"]:
            find(origin["appointments"], item["appointment"])["status"] = new
    return item


def execute(get, put, cmd, actor, now, patient=None):
    live = get("live") or empty_live()
    check(
        not live.get("outpatientV2")
        and cmd.action not in ("transfer", "recall")
        and not cmd.assignment,
        "Refresh the outpatient desk.",
    )
    key = str(cmd.request_id)
    fingerprint = hashlib.sha256(
        cmd.model_dump_json(
            exclude={"registration"} if not cmd.registration else set()
        ).encode()
    ).hexdigest()
    previous = get("event-" + key)
    if previous:
        check(
            previous["actor"] == actor["id"] and previous["fingerprint"] == fingerprint,
            "This request ID has already been used.",
        )
        return previous
    check(
        live["version"] == cmd.version,
        "The clinic changed on another screen. Review and retry.",
    )
    if cmd.action in ("book", "walkin"):
        from backend.admin.subscription import check_intake

        check_intake(live, now.date())
    if cmd.action in ("start", "finish"):
        check(
            actor["role"] == "Dentist",
            "Only the dentist can start or finish care.",
            403,
        )
    if cmd.action not in ("book", "move", "cancel"):
        check(now.date() == cmd.day, "Refresh to today's queue.")
    docs = {}

    def load(day):
        name = day_key(day)
        if name not in docs:
            docs[name] = get(name) or empty_day()
        return docs[name]

    source = load(cmd.day)
    if cmd.action in ("book", "move"):
        when = cmd.target or cmd.day
        item = schedule(cmd, source, load(when), when, now)
        if patient:
            item["patient"] = patient
    elif cmd.action in ("cancel", "arrive"):
        appt = find(source["appointments"], cmd.id)
        check(appt["status"] == "Scheduled", "This visit is no longer scheduled.")
        if cmd.action == "cancel":
            appt["status"] = "Cancelled"
            item = appt
        else:
            item = enqueue(live["active"], source, appt, cmd, now, appt["id"])
            if appt.get("patient"):
                item["patient"] = appt["patient"]
            appt["status"] = "Checked in"
    elif cmd.action == "walkin":
        item = enqueue(live["active"], source, person(cmd), cmd, now)
    else:
        original = find(live["active"], cmd.id)
        origin = load(date.fromisoformat(original["day"]))
        if (
            cmd.action == "start"
            and original["status"] == "In consultation"
            and not original.get("patient")
        ):
            item = original  # Resume a pre-migration visit without resetting its start time.
        else:
            item = transition(cmd, live, source, origin, now, actor)
    if cmd.action in ("walkin", "arrive") and actor["role"] == "Reception":
        live.setdefault("pilotDesk", {})[item["id"]] = actor["id"]
    if cmd.action == "escalate" or (cmd.urgent and cmd.action in ("walkin", "arrive")):
        item.update(
            urgent=True,
            priority=True,
            escalatedAt=now.isoformat(),
            escalatedBy=actor["name"],
        )
        item.pop("acknowledged", None)
        item.pop("acknowledgedBy", None)

    from backend.clinical.records import intake_chart, sync_booking

    if cmd.action in ("walkin", "book", "arrive", "start") and not item.get("patient"):
        item["patient"] = intake_chart(get, put, item, cmd, actor, now)
        if cmd.action == "arrive":
            appt["patient"] = item["patient"]
        if cmd.action == "start" and item["appointment"]:
            booked = find(origin["appointments"], item["appointment"])
            booked["patient"] = item["patient"]
            sync_booking(get, put, booked, item["day"])

    if cmd.action in ("book", "move"):
        sync_booking(get, put, item, when)
    elif cmd.action in ("cancel", "arrive"):
        sync_booking(get, put, appt, cmd.day)
    elif cmd.action in ("finish", "leave") and item.get("appointment"):
        sync_booking(
            get, put, find(origin["appointments"], item["appointment"]), item["day"]
        )
    live["version"] += 1
    receipt = dict(
        actor=actor["id"],
        action=cmd.action,
        record=item["id"],
        fingerprint=fingerprint,
        version=live["version"],
        at=now.isoformat(),
        token=item.get("token"),
        patient=item.get("patient"),
    )
    for name, data in docs.items():
        put(name, data)
    put("live", live)
    put("event-" + key, receipt)
    return receipt
