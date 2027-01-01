"""One register for patients coming from, and going to, other hospitals.

A case belongs to one facility. When both ends use this app, each end keeps its own case
and every step is written to both in the same transaction.
"""

from datetime import datetime, timedelta

from backend.admin.subscription import check_intake, policy
from backend.auth.jobs import front, reception
from backend.auth.permissions import CLINICIANS, allow
from backend.clinical.records import (
    check,
    document,
    find,
    issue,
    record_key,
    ref,
    register,
    require,
    string,
    uid,
)
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.operations.common import clinicians, listing, publish
from backend.safety import implants
from backend.scheduling import encounters
from backend.scheduling.queue import Command, empty_live
from backend.scheduling.roster import roster
from backend.transfers import links

DESK = (*CLINICIANS, "Reception")
KINDS = ("Referral", "Transfer")
URGENCY = ("Routine", "Urgent", "Emergency")
PLACES = ("Outpatient", "Emergency", "Ward")
TRAVEL = (
    "Own vehicle",
    "Ambulance",
    "Ambulance with a nurse",
    "Ambulance with a doctor",
)
# Each part of the letter, its limit and whether it must be written.
LETTER = {
    "need": ("What is needed", 160, True),
    "reason": ("Reason", 1000, True),
    "condition": ("Present condition", 1000, True),
    "treatment": ("Treatment given", 1500, False),
    "medicines": ("Medicines", 1500, False),
    "allergies": ("Allergies", 300, False),
    "pending": ("Results still awaited", 500, False),
    "precautions": ("Infection or other precautions", 300, False),
}
CLOSED = ("Completed", "Declined", "Cancelled", "Did not arrive")


def desks(tx, actor, plan, now):
    """Facilities whose register this person uses, and those they manage."""
    names = {
        k: r["name"]
        for k, r in plan.get("items", {}).items()
        if r["kind"] == "facility" and r["active"]
    }
    keys = set()
    if actor["role"] in DESK:
        desk = front(actor, str(now.date())) if reception(actor) else actor
        keys = {
            x["facility"]
            for x in roster(tx, now.date(), desk).values()
            if reception(actor) or x["state"] == "Active"
        }
    managed = {k: v for k, v in names.items() if allow(actor, "directory.manage", k)}
    return {k: v for k, v in names.items() if k in keys}, managed


def enter(tx, actor, plan, now, site, manage=False):
    working, managed = desks(tx, actor, plan, now)
    check(
        site in (managed if manage else working),
        "Facility manager required."
        if manage
        else "You do not have access to transfers here.",
        403,
    )


def summary(c):
    return {
        k: c.get(k, "")
        for k in (
            "id",
            "number",
            "direction",
            "kind",
            "status",
            "urgency",
            "label",
            "hospital",
            "need",
            "doctor",
            "doctorId",
            "owner",
            "expected",
            "created",
            "updated",
            "revision",
            "place",
        )
    }


def save(tx, c, by, action, now, note=""):
    c["revision"] += 1
    c["updated"] = now.isoformat()
    c["events"].append(dict(action=action, by=by, at=c["updated"], note=note))
    row = summary(c)
    key = "transfers-" + c["facility"]
    publish(tx, key, c, row)
    current = tx.get("transfers-open-" + c["facility"], {})
    if c["status"] in CLOSED and not c.get("attention"):
        current.pop(c["id"], None)
    else:
        current[c["id"]] = dict(row, attention=c.get("attention", ""))
    tx.put("transfers-open-" + c["facility"], current)
    tx.put("transfer-" + c["id"], c)


def blank(direction, site, now):
    key = uid()
    return dict(
        id=key,
        number="TR-" + key[:6].upper(),
        direction=direction,
        facility=site,
        status="Requested",
        created=now.isoformat(),
        revision=0,
        events=[],
        attention="",
    )


def letter(d):
    return {k: string(d.get(k, ""), n, not must) for k, (_, n, must) in LETTER.items()}


def basics(d):
    require(
        d.get("kind") in KINDS and d.get("urgency") in URGENCY,
        "Choose the type and urgency.",
    )
    return dict(kind=d["kind"], urgency=d["urgency"])


def when(value, now, optional=True):
    if optional and not value:
        return ""
    try:
        found = datetime.fromisoformat(string(value, 19))
    except ValueError:
        require(False, "Check the date and time.")
    require(found.tzinfo is None, "Use local time in IST.")
    local = now.replace(tzinfo=None)
    require(
        local - timedelta(days=1) <= found <= local + timedelta(days=60),
        "Choose a time from now to the next 60 days.",
    )
    return found.isoformat(timespec="minutes")


def consent(d):
    raw = d.get("consent")
    require(
        isinstance(raw, dict)
        and raw.get("by") in ("Patient", "Relative", "Emergency, no one available")
        and raw.get("explained") is True,
        "Record who agreed and that the reason and risks were explained.",
    )
    return dict(
        by=raw["by"],
        name=string(raw.get("name", ""), 80, raw["by"] != "Relative"),
        relation=string(raw.get("relation", ""), 40, raw["by"] != "Relative"),
    )


def remember(tx, site, hospital):
    """Keep outside hospitals already used here, so staff type them once."""
    key = "transfer-hospitals-" + site
    book = tx.get(key, {"items": []})
    rows = [
        x for x in book["items"] if x["name"].casefold() != hospital["name"].casefold()
    ]
    tx.put(key, {"items": [hospital, *rows][:60]})


def outside(d, tx, site):
    raw = d.get("hospital")
    require(isinstance(raw, dict), "Enter the hospital.")
    hospital = {
        k: string(raw.get(k, ""), n, k != "name")
        for k, n in (("name", 120), ("city", 80), ("contact", 80), ("phone", 24))
    }
    remember(tx, site, hospital)
    return hospital


def tell(tx, site, now, ids=()):
    team = clinicians(tx, site, now)
    for key in ids or list(team)[:12]:
        if key in team:
            notify(tx, "staff-" + key, "incoming", now)


def printed(c):
    """The letter as it is filed and printed. An empty allergy line is never dropped."""
    text = dict(c["letter"])
    # The chart's print view hides internal fields called "pending".
    text["awaited"] = text.pop("pending")
    text["allergies"] = text["allergies"] or "Not recorded"
    return dict(text, policeCase=c.get("police", ""))


def receive(tx, site, now, data, by, origin):
    """Place a request in the receiving facility's register."""
    c = blank("In", site, now)
    c.update(data, **origin)
    save(tx, c, by, "Requested", now)
    tell(tx, site, now)
    return c


def log(tx, actor, site, now, d):
    """Someone called or sent a letter about a patient who is coming here."""
    check_intake(tx.get("live", {}), now.date())
    hospital = outside(d, tx, site)
    raw = d.get("patient")
    require(isinstance(raw, dict), "Enter what is known about the patient.")
    body = dict(basics(d), letter=letter(d))
    return receive(
        tx,
        site,
        now,
        dict(
            body,
            need=body["letter"]["need"],
            label=string(raw.get("name", ""), 80, True) or "Name not known",
            phone=string(raw.get("phone", ""), 24, True),
            about=string(raw.get("about", ""), 60, True),
            hospital=hospital["name"],
            contact=hospital,
            expected=when(d.get("expected"), now),
        ),
        actor["name"],
        {},
    )


def source(tx, actor, site, now, d):
    """The chart a clinician may write a letter from: own visit, ward stay, or dentist."""
    if d.get("encounter"):
        row = encounters.owned(tx, actor, d["encounter"], now)
        check(row["facility"] == site, "Choose a visit at this facility.", 403)
        pid = row["patient"]
    elif d.get("stay"):
        row = tx.get("admission-" + ref(d["stay"]))
        check(
            row and row["doctor"] == actor["id"] and row["status"] == "Admitted",
            "Only the treating doctor can transfer this inpatient.",
            403,
        )
        pid = row["patient"]
    else:
        check(
            actor["role"] == "Dentist",
            "Open the patient's visit to write a letter.",
            403,
        )
        pid = ref(d.get("patientId"))
    p = tx.get(record_key(pid))
    check(p, "Patient unavailable.", 404)
    return p


def prefill(tx, actor, site, now, d):
    """A starting point from the latest visit. The clinician reviews every line."""
    p = source(tx, actor, site, now, d)
    latest = next(
        (
            m
            for m in p["timeline"]
            if m["kind"] == "Visit" and m["author"] == actor["name"]
        ),
        None,
    )
    visit = document(tx, p, latest["id"])["content"] if latest else {}
    medicines = [
        " ".join(
            filter(
                None,
                [
                    line["medicine"].get("name"),
                    line["medicine"].get("strength"),
                    line.get("dose"),
                    line.get("timing"),
                    line.get("duration"),
                ],
            )
        )
        for line in visit.get("rx", [])
    ]
    profile = p.get("profile", {})
    return dict(
        name=p["name"],
        patient=p["id"],
        chart=p["id"][-6:].upper(),
        letter=dict(
            reason=(visit.get("assessment") or visit.get("complaint") or "")[:1000],
            condition="\n".join(
                filter(
                    None,
                    [
                        visit.get("exam"),
                        (carried := implants.brief(p)) and "Implants: " + carried,
                    ],
                )
            )[:1000],
            treatment=(visit.get("plan") or "")[:1500],
            medicines="\n".join(filter(None, [profile.get("current"), *medicines]))[
                :1500
            ],
            allergies=(profile.get("allergies") or "")[:300],
        ),
    )


def about(p, now):
    if p.get("dob"):
        born = datetime.fromisoformat(p["dob"]).date()
        years = (now.date() - born).days // 365
        return f"{years} years"
    return f"{p['age']} years" if p.get("age") is not None else ""


def send(tx, actor, site, plan, now, d):
    """Write the letter and ask the other hospital."""
    check(actor["role"] in CLINICIANS, "Clinician required.", 403)
    check_intake(tx.get("live", {}), now.date())
    p = source(tx, actor, site, now, d)
    body = dict(basics(d), letter=letter(d))
    c = blank("Out", site, now)
    c.update(
        body,
        need=body["letter"]["need"],
        label=p["name"],
        patient=p["id"],
        doctor=actor["name"],
        doctorId=actor["id"],
        owner=actor["id"],
        consent=consent(d),
        police=", ".join(p.get("legal", {}).values()),
        expected="",
    )
    destination(tx, c, actor, site, plan, now, d, p)
    file_letter(tx, c, p, actor, now, d.get("share") is True)
    save(tx, c, actor["name"], "Requested", now)
    return c


def destination(tx, c, actor, site, plan, now, d, p):
    """Choose another branch, a linked clinic, or a hospital outside the app."""
    c.pop("peer", None)
    to = d.get("to")
    shared = dict(
        kind=c["kind"],
        urgency=c["urgency"],
        letter=c["letter"],
        need=c["need"],
        label=p["name"],
        phone=p["phone"],
        about=about(p, now),
        police=c["police"],
        expected="",
    )
    if to == "site":
        other = ref(d.get("branch"))
        row = plan["items"].get(other, {})
        check(
            other != site and row.get("kind") == "facility" and row.get("active"),
            "Choose another active branch.",
        )
        c.update(hospital=row["name"], contact={}, status="Requested")
        here = links.site_name(tx, site)
        peer = receive(
            tx,
            other,
            now,
            dict(
                shared,
                patient=p["id"],
                hospital=here,
                contact=dict(doctor=actor["name"]),
            ),
            actor["name"],
            {"peer": dict(code="", id=c["id"])},
        )
        c["peer"] = dict(code="", id=peer["id"])
    elif to == "clinic":
        code = string(d.get("clinic"), 40)
        link = links.active(tx, code)
        check(
            link and link["mine"] == site,
            "This hospital is not linked to your facility now.",
        )
        here, me = links.full_name(tx, site, now), links.own_code()
        with links.visiting(tx, code) as other:
            state = policy(other.get("live", {}), now.date())["state"]
            check(
                state not in ("restricted", "closed")
                and links.site_name(other, link["site"]),
                "The other hospital is not taking requests in the app now. Call them.",
            )
            peer = receive(
                other,
                link["site"],
                now,
                dict(shared, hospital=here, contact=dict(doctor=actor["name"])),
                actor["name"] + ", " + here,
                {"peer": dict(code=me, id=c["id"])},
            )
        c.update(hospital=link["name"], contact={}, status="Requested")
        c["peer"] = dict(code=code, id=peer["id"])
    else:
        require(to == "outside", "Choose where the patient is going.")
        hospital = outside(d, tx, site)
        c.update(
            hospital=hospital["name"],
            contact=hospital,
            # A patient carries a referral letter. Only a transfer waits for an answer.
            status="Letter given" if c["kind"] == "Referral" else "Requested",
        )


def file_letter(tx, c, p, actor, now, share):
    previous = c.get("document")
    if previous:
        find(p["timeline"], previous).update(status="Superseded", released=False)
    meta = issue(
        tx,
        p,
        c["kind"] + " letter",
        dict(
            reference=c["number"],
            hospital=c["hospital"],
            city=c["contact"].get("city", ""),
            contactPerson=c["contact"].get("contact", ""),
            urgency=c["urgency"],
            **printed(c),
            doctorRegistration=actor.get("registration", ""),
            agreedBy=" ".join(filter(None, [c["consent"]["by"], c["consent"]["name"]])),
        ),
        actor,
        now,
        share,
    )
    c["document"] = meta["id"]
    p["version"] += 1
    tx.put(record_key(p["id"]), p)


def get(tx, site, key):
    c = tx.get("transfer-" + ref(key))
    check(c and c["facility"] == site, "Transfer unavailable.", 404)
    return c


def mirror(tx, c, now, by, action, note, **fields):
    """Repeat a step on the other end when it also uses the app."""
    peer = c.get("peer")
    if not peer:
        return True
    code = peer["code"]
    if code:
        if not links.active(tx, code):
            return False
        here = links.full_name(tx, c["facility"], now)
        with links.visiting(tx, code) as other:
            follow(other, peer["id"], now, f"{by}, {here}", action, note, fields)
    else:
        follow(tx, peer["id"], now, by, action, note, fields)
    return True


def follow(tx, key, now, by, action, note, fields):
    c = tx.get("transfer-" + key)
    if not c or c["status"] in ("Completed", "Cancelled"):
        return
    c.update(fields)
    save(tx, c, by, action, now, note)
    tell(tx, c["facility"], now, [c["owner"]] if c.get("owner") else ())


def reachable(tx, c):
    """Whether the other end still follows this case in the app."""
    peer = c.get("peer")
    return bool(peer and (not peer["code"] or links.active(tx, peer["code"])))


def available(c, actor, linked):
    clinician = actor["role"] in CLINICIANS
    status = c["status"]
    if c["direction"] == "In":
        if status == "Requested":
            return ["accept", "decline"] if clinician else []
        if status == "Accepted":
            return ["arrive", "absent"] + (["decline"] if clinician else [])
        if status == "Arrived" and clinician:
            return ["reply"]
        return []
    mine = clinician and actor["id"] == c["owner"]
    actions = []
    if status == "Requested":
        if not linked:
            actions += ["accepted", "refused"]
        # Only an emergency may leave before the other hospital answers.
        if clinician and c["kind"] == "Transfer" and c["urgency"] == "Emergency":
            actions.append("leave")
    if status == "Accepted" and clinician and c["kind"] == "Transfer":
        actions.append("leave")
    if status == "Left" and not linked:
        actions.append("reached")
    if status in ("Letter given", "Arrived") and clinician and not linked:
        actions.append("outcome")
    if status == "Replied" and clinician:
        actions.append("review")
    if status in ("Declined", "Did not arrive") and mine:
        actions += ["redirect", "close"]
    if status in ("Requested", "Accepted", "Letter given") and (
        mine or reception(actor)
    ):
        actions.append("cancel")
    return actions


def change(tx, actor, site, plan, now, action, d):
    c = get(tx, site, d.get("id"))
    check(
        c["revision"] == d.get("revision"), "This changed. Review the latest version."
    )
    check(
        action in available(c, actor, reachable(tx, c)),
        "This step is not available now.",
        403,
    )
    by, note, tell_peer = actor["name"], "", {}
    if action == "accept":
        place = d.get("place")
        require(place in PLACES, "Choose where the patient should arrive.")
        team = clinicians(tx, site, now)
        doctor = ref(d.get("doctor"))
        check(doctor in team, "Choose a doctor who is on duty here.")
        note = string(d.get("note", ""), 500, True)
        expected = when(d.get("expected"), now) or c.get("expected", "")
        c.update(
            status="Accepted",
            place=place,
            doctor=team[doctor],
            doctorId=doctor,
            expected=expected,
        )
        if doctor != actor["id"]:
            notify(tx, "staff-" + doctor, "incoming", now)
        tell_peer = dict(
            status="Accepted",
            expected=expected,
            answer=dict(doctor=team[doctor], place=place, note=note),
        )
    elif action == "decline":
        note = string(d.get("reason"), 500)
        c["status"] = "Declined"
        tell_peer = dict(
            status="Declined", attention="Declined", answer=dict(note=note)
        )
    elif action == "absent":
        note = string(d.get("reason"), 500)
        c["status"] = "Did not arrive"
        tell_peer = dict(status="Did not arrive", attention="Did not arrive")
    elif action == "arrive":
        note = arrive(tx, c, actor, now, d)
        tell_peer = dict(status="Arrived", attention="")
    elif action == "reply":
        c["reply"] = dict(
            summary=string(d.get("summary"), 2000),
            advice=string(d.get("advice", ""), 1000, True),
            doctor=actor["name"],
            at=now.isoformat(),
        )
        if c.get("patient"):
            file(
                tx,
                c,
                actor,
                now,
                "Referral reply",
                dict(
                    reference=c["number"],
                    hospital=c["hospital"],
                    summary=c["reply"]["summary"],
                    advice=c["reply"]["advice"],
                ),
                d.get("share") is True,
            )
        c["status"] = "Completed"
        tell_peer = dict(status="Replied", reply=c["reply"], attention="")
    elif action == "accepted":
        # Someone at the other hospital said yes on the phone. Record who.
        note = string(d.get("name"), 120)
        c.update(
            status="Accepted",
            answer=dict(doctor=note, note=string(d.get("note", ""), 500, True)),
            expected=when(d.get("expected"), now),
        )
    elif action == "refused":
        note = string(d.get("reason"), 500)
        c.update(status="Declined", attention="Declined", answer=dict(note=note))
    elif action == "leave":
        note = leave(c, now, d)
        tell_peer = dict(travel=c["travel"])
    elif action == "reached":
        note = string(d.get("name"), 120)
        c.update(status="Arrived", handedTo=note)
    elif action in ("outcome", "review"):
        if action == "outcome":
            c["reply"] = dict(
                summary=string(d.get("summary"), 2000),
                doctor=string(d.get("doctor", ""), 120, True),
                advice="",
                at=now.isoformat(),
            )
        note = string(d.get("review"), 500)
        file(
            tx,
            c,
            actor,
            now,
            "Referral outcome",
            dict(
                reference=c["number"],
                partner=c["hospital"],
                request=c["need"],
                report=c["reply"]["summary"],
                advice=c["reply"].get("advice", ""),
                doctor=c["reply"].get("doctor", ""),
                review=note,
            ),
            False,
        )
        c.update(status="Completed", attention="")
    elif action == "redirect":
        p = tx.get(record_key(c["patient"]))
        c["letter"] = letter(dict(c["letter"], **(d.get("letter") or {})))
        c["need"] = c["letter"]["need"]
        c.update(attention="", answer=None, expected="")
        destination(tx, c, actor, site, plan, now, d, p)
        file_letter(tx, c, p, actor, now, d.get("share") is True)
        note = c["hospital"]
    elif action in ("cancel", "close"):
        note = string(d.get("reason"), 500)
        c.update(status="Cancelled", attention="")
        tell_peer = dict(status="Cancelled") if action == "cancel" else {}
    if tell_peer and not mirror(tx, c, now, by, action, note, **tell_peer):
        # Staff must tell the other hospital themselves.
        note = " · ".join(filter(None, [note, "Link ended, not sent"]))
    save(tx, c, by, action, now, note)
    return c


def leave(c, now, d):
    travel = d.get("travel")
    require(
        isinstance(travel, dict) and travel.get("mode") in TRAVEL,
        "Choose how the patient is travelling.",
    )
    note = ""
    if c["status"] != "Accepted":
        # Never delay a life-saving transfer, but say why it left without an answer.
        check(
            c["urgency"] == "Emergency",
            "Wait for the other hospital to accept this patient.",
        )
        note = "Left before acceptance · " + string(d.get("reason"), 500)
    require(
        d.get("handover") is True,
        "Confirm the letter, reports and medicines are with the patient.",
    )
    c["travel"] = dict(
        mode=travel["mode"],
        escort=string(travel.get("escort", ""), 120, travel["mode"] == "Own vehicle"),
        condition=string(travel.get("condition"), 500),
        at=now.isoformat(),
    )
    c["status"] = "Left"
    return note


def file(tx, c, actor, now, kind, content, share):
    p = tx.get(record_key(c["patient"]))
    issue(tx, p, kind, content, actor, now, share)
    p["version"] += 1
    tx.put(record_key(p["id"]), p)


def arrive(tx, c, actor, now, d):
    """Match the right chart, or open a new one, then put the patient where they belong."""
    if c.get("patient"):
        p = tx.get(record_key(c["patient"]))
    elif d.get("new"):
        check(reception(actor), "Reception registers new patients.", 403)
        p = register(tx, d["new"], actor, now)
    else:
        p = tx.get(record_key(d.get("patientId")))
        check(p, "Patient unavailable.", 404)
    if not d.get("new"):
        check(
            string(d.get("identity"), 6).upper() == p["id"][-6:].upper(),
            "Recheck the patient's identity and chart code.",
        )
    c.update(patient=p["id"], label=p["name"], status="Arrived")
    file(
        tx,
        c,
        actor,
        now,
        "Referral received",
        dict(
            reference=c["number"],
            hospital=c["hospital"],
            doctor=c.get("contact", {}).get("doctor")
            or c.get("contact", {}).get("contact", ""),
            urgency=c["urgency"],
            **printed(c),
        ),
        False,
    )
    if c["place"] != "Outpatient":
        return c["place"]
    lane = roster(tx, now.date(), {"role": "Reception"}).get(ref(d.get("lane")))
    check(
        lane and lane["facility"] == c["facility"] and lane["state"] == "Active",
        "Choose a doctor on duty.",
    )
    from backend.scheduling.lanes import arrive as join
    from backend.scheduling.lanes import write_lane

    head = tx.get("lane-" + lane["id"], empty_live())
    ticket = join(
        tx,
        head,
        lane,
        Command(
            request_id=uid(),
            action="walkin",
            version=head["version"],
            day=now.date(),
            name=p["name"],
            phone=p["phone"],
            chart=p["id"],
            priority=c["urgency"] != "Routine",
        ),
        actor,
        now,
    )
    check(ticket["patient"] == p["id"], "Check the chart.")
    ticket.update(transfer=c["id"], revision=1)
    write_lane(tx, lane, head)
    tx.put("ticket-" + ticket["id"], ticket)
    if tx.get(DIRECTORY_KEY).get("queueIndexed"):
        from backend.scheduling.visibility import index_ticket

        index_ticket(tx, ticket)
    c["ticket"] = ticket["id"]
    return "Token " + ticket["token"]


def read(tx, actor, plan, now, action, d):
    working, managed = desks(tx, actor, plan, now)
    if action == "home":
        check(working or managed, "Transfer access required.", 403)
        return dict(
            staff=actor,
            sites={**working, **managed},
            today=str(now.date()),
            hasWards=bool(plan.get("wardPilot")),
        )
    site = ref(d.get("facility"))
    if action == "links":
        enter(tx, actor, plan, now, site, True)
        return dict(items=[x for x in links.listed(tx) if x["mine"] == site])
    enter(tx, actor, plan, now, site)
    if action == "list":
        rows = tx.get("transfers-open-" + site, {}).values()
        return dict(
            items=sorted(
                rows,
                key=lambda r: (
                    -URGENCY.index(r["urgency"]),
                    r["expected"] or r["created"],
                ),
            ),
            manage=site in managed,
            clinician=actor["role"] in CLINICIANS,
        )
    if action == "history":
        return listing(tx, "transfers-" + site, d.get("page", -1))
    if action == "prefill":
        check(actor["role"] in CLINICIANS, "Clinician required.", 403)
        return prefill(tx, actor, site, now, d)
    if action == "options":
        return dict(
            hospitals=tx.get("transfer-hospitals-" + site, {"items": []})["items"],
            sites=[
                dict(value=k, label=r["name"])
                for k, r in plan["items"].items()
                if r["kind"] == "facility" and r["active"] and k != site
            ],
            clinics=[
                dict(value=x["code"], label=x["name"])
                for x in links.listed(tx)
                if x["state"] == "Active" and x["mine"] == site
            ],
            visits=encounters.choices(tx, actor, site)
            if actor["role"] in CLINICIANS
            else [],
            team=clinicians(tx, site, now),
            lanes=[
                dict(value=k, label=x["label"])
                for k, x in roster(tx, now.date(), {"role": "Reception"}).items()
                if x["facility"] == site and x["state"] == "Active"
            ],
        )
    c = get(tx, site, d.get("id"))
    if action == "letter":
        check(c.get("document"), "No letter has been written.", 404)
        return document(tx, tx.get(record_key(c["patient"])), c["document"])
    check(action == "detail", "Unsupported view.", 422)
    result = {k: v for k, v in c.items() if k not in ("peer", "page")}
    result.update(
        actions=available(c, actor, reachable(tx, c)),
        linked=reachable(tx, c),
        labels={k: v[0] for k, v in LETTER.items()},
        chart=c["patient"][-6:].upper() if c.get("patient") else "",
    )
    result["linkEnded"] = bool(c.get("peer")) and not result["linked"]
    return result


def pending(tx, actor, plan, now, add, locate):
    if actor["role"] not in DESK:
        return
    clinician = actor["role"] in CLINICIANS
    today = str(now.date())
    late = (now - timedelta(minutes=30)).isoformat()
    for site, name in desks(tx, actor, plan, now)[0].items():
        rows = tx.get("transfers-open-" + site, {})
        if not rows:
            continue
        locate(site, name)
        for r in rows.values():
            title, due = "", r["expected"]
            if r["direction"] == "In":
                if r["status"] == "Requested" and clinician:
                    title = "Answer a patient transfer request"
                    due = r["created"]
                elif r["status"] == "Accepted" and not clinician:
                    title = "Patient expected from another hospital"
                elif (
                    r["status"] == "Arrived"
                    and clinician
                    and r["doctorId"] == actor["id"]
                ):
                    title = "Reply to the referring hospital"
                    due = ""
            elif r["attention"] and (r["owner"] == actor["id"] or not clinician):
                title = "Transfer · " + r["attention"]
            elif r["status"] == "Replied" and r["owner"] == actor["id"]:
                title = "Review the other hospital's reply"
            elif r["status"] == "Accepted" and r["owner"] == actor["id"]:
                if r["kind"] == "Transfer":
                    title = "Send the accepted patient"
            elif (
                r["status"] == "Requested"
                and r["owner"] == actor["id"]
                and r["urgency"] != "Routine"
                and r["updated"] < late
            ):
                title = "No answer yet · call the other hospital"
            if title:
                add(
                    "transfer",
                    r["id"],
                    title,
                    r["label"],
                    actor["name"] if clinician else "Reception",
                    due or None,
                    r["urgency"] != "Routine",
                    r["hospital"] + " · " + r["need"],
                    escalated=bool(due and due[:10] < today),
                )
