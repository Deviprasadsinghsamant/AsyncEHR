"""One register for police cases, incidents and patient feedback.

Each entry belongs to one facility, keeps every step, and is never deleted.
"""

from datetime import datetime, timedelta

from backend.auth.permissions import CLINICIANS, allow
from backend.clinical.records import (
    check,
    find,
    integer,
    record_key,
    ref,
    require,
    string,
    uid,
)
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.operations.common import listing, publish
from backend.scheduling import encounters

LEGAL, INCIDENT, FEEDBACK = "legal", "incident", "feedback"
DISEASE = "disease"
PREFIX = {LEGAL: "MLC-", INCIDENT: "IN-", FEEDBACK: "FB-", DISEASE: "DR-"}
# "Reported" is not here: that is how a new incident starts.
DONE = ("Closed", "Sent", "Not needed")
CARE = (*CLINICIANS, "Nurse", "Reception")
CASES = (
    "Road accident",
    "Assault",
    "Burn",
    "Poisoning or overdose",
    "Fall or work injury",
    "Animal bite",
    "Sexual assault",
    "Self-harm",
    "Unconscious or unidentified",
    "Death on arrival or unexplained",
    "Other",
)
RECORDS = (
    "Police visited or took a statement",
    "Samples or belongings sealed",
    "Evidence handed over",
    "Injury certificate issued",
    "Police told the patient is leaving",
    "Other",
)
INCIDENTS = (
    "Fall",
    "Medicine or dose",
    "Wrong patient, site or record",
    "Infection",
    "Needle or sharp injury",
    "Pressure sore",
    "Transfusion reaction",
    "Test or scan",
    "Equipment",
    "Behaviour or security",
    "Other",
)
HARM = ("No harm, caught in time", "Minor harm", "Serious harm", "Death")
AREAS = (
    "Doctor",
    "Nursing",
    "Reception",
    "Waiting time",
    "Tests and scans",
    "Pharmacy",
    "Billing",
    "Cleanliness",
    "Other",
)
ANSWER_DAYS = 3
MAX_WAITING = 5


def names(plan):
    return {
        k: r["name"]
        for k, r in plan.get("items", {}).items()
        if r["kind"] == "facility" and r["active"]
    }


def managed(actor, plan):
    return {k: v for k, v in names(plan).items() if allow(actor, "directory.manage", k)}


def enter(actor, plan, site, kind, change=False):
    """Anyone may report an incident. Who may read depends on the kind of entry."""
    check(site in names(plan), "Facility unavailable.", 403)
    if kind == LEGAL:
        allowed = actor["role"] in CARE or site in managed(actor, plan)
    elif kind == DISEASE:
        allowed = actor["role"] in CLINICIANS or site in managed(actor, plan)
    else:
        allowed = change or site in managed(actor, plan)
    check(allowed, "You do not have access to this list.", 403)


def past(value, now):
    """A time in India that has already happened."""
    text = string(value, 16)
    try:
        when = datetime.strptime(text, "%Y-%m-%dT%H:%M")
    except ValueError:
        require(False, "Choose a valid date and time.")
    require(
        when <= now.replace(tzinfo=None) + timedelta(minutes=5),
        "Choose a time that has already passed.",
    )
    return text


def summary(c):
    return {
        k: c.get(k, "")
        for k in (
            "id",
            "number",
            "kind",
            "type",
            "category",
            "status",
            "label",
            "at",
            "updated",
            "revision",
            "urgent",
            "owner",
            "ownerName",
            "rating",
            "due",
            "certainty",
            "doctor",
        )
        if k in c or k not in ("certainty", "doctor")
    }


def save(tx, c, by, action, now, note=""):
    c["revision"] += 1
    c["updated"] = now.isoformat()
    c["events"].append(dict(action=action, by=by, at=c["updated"], note=note))
    row = summary(c)
    group = c["kind"] + "-" + c["facility"]
    publish(tx, "safety-" + group, c, row)
    waiting = tx.get("safety-open-" + group, {})
    if c["status"] in DONE:
        waiting.pop(c["id"], None)
    else:
        waiting[c["id"]] = row
    tx.put("safety-open-" + group, waiting)
    tx.put("safety-" + c["id"], c)


def blank(kind, site, now, **fields):
    key = uid()
    return dict(
        id=key,
        number=PREFIX[kind] + key[:6].upper(),
        kind=kind,
        facility=site,
        at=now.isoformat(),
        revision=0,
        events=[],
        **fields,
    )


def chart(tx, actor, site, now, d):
    """An optional chart: the doctor's own visit, or a search confirmed by its code."""
    if d.get("encounter"):
        row = encounters.owned(tx, actor, d["encounter"], now)
        check(row["facility"] == site, "Choose a visit at this facility.", 403)
        return tx.get(record_key(row["patient"]))
    if not d.get("patientId"):
        return None
    p = tx.get(record_key(ref(d["patientId"])))
    check(
        p and string(d.get("identity"), 6).upper() == p["id"][-6:].upper(),
        "Check the last six characters of the chart number.",
    )
    return p


def attach(tx, c, p):
    c.update(patient=p["id"], label=p["name"])
    if c["kind"] == LEGAL:
        # Every team sees the label on the chart. Details stay in the register.
        p.setdefault("legal", {})[c["id"]] = c["number"]
        tx.put(record_key(p["id"]), p)


def start_legal(tx, actor, site, now, d):
    category = d.get("category")
    require(category in CASES, "Choose the type of case.")
    p = chart(tx, actor, site, now, d)
    about = string(d.get("about", ""), 120, True)
    require(p or about, "Choose the chart, or describe the unidentified person.")
    injuries = string(d.get("injuries", ""), 2000, True)
    require(
        not injuries or actor["role"] in CLINICIANS,
        "Only a doctor records the injuries.",
    )
    c = blank(
        LEGAL,
        site,
        now,
        category=category,
        status="Police not informed",
        urgent=True,
        label=about,
        about=about,
        happened=past(d["happened"], now) if d.get("happened") else "",
        place=string(d.get("place", ""), 200, True),
        broughtBy=string(d.get("broughtBy"), 200),
        injuries=injuries,
    )
    if p:
        attach(tx, c, p)
    return c


def start_incident(tx, actor, site, now, d):
    category, harm = d.get("category"), d.get("harm")
    require(category in INCIDENTS and harm in HARM, "Choose what happened and harm.")
    p = chart(tx, actor, site, now, d)
    return blank(
        INCIDENT,
        site,
        now,
        category=category,
        harm=harm,
        status="Reported",
        urgent=harm in HARM[2:],
        label=p["name"] if p else "",
        patient=p["id"] if p else "",
        happened=past(d.get("happened"), now),
        place=string(d.get("place"), 120),
        text=string(d.get("text"), 2000),
        action=string(d.get("action", ""), 1000, True),
        reporter=actor["id"],
        reportedBy=actor["name"],
    )


def start_feedback(tx, site, now, d, label, **source):
    type_, area = d.get("type"), d.get("area")
    require(
        type_ in ("Feedback", "Complaint") and area in AREAS,
        "Choose the type and what it is about.",
    )
    rating = integer(d["rating"], 5) if d.get("rating") else 0
    c = blank(
        FEEDBACK,
        site,
        now,
        type=type_,
        category=area,
        status="Open",
        urgent=type_ == "Complaint",
        label=label,
        rating=rating,
        text=string(d.get("text"), 2000),
        due=str(now.date() + timedelta(days=ANSWER_DAYS)),
        **source,
    )
    key = f"feedback-score-{site}-{str(now.date())[:7]}"
    score = tx.get(key, dict(rated=0, total=0, complaints=0, received=0))
    score["received"] += 1
    score["complaints"] += type_ == "Complaint"
    score["rated"] += bool(rating)
    score["total"] += rating
    tx.put(key, score)
    return c


def report(tx, actor, site, now, kind, d):
    if kind == DISEASE:
        from backend.safety import diseases

        p = chart(tx, actor, site, now, d)
        c = diseases.start(tx, actor, site, now, d, p)
        tx.put(record_key(p["id"]), p)
        return c
    if kind == LEGAL:
        c = start_legal(tx, actor, site, now, d)
    elif kind == INCIDENT:
        c = start_incident(tx, actor, site, now, d)
    else:
        c = start_feedback(
            tx,
            site,
            now,
            d,
            string(d.get("name", ""), 80, True) or "Name not given",
            phone=string(d.get("phone", ""), 24, True),
            takenBy=actor["name"],
        )
    save(tx, c, actor["name"], "Opened", now)
    return c


def slip(c):
    """What the patient sees of their own message."""
    return {
        k: c[k]
        for k in ("id", "number", "type", "category", "text", "rating", "at", "status")
    } | dict(reply=c.get("reply", ""), updated=c.get("updated", c["at"]))


def mine(tx, account):
    return tx.get("feedback-" + account, {"items": []})["items"]


def from_portal(tx, p, actor, now, d):
    """Feedback from the patient's own portal, to one facility."""
    check(actor.get("scope") in ("Patient", "Family"), "Not authorized.", 403)
    places = names(tx.get(DIRECTORY_KEY, {}))
    site = ref(d.get("facility")) if d.get("facility") else ""
    if not site and len(places) == 1:
        (site,) = places
    require(site in places, "Choose the facility.")
    items = mine(tx, actor["id"])
    check(
        sum(x["status"] != "Closed" for x in items) < MAX_WAITING,
        "The clinic still has to answer your earlier messages.",
    )
    c = start_feedback(
        tx,
        site,
        now,
        d,
        p["name"],
        patient=p["id"],
        account=actor["id"],
        phone=p["phone"] if d.get("contact") is True else "",
    )
    save(tx, c, "Patient portal", "Opened", now)
    tx.put("feedback-" + actor["id"], dict(items=[slip(c), *items][:50]))
    return c


def available(c, actor, plan):
    manager = c["facility"] in managed(actor, plan)
    if c["status"] in DONE:
        return ["reopen"] if manager else []
    if c["kind"] == DISEASE:
        return ["reported", "not-needed", "comment"]
    if c["kind"] == LEGAL:
        actions = ["record"]
        if c["status"] == "Police not informed":
            actions.insert(0, "inform")
        if not c.get("patient"):
            actions.append("identify")
        if actor["role"] in CLINICIANS:
            actions += ["injuries", "close"]
        return actions
    return ["take", "comment", "close"] if manager else []


def change(tx, actor, plan, site, now, action, d):
    c = tx.get("safety-" + ref(d.get("id")))
    check(c and c["facility"] == site, "Entry unavailable.", 404)
    enter(actor, plan, site, c["kind"])
    check(
        c["revision"] == d.get("revision"),
        "This entry changed. Review the latest version.",
    )
    check(action in available(c, actor, plan), "Action unavailable at this stage.", 403)
    note = ""
    if action == "inform":
        c["police"] = dict(
            station=string(d.get("station"), 120),
            officer=string(d.get("officer", ""), 120, True),
            reference=string(d.get("reference", ""), 80, True),
            at=past(d.get("at"), now),
            by=actor["name"],
        )
        c.update(status="Police informed", urgent=False)
        note = " · ".join(
            filter(None, [c["police"]["station"], c["police"]["reference"]])
        )
    elif action == "record":
        require(d.get("what") in RECORDS, "Choose what was done.")
        note = d["what"] + " · " + string(d.get("text"), 500)
    elif action == "identify":
        p = chart(tx, actor, site, now, d)
        require(p, "Choose the chart.")
        attach(tx, c, p)
        note = "Was: " + c["about"]
    elif action == "injuries":
        # Earlier wording stays in the history, as a court may ask for it.
        note = "Earlier: " + c["injuries"] if c["injuries"] else ""
        c["injuries"] = string(d.get("injuries"), 2000)
    elif action == "reported":
        c["sent"] = dict(
            to=string(d.get("to"), 120),
            reference=string(d.get("reference", ""), 80, True),
            at=past(d.get("at"), now),
            by=actor["name"],
        )
        c.update(status="Sent", urgent=False)
        note = " · ".join(filter(None, [c["sent"]["to"], c["sent"]["reference"]]))
    elif action == "not-needed":
        note = string(d.get("reason"), 500)
        c.update(status="Not needed", urgent=False)
    elif action == "take":
        c.update(owner=actor["id"], ownerName=actor["name"], status="In review")
    elif action == "comment":
        note = string(d.get("text"), 1000)
    elif action == "reopen":
        note = string(d.get("reason"), 500)
        c["status"] = (
            ("Police informed" if c.get("police") else "Police not informed")
            if c["kind"] == LEGAL
            else "To report"
            if c["kind"] == DISEASE
            else "In review"
        )
    elif action == "close":
        note = finish(c, d)
        c.update(status="Closed", urgent=False)
    save(tx, c, actor["name"], action, now, note)
    if c.get("account") and action in ("take", "close", "reopen"):
        box = tx.get("feedback-" + c["account"], {"items": []})
        find(box["items"], c["id"]).update(slip(c))
        tx.put("feedback-" + c["account"], box)
        if action == "close":
            notify(tx, c["patient"], "update", now)
    return c


def finish(c, d):
    if c["kind"] == LEGAL:
        return string(d.get("reason"), 500)
    if c["kind"] == INCIDENT:
        c["cause"] = string(d.get("cause"), 1000)
        c["prevention"] = string(d.get("prevention"), 1000)
        return ""
    if c.get("account"):
        c["reply"] = string(d.get("reply"), 1000)
        return ""
    return string(d.get("reply"), 1000)


def scores(tx, site, now):
    result = []
    year, month = now.year, now.month
    for _ in range(3):
        name = f"{year}-{month:02}"
        row = tx.get(f"feedback-score-{site}-{name}")
        if row:
            result.append(
                dict(
                    month=name,
                    received=row["received"],
                    complaints=row["complaints"],
                    rated=row["rated"],
                    average=round(row["total"] / row["rated"], 1)
                    if row["rated"]
                    else None,
                )
            )
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return result


def read(tx, actor, plan, now, action, d):
    from backend.safety import diseases, implants

    if action == "home":
        return dict(
            staff=actor,
            sites=names(plan),
            managed=list(managed(actor, plan)),
            care=actor["role"] in CARE,
            clinician=actor["role"] in CLINICIANS,
            choices=dict(
                cases=CASES,
                records=RECORDS,
                incidents=INCIDENTS,
                harm=HARM,
                areas=AREAS,
                diseases=[x for x in diseases.CONDITIONS if x in diseases.SEPARATE],
                mri=list(implants.MRI),
                sides=list(implants.SIDES),
            ),
        )
    site = ref(d.get("facility"))
    if action == "detail":
        c = tx.get("safety-" + ref(d.get("id")))
        check(c and c["facility"] == site, "Entry unavailable.", 404)
        enter(actor, plan, site, c["kind"])
        result = {
            k: v
            for k, v in c.items()
            if k not in ("page", "account", "reporter", "patient", "facility", "doctor")
        }
        if actor["role"] == "Reception":
            result.pop("injuries", None)
            result["events"] = [
                dict(e, note="") if e["action"] == "injuries" else e
                for e in c["events"]
            ]
        result["fromPortal"] = bool(c.get("account"))
        result["chart"] = c["patient"][-6:].upper() if c.get("patient") else ""
        result["actions"] = available(c, actor, plan)
        return result
    if action == "visits":
        check(
            actor["role"] in CLINICIANS and site in names(plan), "Not authorized.", 403
        )
        return dict(items=encounters.choices(tx, actor, site))
    kind = d.get("kind")
    require(kind in PREFIX, "Choose a list.")
    enter(actor, plan, site, kind)
    group = kind + "-" + site
    if action == "list":
        rows = tx.get("safety-open-" + group, {}).values()
        result = dict(items=sorted(rows, key=lambda r: (not r["urgent"], r["at"])))
        if kind == FEEDBACK:
            result["scores"] = scores(tx, site, now)
        if kind == DISEASE:
            result["weeks"] = diseases.weeks(tx, site, now)
        return result
    check(action == "history", "Unsupported action.", 422)
    return listing(tx, "safety-" + group, integer(d.get("page", -1), 100000, -1))


def pending(tx, actor, plan, now, add, locate):
    today = str(now.date())
    places = names(plan)
    managing = managed(actor, plan)
    for site, name in places.items():
        rows = []
        if actor["role"] in (*CLINICIANS, "Reception"):
            rows += [
                (r, "Inform the police about a case")
                for r in tx.get(f"safety-open-{LEGAL}-{site}", {}).values()
                if r["status"] == "Police not informed"
            ]
        if site in managing or actor["role"] in CLINICIANS:
            rows += [
                (r, "Report a disease to the health department")
                for r in tx.get(f"safety-open-{DISEASE}-{site}", {}).values()
                if site in managing or r.get("doctor") == actor["id"]
            ]
        if site in managing:
            for kind, title in (
                (INCIDENT, "Review an incident"),
                (FEEDBACK, "Answer patient feedback"),
            ):
                rows += [
                    (r, title)
                    for r in tx.get(f"safety-open-{kind}-{site}", {}).values()
                    if not r["owner"] or r["owner"] == actor["id"]
                ]
        if not rows:
            continue
        locate(site, name)
        for r, title in rows:
            due = r["due"] or r["at"][:10]
            add(
                "safety",
                r["id"],
                title,
                r["label"] or r["category"],
                actor["name"],
                due,
                r["urgent"],
                r["number"] + " · " + r["category"],
                escalated=due < today,
            )
