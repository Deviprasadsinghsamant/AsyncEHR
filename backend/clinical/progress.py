"""One course per patient plan, independent of catalogue revisions."""

from backend.clinical.records import check, find, integer, ref, require, uid


def active_plan(p):
    return (p.get("draft") or {}).get("treatment") or p.get("lastTreatment")


def ensure(p, plan):
    check(plan, "Save a treatment plan first.")
    courses = p.setdefault("courses", [])
    key = plan.setdefault("course", uid())
    for course in courses:
        if course["id"] == key:
            return course
    course = dict(
        id=key,
        name=plan["name"],
        start=plan["start"],
        estimate=plan["total"],
        shared=False,
        sessions=[dict(label=s["label"], target=s["target"]) for s in plan["sessions"]],
    )
    courses.insert(0, course)
    return course


def update(p, action, data, now):
    if action == "track-plan":
        course = ensure(p, active_plan(p))
        return course
    course = find(p.get("courses", []), ref(data.get("course")))
    if action == "share-progress":
        require(type(data.get("shared")) is bool, "Choose a sharing setting.")
        course["shared"] = data["shared"]
        return course
    session = course["sessions"][
        integer(data.get("sitting"), len(course["sessions"])) - 1
    ]
    if action == "sitting-status":
        done = data.get("completed")
        require(type(done) is bool, "Choose a sitting status.")
        check(done != bool(session.get("completed")), "Already updated.")
        session["completed"] = now.isoformat() if done else None
    else:
        appointment = data.get("appointment")
        if appointment == "":
            session.pop("appointment", None)
            return course
        row = p["appointments"].get(ref(appointment))
        check(
            row and row["status"] in ("Scheduled", "Checked in"),
            "Select a current appointment.",
        )
        check(not session.get("completed"), "This sitting is complete.")
        previous = p["appointments"].get(session.get("appointment"))
        check(
            not previous or previous["status"] not in ("Scheduled", "Checked in"),
            "Unlink the previous appointment first.",
        )
        check(
            not any(
                s.get("appointment") == appointment
                for c in p["courses"]
                for s in c["sessions"]
            ),
            "Appointment already linked.",
        )
        session["appointment"] = appointment
    return course


def view(p, doctor, now):
    # Invoice metadata is already adjusted on refunds and credits.
    totals = {}
    for m in p["timeline"]:
        if m["kind"] == "Invoice" and m.get("course"):
            bucket = totals.setdefault(m["course"], dict(paid=0, due=0, credits=0))
            bucket["paid"] += m["paid"]
            bucket["due"] += m["balance"]
            bucket["credits"] += m["credits"]
    result = []
    for c in p.get("courses", []):
        if not doctor and not c["shared"]:
            continue
        money = totals.get(c["id"], dict(paid=0, due=0, credits=0))
        sessions = []
        upcoming = []
        for i, s in enumerate(c["sessions"], 1):
            row = {k: s.get(k) for k in ("label", "target", "completed")}
            a = p["appointments"].get(s.get("appointment"))
            if a:
                row["booking"] = {k: a[k] for k in ("day", "time", "status", "id")}
                if (
                    not row["completed"]
                    and a["status"] == "Scheduled"
                    and (a["day"], a["time"])
                    >= (str(now.date()), now.strftime("%H:%M"))
                ):
                    upcoming.append((a["day"], a["time"], i))
            sessions.append(row)
        result.append(
            dict(
                id=c["id"],
                name=c["name"],
                start=c["start"],
                shared=c["shared"],
                sessions=sessions,
                completed=sum(bool(x["completed"]) for x in sessions),
                next=min(upcoming)[2] if upcoming else None,
                estimate=c["estimate"],
                remaining=c["estimate"] - money["paid"] - money["credits"],
                **money,
            )
        )
    return result
