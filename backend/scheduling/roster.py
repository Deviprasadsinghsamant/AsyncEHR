"""Resolve named outpatient duties against current staff, never display labels."""

from backend.auth.jobs import clinician, covers
from backend.facilities.bootstrap import people, stable
from backend.facilities.directory import DIRECTORY_KEY, joined
from backend.infrastructure.tenants import clinic, default_id
from backend.scheduling.queue import check, minutes


def prefix(number):
    result = ""
    while number:
        number, letter = divmod(number - 1, 26)
        result = chr(65 + letter) + result
    return result


def allocate(plan):
    codes = plan.setdefault("prefixes", {})
    for row in plan["items"].values():
        if row["kind"] == "assignment" and row["id"] not in codes:
            codes[row["id"]] = prefix(len(codes) + 1)


def roster(tx, day, actor):
    tenant = clinic.get() or default_id()
    plan = tx.get(DIRECTORY_KEY, {})
    check(plan.get("outpatientV2"), "Parallel outpatient care is not enabled.")
    rows = joined(plan, people(tenant, tx.get("org-staff", {})), str(day))
    lanes = {}
    for uid, duty in rows.items():
        if duty["kind"] != "assignment":
            continue
        provider = rows[duty["practitioner"]]
        site, room, service = (rows[duty[k]] for k in ("facility", "room", "service"))
        specialty = rows[service["specialty"]]
        own = clinician(actor) and provider["account"] == actor["id"]
        if not own and not (
            actor["role"] in ("Reception", "Patient") and covers(actor, site["id"])
        ):
            continue
        state = duty["state"]
        if not all(
            r["active"]
            for r in (site, room, service, specialty, rows[service["department"]])
        ):
            state = "Inactive"
        if state == "Active" and day.weekday() not in duty["weekdays"]:
            state = "Off duty"
        if state == "Inactive":
            continue
        lanes[uid] = dict(
            id=uid,
            prefix=plan["prefixes"][uid],
            providerId=provider["account"],
            practitioner=provider["id"],
            dentist=provider["name"],
            facility=site["id"],
            facilityName=site["name"],
            room=room["id"],
            roomName=room["name"],
            specialty=specialty["id"],
            specialtyName=specialty["name"],
            service=service["id"],
            serviceName=service["name"],
            duration=service["duration"],
            intake=service.get("intake", False),
            equipment=service.get("equipment", []),
            setup=service.get("setup", 0),
            cleanup=service.get("cleanup", 0),
            opens=duty["opens"],
            closes=duty["closes"],
            state=state,
            canStart=own and state == "Active",
            dental=provider["role"] == "Dentist"
            and specialty["id"] == stable(tenant, "specialty/Dentistry"),
            label=f"{provider['name']} · {service['name']} · {room['name']} · {site['name']}",
        )
    return lanes


def resolve(tx, day, actor, key, revision):
    lanes = roster(tx, day, actor)
    check(
        tx.get(DIRECTORY_KEY)["revision"] == revision,
        "The roster changed. Refresh before continuing.",
    )
    check(key in lanes, "Select an authorised assignment.", 403)
    return lanes[key]


def snapshot(lane):
    return dict(
        assignment=lane["id"],
        **{
            k: lane[k]
            for k in (
                "providerId",
                "practitioner",
                "dentist",
                "facility",
                "facilityName",
                "service",
                "serviceName",
                "specialty",
                "specialtyName",
                "room",
                "roomName",
                "dental",
                "equipment",
                "setup",
                "cleanup",
            )
        },
    )


def fits(lane, start, length):
    return (
        lane["state"] == "Active"
        and lane["duration"] == length
        and minutes(lane["opens"]) <= start - lane["setup"]
        and start + length + lane["cleanup"] <= minutes(lane["closes"])
    )
