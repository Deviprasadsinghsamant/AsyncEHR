"""References and recurring resource conflicts for directory configuration."""

from datetime import date

from backend.scheduling.queue import check, minutes

REFERENCES = {
    "department": ("facility",),
    "room": ("facility",),
    "service": ("facility", "department", "specialty"),
    "assignment": ("facility", "service", "room", "practitioner"),
}


def dependencies(item):
    return [item[k] for k in REFERENCES.get(item["kind"], ())] + item.get(
        "equipment", []
    )


def duty_state(row, day, available):
    if not row["active"]:
        return "Inactive"
    if not available:
        return "Unavailable"
    if row["start"] > day:
        return "Upcoming"
    if row["end"] and row["end"] < day:
        return "Expired"
    if row["leaveFrom"] and row["leaveFrom"] <= day <= row["leaveThrough"]:
        return "On leave"
    return "Active"


def overlaps(a, b):
    if a["opens"] >= b["closes"] or a["closes"] <= b["opens"]:
        return False
    first = date.fromisoformat(max(a["start"], b["start"]))
    last = date.fromisoformat(min(a["end"] or "9999-12-31", b["end"] or "9999-12-31"))
    return any(
        (weekday - first.weekday()) % 7 <= (last - first).days
        for weekday in set(a["weekdays"]) & set(b["weekdays"])
    )


def occupied_minutes(service):
    return service["duration"] + service.get("setup", 0) + service.get("cleanup", 0)


def validate(item, rows, primary, day):
    kind = item["kind"]
    prev = rows.get(item["id"])
    if prev:
        check(
            prev["kind"] == kind and prev.get("facility") == item.get("facility"),
            "Cannot move a record between facilities.",
            422,
        )
        if kind == "practitioner":
            check(prev["account"] == item["account"], "Invalid account.", 422)
    if not item["active"]:
        check(item["id"] != primary, "Keep the primary facility active.")
        if kind != "practitioner":
            check(
                not any(
                    r["active"]
                    and item["id"] in dependencies(r)
                    and not (r.get("end") and r["end"] < day)
                    for r in rows.values()
                ),
                "Retire or reassign the active items that use this record first.",
            )
        return
    for field in REFERENCES.get(kind, ()):
        target = rows.get(item[field])
        check(
            target
            and target["kind"] == field
            and target["active"]
            and target.get("facility", item["facility"]) == item["facility"],
            "Choose active entries from this facility.",
            422,
        )
    if kind == "service":
        devices = item.get("equipment", [])
        check(
            len(devices) == len(set(devices))
            and all(
                (r := rows.get(uid))
                and r.get("resource") == "Equipment"
                and r["active"]
                and r["facility"] == item["facility"]
                for uid in devices
            ),
            "Choose active equipment at this facility.",
            422,
        )
    if kind == "room" and prev:
        check(
            item["resource"] == prev["resource"]
            or not any(
                item["id"] in dependencies(r) and r["active"] for r in rows.values()
            ),
            "Retire linked duties and services before changing the resource type.",
        )
    if kind == "assignment":
        check(
            rows[item["room"]]["resource"] != "Equipment",
            "Choose a room or chair for this duty.",
            422,
        )
        check(
            rows[item["practitioner"]]["enabled"],
            "Activate this account before assigning it.",
            422,
        )
        check(
            minutes(item["closes"]) - minutes(item["opens"])
            >= occupied_minutes(rows[item["service"]]),
            "The shift is shorter than the service.",
            422,
        )
    for row in rows.values():
        if not row["active"] or row["id"] == item["id"]:
            continue
        if (
            kind == "service"
            and row.get("service") == item["id"]
            and (not row["end"] or row["end"] >= day)
        ):
            check(
                prev["specialty"] == item["specialty"]
                and prev["department"] == item["department"],
                "Retire current assignments before changing the service specialty or department.",
            )
            check(
                minutes(row["closes"]) - minutes(row["opens"])
                >= occupied_minutes(item),
                "Duration exceeds an existing shift.",
            )
        if row["kind"] != kind:
            continue
        if kind == "assignment":
            if (
                row["room"] == item["room"]
                or row["practitioner"] == item["practitioner"]
            ) and overlaps(row, item):
                check(
                    False,
                    "This clinician or room already has an overlapping duty. Change the time or weekdays.",
                )
        elif kind != "practitioner" and row.get("facility") == item.get("facility"):
            check(
                " ".join(row["name"].casefold().split())
                != " ".join(item["name"].casefold().split()),
                "This name is already in use.",
            )
