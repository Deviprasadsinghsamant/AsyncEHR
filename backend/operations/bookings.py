"""Staff offer the earliest time for a scan or test and book it once the patient agrees."""

from datetime import datetime, timedelta

from backend.auth.permissions import CLINICIANS, allow
from backend.clinical.records import as_date, check, record_key, ref, require, string
from backend.features import policy as features
from backend.notifications.reminders import notify
from backend.operations import alerts, slots
from backend.operations import diagnostics as dx
from backend.operations.common import OPERATOR, PAGE, book, clinicians, sites
from backend.scheduling.roster import roster

ROOMS = ("room", "close-room", "open-room")


def manages(actor, site):
    return allow(actor, "directory.manage", site)


def works(actor, room):
    """Reception and doctors see every room. Operators see rooms of their own kind."""
    return OPERATOR.get(actor["role"], room["category"]) == room["category"]


def desks(tx, actor, plan, now):
    """Facilities where this person books tests. Managers may also set up rooms."""
    names = {
        k: r["name"]
        for k, r in plan.get("items", {}).items()
        if r["kind"] == "facility" and r["active"]
    }
    if actor["role"] == "Reception":
        keys = {x["facility"] for x in roster(tx, now.date(), actor).values()}
    elif actor["role"] in (*CLINICIANS, *OPERATOR):
        keys = set(sites(tx, actor, plan, now))
    else:
        keys = set()
    return {k: v for k, v in names.items() if k in keys}, {
        k: v for k, v in names.items() if manages(actor, k)
    }


def enter(tx, actor, plan, now, site, setup=False):
    booking, managed = desks(tx, actor, plan, now)
    check(
        site in managed or (site in booking and not setup),
        "You do not have access to test booking here.",
        403,
    )
    check(
        plan.get("operations", {}).get(site, {}).get("enabled"),
        "The finance supervisor must activate diagnostics at this facility first.",
    )
    return site in booking


def order(tx, site, actor, key, now):
    row = tx.get("order-" + ref(key))
    check(
        row
        and row["facility"] == site
        and row["destination"] == "In-house"
        and (actor["role"] == "Reception" or dx.assigned(row, actor, now, tx)),
        "Order unavailable.",
        403,
    )
    return row


def hides(actor, requester):
    # A doctor sees that a time is taken, but not another doctor's patient.
    return actor["role"] in CLINICIANS and requester != actor["id"]


def queue(room, day, entries, actor):
    """One room's day in clock order, with the live waiting order for arrived patients."""
    waiting = sorted(
        (k for k, x in entries.items() if x.get("state") == "Arrived"),
        key=lambda k: (not entries[k].get("urgent"), entries[k]["start"]),
    )
    total, urgent = slots.tally(entries)
    items = []
    for k, x in sorted(entries.items(), key=lambda e: e[1]["start"]):
        line = dict(x, id=k, state=x.get("state", "Booked"))
        if k in waiting:
            line["position"] = waiting.index(k) + 1
        if hides(actor, x.get("requester")):
            line = {
                n: line[n]
                for n in ("id", "start", "end", "urgent", "state", "position")
                if n in line
            }
            line["hidden"] = True
        items.append(line)
    left = slots.places(room, total, urgent, False)
    return dict(
        id=room["id"],
        name=room["name"],
        category=room["category"],
        modality=room["modality"],
        opens=room["opens"],
        closes=room["closes"],
        limit=room["limit"],
        booked=total,
        left=left,
        kept=slots.places(room, total, urgent, True) - left,
        done=sum(x["state"] == "Done" for x in items),
        waiting=len(waiting),
        open=slots.is_open(room, day),
        closed=room["closed"].get(str(day), ""),
        items=items,
    )


def read(tx, actor, plan, now, action, d):
    booking, managed = desks(tx, actor, plan, now)
    if action == "home":
        check(booking or managed, "Test booking access required.", 403)
        return dict(
            staff=actor,
            sites={**booking, **managed},
            today=str(now.date()),
        )
    site = ref(d.get("facility"))
    can_book = enter(tx, actor, plan, now, site, action == "setup")
    catalog = slots.rooms(tx, site)
    if action == "setup":
        return dict(
            revision=catalog["revision"],
            rooms=slots.listed(catalog),
            modalities=[m for m in slots.MODALITIES if m != "Laboratory"],
            services=[
                dict(code=k, name=r["name"], category=r["category"])
                for k, r in book(tx, site)["items"].items()
                if r["active"] and r["category"] in slots.TYPES
            ],
        )
    check(can_book, "Test booking access required.", 403)
    mine = [r for r in slots.listed(catalog) if works(actor, r)]
    if action == "desk":
        waiting = [
            r
            for r in tx.get("test-wait-" + site, {}).values()
            if OPERATOR.get(actor["role"], r["category"]) == r["category"]
            and not hides(actor, r["requester"])
        ]
        moved = [
            r
            for r in slots.displaced(tx, site, now, lambda room: works(actor, room))
            if not hides(actor, r["requester"])
        ]
        return dict(
            waiting=sorted(
                waiting,
                key=lambda r: (
                    r["priority"] != "Urgent",
                    r["callBack"] > str(now.date()),
                    r["ordered"],
                ),
            ),
            displaced=moved,
            rooms=[
                dict({k: r[k] for k in ("id", "name", "modality", "category")})
                for r in mine
                if r["active"]
            ],
            canClose=actor["role"] in OPERATOR or manages(actor, site),
            canManage=manages(actor, site),
        )
    if action == "day":
        day = as_date(d.get("day"))
        require(
            now.date() - timedelta(days=31)
            <= day
            <= now.date() + timedelta(days=slots.HORIZON),
            "Choose a date from the last month to the next 90 days.",
        )
        tx.prefetch([slots.day_doc(site, r, day) for r in mine])
        rows = [
            queue(r, day, tx.get(slots.day_doc(site, r, day), {}), actor) for r in mine
        ]
        # A removed room still appears on days that hold bookings.
        return dict(
            day=str(day),
            rooms=[
                x for r, x in zip(mine, rows, strict=True) if r["active"] or x["items"]
            ],
        )
    row = order(tx, site, actor, d.get("id"), now)
    options = slots.choices(tx, row)
    check(action == "offer" and options, "No room is set up for this test.", 404)
    result = slots.offer(tx, site, row, options, now, d)
    service = book(tx, site)["items"].get(row.get("code") or "", {})
    person = tx.get(record_key(row["patient"]))
    return dict(
        result,
        order=dict(
            slots.summary(row),
            chart=row["patient"][-6:].upper(),
            phone=person["phone"][-4:],
            instructions=row["instructions"],
            site=row["site"],
            side=row["side"],
            status=row["status"],
            booking=row.get("booking"),
            safety=row.get("safety"),
            requirements=service.get("requirements", ""),
        ),
        rooms=[
            dict(
                {k: r[k] for k in ("id", "name", "modality", "minutes", "preparation")},
                questions={
                    q: slots.QUESTIONS[q] for q in slots.asked(r["modality"], row)
                },
            )
            for r in options
        ],
        team=clinicians(tx, site, now) if actor["role"] in OPERATOR else {},
        today=str(now.date()),
        actions=available(row, actor, now),
    )


def available(row, actor, now):
    """What this person can do next with an order's time."""
    booking = row.get("booking")
    if not booking:
        if row["status"] not in ("Ordered", "Accepted") or row.get("refused"):
            return []
        return ["book", "later", "refuse"]
    if row["status"] not in ("Ordered", "Accepted", "Scheduled"):
        return []
    if not booking.get("room"):
        return ["book", "free"]
    actions = ["book", "free", "refuse"]
    if booking.get("arrived"):
        actions.append("missed")
    elif booking["start"][:10] == str(now.date()):
        actions += ["arrive", "missed"]
    elif booking["start"][:10] < str(now.date()):
        actions.append("missed")
    if slots.questions(row):
        actions.append("safety")
        if slots.concerns(row) and actor["role"] != "Reception":
            actions.append("clear")
    return actions


def show(tx, row, patient, room=None):
    """What the patient sees in their own portal. Never contains results."""
    slips = patient.setdefault("testSlots", {})
    if row.get("booking"):
        service = book(tx, row["facility"])["items"].get(row.get("code") or "", {})
        slips[row["id"]] = dict(
            name=row["name"],
            room=room["name"],
            start=row["booking"]["start"],
            end=row["booking"]["end"],
            preparation=" ".join(
                filter(None, [room["preparation"], service.get("requirements", "")])
            ),
        )
    else:
        slips.pop(row["id"], None)
    tx.put(record_key(patient["id"]), patient)


def drop(tx, row, now):
    """Give the time back. The order returns to where it was before booking."""
    slots.release(tx, row, now)
    if row["status"] == "Scheduled":
        row["status"] = "Accepted" if row.get("operator") else "Ordered"


def reserve(tx, site, row, patient, actor, now, d):
    require(d.get("confirmed") is True, "Ask the patient to confirm this time first.")
    features.ensure(
        tx.get("live", {}),
        "diagnostics.imaging" if row["category"] == "Imaging" else "diagnostics.lab",
        now,
        site,
    )
    room = next(
        (r for r in slots.choices(tx, row) if r["id"] == ref(d.get("room"))), None
    )
    check(room, "This room does not do the ordered test.")
    urgent = row["priority"] == "Urgent"
    length = slots.length_for(room, d.get("minutes"))
    fit = d.get("fit") is True
    if fit:
        # An emergency goes in now. It may pass the daily limit and make others wait.
        check(
            urgent and actor["role"] != "Reception",
            "Only a doctor or operator can fit in an urgent test.",
            403,
        )
        check(slots.is_open(room, now.date()), "This room is closed today.")
        begin = now.replace(tzinfo=None, second=0, microsecond=0)
        reason = string(d.get("reason"), 500)
    else:
        try:
            begin = datetime.fromisoformat(string(d.get("start"), 19))
        except ValueError:
            require(False, "Choose a time.")
        require(begin.tzinfo is None, "Choose a local time in IST.")
        check(
            now.date() <= begin.date() <= now.date() + timedelta(days=slots.HORIZON),
            "Choose a date within 90 days.",
        )
        reason = string(d.get("reason", ""), 500, True)
    day = begin.date()
    start, end = (
        x.isoformat(timespec="seconds")
        for x in (begin, begin + timedelta(minutes=length))
    )
    clash = next(
        (
            x
            for k, x in patient.get("testSlots", {}).items()
            if k != row["id"] and x["start"] < end and start < x["end"]
        ),
        None,
    )
    check(
        not clash or fit,
        f"The patient already has {clash['name'] if clash else 'a test'} at that time.",
    )
    moved = bool(row.get("booking"))
    before = (row.get("booking") or {}).get("start")
    if moved:
        drop(tx, row, now)
    if not fit:
        entries = tx.get(slots.day_doc(site, room, day), {})
        check(
            start in slots.starts(room, day, entries, now, length, urgent),
            "That time was just taken or the day is full. Check the next earliest time.",
        )
    slots.hold(tx, site, row, room, day, start, end, now, fit=fit)
    row["booking"] = dict(
        start=start,
        end=end,
        key=slots.day_doc(site, room, day),
        room=room["id"],
        resource=room["name"],
        modality=room["modality"],
        site=row["site"] or row["name"],
        side=row["side"],
        by=actor["name"],
        confirmed=now.isoformat(),
    )
    for k in ("callBack", "callNote", "refused"):
        row.pop(k, None)
    if row["category"] == "Imaging":
        row["status"] = "Scheduled"
    if d.get("answers"):
        answer(tx, row, d["answers"], actor, now)
    show(tx, row, patient, room)
    notify(tx, patient["id"], "update", now)
    return "moved" if moved else "booked", " · ".join(
        filter(None, [before and "From " + before.replace("T", " ")[:16], reason])
    )


def answer(tx, row, raw, actor, now):
    asked = slots.questions(row)
    require(
        isinstance(raw, dict)
        and set(raw) <= set(asked)
        and all(raw.get(q) in slots.ANSWERS for q in asked),
        "Answer every safety question.",
    )
    row["safety"] = dict(answers=raw, by=actor["name"], at=now.isoformat())
    patient = tx.get(record_key(row["patient"]))
    alerts.remember(patient, raw, actor, now)
    tx.put(record_key(row["patient"]), patient)
    if slots.concerns(row):
        notify(tx, "staff-" + row["requester"], "incoming", now)


def change(tx, site, actor, now, action, d):
    row = order(tx, site, actor, d.get("id"), now)
    check(
        row["revision"] == d.get("revision"),
        "Order changed. Review the latest version.",
    )
    check(
        action in available(row, actor, now), "Action unavailable at this stage.", 403
    )
    patient = tx.get(record_key(row["patient"]))
    log, reason = action, ""
    if action == "book":
        log, reason = reserve(tx, site, row, patient, actor, now, d)
    elif action in ("free", "missed", "refuse"):
        reason = string(d.get("reason"), 500)
        if row.get("booking"):
            drop(tx, row, now)
            show(tx, row, patient)
            notify(tx, patient["id"], "update", now)
        if action == "missed":
            row["missed"] = row.get("missed", 0) + 1
        if action == "refuse":
            # Reception never cancels an order. The doctor who asked for it decides.
            row["refused"] = dict(reason=reason, by=actor["name"], at=now.isoformat())
            dx.alert(tx, row, now)
        log = {"free": "freed", "refuse": "refused"}.get(action, action)
    elif action == "later":
        due = as_date(d.get("due"))
        require(
            now.date() <= due <= now.date() + timedelta(days=slots.HORIZON),
            "Choose a call back date within 90 days.",
        )
        reason = string(d.get("reason", ""), 500, True)
        row.update(callBack=str(due), callNote=reason)
    elif action == "arrive":
        if d.get("answers"):
            answer(tx, row, d["answers"], actor, now)
        check(
            all(
                (row.get("safety") or {}).get("answers", {}).get(q)
                for q in slots.questions(row)
            ),
            "Ask the safety questions before marking arrival.",
        )
        entries = tx.get(row["booking"]["key"], {})
        token = max([x.get("token", 0) for x in entries.values()], default=0) + 1
        row["booking"].update(arrived=now.isoformat(), token=token)
        slots.mark(tx, row, state="Arrived", arrived=now.isoformat(), token=token)
        log = "arrived"
    elif action == "safety":
        answer(tx, row, d.get("answers"), actor, now)
    elif action == "clear":
        reason = string(d.get("reason"), 500)
        doctor = actor["name"]
        if actor["role"] not in CLINICIANS:
            team = clinicians(tx, site, now)
            named = ref(d.get("doctor"))
            check(named in team, "Choose the doctor who cleared this.")
            doctor = team[named]
            notify(tx, "staff-" + named, "incoming", now)
        row["safety"]["cleared"] = dict(
            doctor=doctor, by=actor["name"], at=now.isoformat(), note=reason
        )
        reason = doctor + " · " + reason
        log = "cleared"
    dx.save(tx, row, actor, now, log, reason)
    if row.get("booking"):
        slots.mark(tx, row, hold=row.get("safetyHold", False))
    return dict(
        id=row["id"],
        revision=row["revision"],
        patient=row["patient"],
        booking=row.get("booking"),
    )


def manage(tx, site, actor, now, action, d):
    """Rooms are set up by managers. An operator may also close a broken machine."""
    if action == "room":
        check(manages(actor, site), "Facility manager required.", 403)
        first = not slots.rooms(tx, site)["items"]
        room = slots.save(tx, site, d, now)
        fill(tx, site, now, first)
    else:

        def allowed(room):
            return manages(actor, site) or (
                actor["role"] in OPERATOR and works(actor, room)
            )

        room = slots.close(tx, site, dict(d, open=action == "open-room"), now, allowed)
    return dict(
        id=room["id"],
        revision=slots.rooms(tx, site)["revision"],
        affected=len(slots.displaced(tx, site, now, lambda r: r["id"] == room["id"])),
    )


def fill(tx, site, now, first):
    """List recent orders that were waiting before this room existed."""
    head = tx.get("orders-" + site, {})
    last = (head.get("size", 0) - 1) // PAGE
    if last < 0:
        return
    pages = [f"orders-{site}-{n}" for n in range(max(0, last - 4), last + 1)]
    tx.prefetch(pages)
    waiting = tx.get("test-wait-" + site, {})
    ids = [
        k
        for page in pages
        for k, r in tx.get(page, {}).items()
        if r["status"] in ("Ordered", "Accepted")
        and r["destination"] == "In-house"
        and k not in waiting
    ]
    tx.prefetch(["order-" + k for k in ids])
    for k in ids:
        row = tx.get("order-" + k)
        if row and not row.get("booking") and slots.choices(tx, row):
            waiting[k] = slots.summary(row)
    tx.put("test-wait-" + site, waiting)


def pending(tx, actor, plan, now, add, locate):
    """One line per facility for reception, so a busy day does not flood the list."""
    if actor["role"] != "Reception":
        return
    for site, name in desks(tx, actor, plan, now)[0].items():
        if not slots.rooms(tx, site)["items"]:
            continue
        locate(site, name)
        moved = slots.displaced(tx, site, now, lambda room: True)
        if moved:
            add(
                "booking",
                site,
                "Give patients a new test time",
                f"{len(moved)} booked · room closed",
                "Reception",
                moved[0]["start"],
                True,
                suffix="moved",
            )
        waiting = [
            r
            for r in tx.get("test-wait-" + site, {}).values()
            if r["callBack"] <= str(now.date())
        ]
        if waiting:
            add(
                "booking",
                site,
                "Offer a time for tests",
                f"{len(waiting)} waiting",
                "Reception",
                urgent=any(r["priority"] == "Urgent" for r in waiting),
            )
