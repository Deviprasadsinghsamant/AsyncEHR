"""Named service reservations. Calendar, locks, chart and receipt share one commit."""

from uuid import uuid4

from backend.auth.jobs import covers
from backend.clinical.records import intake_chart, string, sync_booking
from backend.facilities.directory import DIRECTORY_KEY
from backend.scheduling.queue import check, day_key, empty_day, find, minutes, person
from backend.scheduling.roster import fits, resolve, roster, snapshot


def claims(tx, appt, day, release=False):
    if not appt.get("assignment"):
        return
    keys = [
        f"capacity-{day}-{field}-{appt[field]}"
        for field in ("practitioner", "room", "patient")
    ]
    keys.extend(f"capacity-{day}-room-{uid}" for uid in appt.get("equipment", []))
    tx.prefetch(keys)
    start = minutes(appt["time"])
    for key in keys:
        cells = tx.get(key, {})
        for t in range(
            start - appt.get("setup", 0),
            start + appt["duration"] + appt.get("cleanup", 0),
            15,
        ):
            cell = str(t // 15)
            if release:
                check(
                    cells.get(cell) == appt["id"],
                    "Reservation mismatch. Review the calendar.",
                )
                del cells[cell]
            else:
                check(
                    cell not in cells, "That doctor, room or patient is already booked."
                )
                cells[cell] = appt["id"]
        tx.put(key, cells)
    index = "commitments-" + appt["assignment"]
    pending = tx.get(index, {})
    if release:
        pending.pop(appt["id"], None)
    else:
        pending[appt["id"]] = str(day)
    tx.put(index, pending)


def overlap(a, start, length):
    other = minutes(a["time"])
    return (
        a["status"] != "Cancelled"
        and other - a.get("setup", 0) < start + length
        and start < other + a["duration"] + a.get("cleanup", 0)
    )


def available(record, lane, start, pid):
    return not any(
        overlap(
            a, start - lane["setup"], lane["duration"] + lane["setup"] + lane["cleanup"]
        )
        and (
            not a.get("assignment")
            or set(lane["equipment"]).intersection(a.get("equipment", []))
            or a["room"] == lane["room"]
            or a["providerId"] == lane["providerId"]
            or (pid and a.get("patient") == pid)
        )
        for a in record["appointments"]
    )


def next_times(record, lanes, day, now):
    """First open grid cell for each doctor, computed from one calendar read."""
    for lane in lanes.values():
        if lane["state"] != "Active":
            continue
        start = minutes(lane["opens"]) + lane["setup"]
        stop = minutes(lane["closes"]) - lane["duration"] - lane["cleanup"]
        for t in range(start, stop + 1, 15):
            if day < now.date() or (
                day == now.date() and t <= now.hour * 60 + now.minute
            ):
                continue
            if available(record, lane, t, None):
                lane["nextTime"] = f"{t // 60:02}:{t % 60:02}"
                break


def existing(tx, cmd, actor):
    record = tx.get(day_key(cmd.day), empty_day())
    a = find(record["appointments"], cmd.id)
    check(
        (actor["role"] == "Reception" and covers(actor, a.get("facility", "")))
        or a.get("providerId") == actor["id"],
        "Appointment unavailable.",
        403,
    )
    check(
        a["status"] == "Scheduled" and a.get("revision", 0) == cmd.bookingRevision,
        "Appointment changed. Reload the calendar.",
    )
    a["revision"] = cmd.bookingRevision + 1
    tx.put(day_key(cmd.day), record)
    return record, a


def schedule(tx, cmd, actor, now, patient=None):
    from backend.scheduling.availability import date_for

    day = cmd.target or cmd.day
    if cmd.action == "book":
        a = dict(
            person(cmd),
            id=uuid4().hex,
            status="Scheduled",
            revision=1,
            history=[],
            visit=cmd.visit,
        )
        a["patient"] = patient or intake_chart(tx.get, tx.put, a, cmd, actor, now)
    else:
        source, a = existing(tx, cmd, actor)
        claims(tx, a, cmd.day, release=True)
        if cmd.action == "cancel":
            a["status"] = "Cancelled"
            sync_booking(tx.get, tx.put, a, cmd.day)
            return a
        source["appointments"].remove(a)
        a["history"].append(
            dict(
                day=str(cmd.day),
                time=a["time"],
                duration=a["duration"],
                assignment=a.get("assignment"),
                changed=now.isoformat(),
            )
        )
        if not a.get("patient"):
            a["patient"] = intake_chart(tx.get, tx.put, a, cmd, actor, now)
    date_for(str(day), now)
    lane = resolve(tx, day, actor, cmd.assignment, cmd.directoryRevision)
    start = minutes(cmd.time)
    check(
        fits(lane, start, cmd.duration),
        "Choose a complete visit within the assigned shift.",
    )
    check(
        day > now.date() or start > now.hour * 60 + now.minute, "Choose a future time."
    )
    dest = tx.get(day_key(day), empty_day())
    check(
        available(dest, lane, start, a["patient"]),
        "That time overlaps a reservation for the doctor, room or patient.",
    )
    a.update(snapshot(lane), time=cmd.time, duration=cmd.duration)
    claims(tx, a, day)
    dest["appointments"].append(a)
    tx.put(day_key(day), dest)
    sync_booking(tx.get, tx.put, a, day)
    return a


def slots(tx, day, actor, now):
    from backend.features import policy as features

    lanes = roster(tx, day, actor)
    plan = tx.get(DIRECTORY_KEY)
    record = tx.get(day_key(day), empty_day())
    portal = actor["role"] == "Patient"
    check(
        not portal or actor.get("scope") == "Patient", "Patient account required.", 403
    )
    result = dict(
        multi=True,
        day=str(day),
        revision=record.get("publication", 0),
        directoryRevision=plan["revision"],
        slots=[],
    )
    if not portal:
        result.update(
            lanes=[l for l in lanes.values() if l["state"] == "Active"], published=[]
        )
    for s in record.get("sessions", []):
        lane = lanes.get(s["assignment"])
        if not lane:
            if actor["role"] == "Reception":
                result["published"].append(
                    dict(
                        **{
                            k: s[k]
                            for k in (
                                "id",
                                "time",
                                "duration",
                                "dentist",
                                "facilityName",
                                "serviceName",
                                "specialtyName",
                                "roomName",
                            )
                        },
                        invalid=True,
                    )
                )
            continue
        start = minutes(s["time"])
        valid = all(s.get(k) == v for k, v in snapshot(lane).items()) and fits(
            lane, start, s["duration"]
        )
        public = {
            k: s[k]
            for k in (
                "id",
                "time",
                "duration",
                "dentist",
                "facilityName",
                "serviceName",
                "specialtyName",
                "roomName",
            )
        }
        if not portal:
            result["published"].append(
                dict(public, assignment=lane["id"], invalid=not valid)
            )
        if (
            valid
            and features.enabled(
                tx.get("live", {}), "patient.booking", now, lane["facility"]
            )
            and features.enabled(
                tx.get("live", {}), "opd.parallel", now, lane["facility"]
            )
            and not plan.get("pausedCare")
            and (day > now.date() or start > now.hour * 60 + now.minute)
            and available(record, lane, start, actor.get("patient"))
        ):
            result["slots"].append(public)
    return result


def publish(tx, day, data, actor, now):
    record = tx.get(day_key(day), empty_day())
    revision = record.get("publication", 0)
    check(
        data.get("revision") == revision, "Availability changed. Refresh the calendar."
    )
    sessions = record.get("sessions", [])
    if data.get("withdraw"):
        s = find(sessions, data["withdraw"])
        check(
            actor["role"] == "Reception" or s["providerId"] == actor["id"],
            "Slot unavailable.",
            403,
        )
        sessions.remove(s)
    else:
        lane = resolve(
            tx,
            day,
            actor,
            string(data.get("assignment"), 32),
            data.get("directoryRevision"),
        )
        from backend.features import policy as features

        features.ensure(tx.get("live", {}), "patient.booking", now, lane["facility"])
        features.ensure(tx.get("live", {}), "opd.parallel", now, lane["facility"])
        start, end = (minutes(string(data.get(k), 5)) for k in ("time", "end"))
        length = lane["duration"]
        step = length + lane["setup"] + lane["cleanup"]
        check(
            start < end
            and (end - start + lane["setup"] + lane["cleanup"]) % step == 0
            and (day > now.date() or start > now.hour * 60 + now.minute),
            "Choose complete future visits.",
        )
        for t in range(start, end, step):
            check(fits(lane, t, length), "Outside this clinician’s duty hours.")
            check(
                not any(
                    (
                        s["providerId"] == lane["providerId"]
                        or s["room"] == lane["room"]
                        or set(lane["equipment"]).intersection(s.get("equipment", []))
                    )
                    and overlap(dict(s, status="Scheduled"), t - lane["setup"], step)
                    for s in sessions
                ),
                "Overlaps a published session.",
            )
            sessions.append(
                dict(
                    snapshot(lane),
                    id=uuid4().hex,
                    time=f"{t // 60:02}:{t % 60:02}",
                    duration=length,
                )
            )
    record.update(
        sessions=sorted(sessions, key=lambda s: s["time"]), publication=revision + 1
    )
    tx.put(day_key(day), record)
    return {}


def reserve(tx, p, cmd, actor, day, now):
    from backend.scheduling.queue import Command

    data = cmd.data
    record = tx.get(day_key(day), empty_day())
    slot = find(record.get("sessions", []), data.get("id"))
    public = slots(tx, day, actor, now)
    check(
        public["revision"] == data.get("revision")
        and public["directoryRevision"] == data.get("directoryRevision"),
        "Published sessions changed. Refresh the calendar.",
    )
    find(public["slots"], slot["id"])
    booking = Command(
        request_id=cmd.request_id,
        version=0,
        action="book",
        day=day,
        assignment=slot["assignment"],
        directoryRevision=public["directoryRevision"],
        time=slot["time"],
        duration=slot["duration"],
        name=p["name"],
        phone=p["phone"],
        visit=slot["serviceName"][:60],
    )
    return schedule(tx, booking, actor, now, p["id"])
