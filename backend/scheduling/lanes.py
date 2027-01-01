"""One versioned queue per duty. No clinic-wide write for ticket transitions."""

from datetime import date

from backend.admin.subscription import check_intake, notice, policy
from backend.admin.support import manages
from backend.auth.jobs import clinician, covers
from backend.auth.staff import digest
from backend.clinical.records import intake_chart, sync_booking
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.scheduling import calendar, encounters
from backend.scheduling.queue import (
    check,
    day_key,
    empty_day,
    empty_live,
    enqueue,
    find,
    person,
    transition,
)
from backend.scheduling.roster import resolve, roster, snapshot
from backend.scheduling.visibility import index_ticket, rank


def order(ticket):
    return (
        ticket["status"] != "Waiting",
        not ticket.get("urgent"),
        not ticket["priority"],
        ticket["eligible"],
        ticket["sequence"],
        ticket["id"],
    )


def write_lane(tx, lane, head):
    check(len(head["active"]) <= 120, "Lane at capacity. Use another staffed lane.")
    head["version"] += 1
    head["active"].sort(key=order)
    head["projection"] = dict(
        revision=head["version"],
        announcement=head.get("announcement", 0),
        waiting=[t["token"] for t in head["active"] if t["status"] == "Waiting"],
        serving=next(
            (t["token"] for t in head["active"] if t["status"] == "In consultation"),
            None,
        ),
    )
    tx.put("lane-" + lane["id"], head)


def board(tx, actor, live, day, now, requested, demo):
    from backend.facilities.directory import DIRECTORY_KEY
    from backend.features import policy as features
    from backend.wards.rollout import enabled as hospital_enabled

    lanes = roster(tx, day, actor)
    key = (
        requested
        if requested in lanes
        else next(
            (
                k
                # A doctor who also runs the desk starts on their own queue.
                for k, v in sorted(lanes.items(), key=lambda x: not x[1]["canStart"])
                if v["state"] == "Active"
            ),
            next(iter(lanes), ""),
        )
    )
    head = tx.get("lane-" + key, empty_live()) if key else empty_live()
    data = tx.get(day_key(day), empty_day())
    reception = actor["role"] == "Reception"
    unplaced = reception and covers(actor, "*")
    appointments = [
        a
        for a in data["appointments"]
        if (
            a.get("assignment") == key
            and (reception or a.get("providerId") == actor["id"])
        )
        or (unplaced and a.get("assignment") not in lanes)
    ]
    closed = [
        t
        for t in data["closed"]
        if (
            t.get("assignment") == key
            and (reception or t.get("providerId") == actor["id"])
        )
        or (unplaced and t.get("assignment") not in lanes)
    ]
    if "Dentist" in (actor["role"], actor.get("post")):
        reminders = [
            x["due"]
            for x in tx.get("inbox", {}).get("items", [])
            if x["state"] == "Open" and x.get("author") == actor["id"]
        ]
    else:
        reminders = []
    subscription = policy(live, now.date())
    return dict(
        multi=True,
        capabilities=features.caps(live, now, lanes.get(key, {}).get("facility", "")),
        economicalQueue=bool(tx.get(DIRECTORY_KEY, {}).get("economicalQueue")),
        staff=actor,
        clinic=subscription["name"],
        plan=subscription["state"],
        planNotice=notice(live, now.date()) if manages(actor) else None,
        demo=demo,
        wards=hospital_enabled(demo)
        and bool(tx.get(DIRECTORY_KEY, {}).get("wardPilot")),
        reminders=reminders,
        day=str(day),
        today=str(now.date()),
        now=now.isoformat(),
        lanes=list(lanes.values()),
        lane=key,
        paused=live.get("pausedCare", False),
        directoryRevision=tx.get(DIRECTORY_KEY)["revision"],
        version=head["version"],
        active=[
            dict(t, position=rank(head["projection"], t["token"]))
            for t in head["active"]
        ]
        if day == now.date()
        else [],
        closed=closed,
        appointments=appointments,
        unfinished=list(tx.get("unfinished-" + actor["id"], {}).values())
        if clinician(actor)
        else [],
    )


def arrive(tx, head, lane, cmd, actor, now):
    check(lane["state"] == "Active", "Choose an on-duty clinician.")
    if cmd.action == "arrive":
        _, a = calendar.existing(tx, cmd, actor)
        check(
            a.get("assignment") == lane["id"],
            "Reschedule this booking with a clinician first.",
        )
        a["status"] = "Checked in"
        sync_booking(tx.get, tx.put, a, cmd.day)
        patient = a
    else:
        patient = person(cmd)
        patient.update(
            patient=intake_chart(tx.get, tx.put, patient, cmd, actor, now),
            visit=lane["serviceName"],
        )
    if head.get("day") != str(cmd.day):
        head.update(day=str(cmd.day), sequence=0)
    item = enqueue(head["active"], head, patient, cmd, now, patient.get("id"))
    if actor["role"] == "Reception":
        head.setdefault("pilotDesk", {})[item["id"]] = actor["id"]
    # A transferred token remains reserved in its original prefix across midnight.
    tokens = tx.get("tokens-" + lane["prefix"], {})
    while f"{lane['prefix']}{head['sequence']:02}" in tokens:
        head["sequence"] += 1
    item.update(
        snapshot(lane),
        sequence=head["sequence"],
        token=f"{lane['prefix']}{head['sequence']:02}",
        issuedBy=lane["prefix"],
        patient=patient["patient"],
        eligible=now.isoformat(),
        revision=0,
    )
    from backend.features import policy as features

    if lane.get("intake") and features.enabled(
        tx.get("live", {}), "intake.vitals", now, lane["facility"]
    ):
        item["status"] = "Intake"
    tokens[item["token"]] = item["id"]
    tx.put("tokens-" + lane["prefix"], tokens)
    return item


def transfer(tx, actor, cmd, now, lane, head, item):
    other = resolve(tx, cmd.day, actor, cmd.destination, cmd.directoryRevision)
    check(
        actor["role"] == "Reception"
        and other["facility"] == lane["facility"]
        and other != lane
        and other["state"] == "Active",
        "Select another staffed lane at this site.",
    )
    check(
        not item.get("encounter")
        and item["status"] in ("Waiting", "Deferred")
        and not item.get("urgent")
        and not item.get("referralFrom"),
        "Review this visit before handoff.",
    )
    target = tx.get("lane-" + other["id"], empty_live())
    check(
        not any(t["patient"] == item["patient"] for t in target["active"]),
        "Patient is already in that queue.",
    )
    head["active"].remove(item)
    for group in ("pilotDesk", "pilotIntake"):
        contributor = head.get(group, {}).pop(item["id"], None)
        if contributor:
            target.setdefault(group, {})[item["id"]] = contributor
    item.update(snapshot(other), eligible=now.isoformat(), visit=other["serviceName"])
    from backend.features import policy as features

    if other.get("intake") and features.enabled(
        tx.get("live", {}), "intake.vitals", now, other["facility"]
    ):
        item["status"] = "Intake"
    target["active"].append(item)
    write_lane(tx, other, target)


def change(tx, cmd, actor, now, lane, head):
    if cmd.action in ("walkin", "arrive"):
        return arrive(tx, head, lane, cmd, actor, now)
    item = find(head["active"], cmd.id)
    active = item["status"] == "In consultation"
    if cmd.action in ("return", "defer", "transfer"):
        check(cmd.reason, "Add a short reason for the handoff.", 422)
    if item.get("urgent") and cmd.action in (
        "start",
        "finish",
        "acknowledge",
        "leave",
        "return",
    ):
        intake = tx.get("intake-" + item["id"], {})
        check(
            not intake.get("escalation") and not intake.get("pending"),
            "Review flagged observations in Nursing intake first.",
        )
    if item["status"] == "Intake":
        if cmd.action == "start":
            check(
                lane["canStart"] and cmd.reason,
                "Record why routine intake is being bypassed.",
            )
            key = "intake-" + item["id"]
            data = tx.get(
                key,
                dict(patient=item["patient"], ticket=item["id"], values=[], revision=0),
            )
            data.update(
                bypass=cmd.reason,
                readyAt=now.isoformat(),
                readyBy=actor["id"],
                revision=data["revision"] + 1,
            )
            tx.put(key, data)
            item["status"] = "Waiting"
        elif cmd.action in ("leave", "transfer"):
            item["status"] = "Waiting"
        else:
            check(
                cmd.action in ("escalate", "acknowledge"),
                "Complete nursing intake first.",
            )
    if cmd.action == "transfer":
        transfer(tx, actor, cmd, now, lane, head, item)
        return item
    check(cmd.action != "call", "Start the visit directly.")
    if cmd.action in ("start", "finish", "acknowledge") or active:
        check(lane["providerId"] == actor["id"], "Assigned clinician required.", 403)
    if cmd.action == "recall":
        check(active, "Only the current visit can be recalled.")
        head["announcement"] = head["version"] + 1
        return item
    if cmd.action == "start":
        head["announcement"] = head["version"] + 1
        check(lane["canStart"], "This clinician is off duty.", 403)
    terminal = cmd.action in ("finish", "leave")
    current = tx.get(day_key(cmd.day), empty_day()) if terminal else None
    origin = day_key(date.fromisoformat(item["day"]))
    source = (
        current
        if origin == day_key(cmd.day)
        else (tx.get(origin) if terminal else None)
    )
    transition(cmd, head, current, source, now, actor)
    if cmd.action == "return":
        item["eligible"] = now.isoformat()
    if cmd.action == "start" or (active and (terminal or cmd.action == "return")):
        encounters.occupancy(tx, item, cmd.action, actor, now)
    if terminal:
        if item.get("appointment"):
            a = find(source["appointments"], item["appointment"])
            sync_booking(tx.get, tx.put, a, item["day"])
            pending = tx.get("commitments-" + a["assignment"], {})
            pending.pop(a["id"], None)
            tx.put("commitments-" + a["assignment"], pending)
            tx.put(origin, source)
        if item.get("encounter") and not active:
            row = tx.get("encounter-" + item["id"])
            row.update(status=item["status"])
            encounters.store_note(tx, row)
        if cmd.action == "finish" and item.get("encounter"):
            from backend.billing.accounts import consultation

            row = tx.get("encounter-" + item["id"])
            if row.get("operations"):
                consultation(tx, row, now)
        tx.put(day_key(cmd.day), current)
        token_key = "tokens-" + item["issuedBy"]
        tokens = tx.get(token_key, {})
        tokens.pop(item["token"], None)
        tx.put(token_key, tokens)
    return item


def execute(tx, cmd, actor, now, live):
    if cmd.action in ("walkin", "book"):
        from backend.features import policy as features

        site = features.site_for(tx.get(DIRECTORY_KEY), cmd.assignment)
        features.ensure(live, "opd.parallel", now, site)
    key = "event-" + str(cmd.request_id)
    signature = digest(
        cmd.model_dump_json(exclude={"registration"} if not cmd.registration else set())
    )
    previous = tx.get(key)
    if previous:
        check(
            previous["actor"] == actor["id"] and previous["fingerprint"] == signature,
            "Request ID was already used.",
        )
        return previous
    check(
        cmd.directoryRevision
        and cmd.directoryRevision == tx.get(DIRECTORY_KEY)["revision"],
        "Refresh the desk to load current duties.",
    )
    check(
        not live.get("pausedCare"),
        "Outpatient changes paused. Contact your administrator.",
    )
    if actor["role"] == "Doctor":
        check(
            cmd.action
            not in ("book", "walkin", "move", "cancel", "arrive", "transfer"),
            "Reception access required.",
            403,
        )
    if cmd.action in ("book", "walkin"):
        check_intake(live, now.date())
    version = cmd.version
    skipped = False
    if cmd.action in ("book", "move", "cancel"):
        item = calendar.schedule(tx, cmd, actor, now)
    else:
        check(cmd.day == now.date(), "Refresh today’s queue.")
        lane = resolve(tx, cmd.day, actor, cmd.assignment, cmd.directoryRevision)
        head = tx.get("lane-" + lane["id"], empty_live())
        check(cmd.version == head["version"], "Queue changed. Review and retry.")
        if cmd.action == "start":
            skipped = (
                next(
                    (t["id"] for t in head["active"] if t["status"] == "Waiting"), None
                )
                != cmd.id
            )
        item = change(tx, cmd, actor, now, lane, head)
        if cmd.action == "escalate" or (
            cmd.urgent and cmd.action in ("walkin", "arrive")
        ):
            item.update(
                urgent=True,
                priority=True,
                escalatedAt=now.isoformat(),
                escalatedBy=actor["name"],
            )
            item.pop("acknowledged", None)
            item.pop("acknowledgedBy", None)
            notify(tx, "staff-" + item["providerId"], "incoming", now)
        item["revision"] += 1
        write_lane(tx, lane, head)
        version = head["version"]
        if cmd.action in ("walkin", "arrive", "transfer", "finish", "leave") and tx.get(
            DIRECTORY_KEY
        ).get("queueIndexed"):
            index_ticket(tx, item)
        tx.put("ticket-" + item["id"], item)
    receipt = dict(
        actor=actor["id"],
        action=cmd.action,
        record=item["id"],
        version=version,
        revision=item["revision"],
        fingerprint=signature,
        patient=item.get("patient"),
        token=item.get("token"),
        at=now.isoformat(),
        assignment=item.get("assignment"),
        fromLane=cmd.assignment,
        outOfOrder=skipped,
        reason=cmd.reason,
        dental=item.get("dental", False),
    )
    tx.put(key, receipt)
    return receipt
