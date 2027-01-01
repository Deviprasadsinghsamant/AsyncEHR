"""Server-owned outpatient form packs. Published settings apply to future starts."""

from copy import deepcopy
from uuid import uuid4

from backend.auth.permissions import CLINICIANS, require_access
from backend.clinical import continuity
from backend.clinical.records import record_key, ref, string
from backend.facilities.bootstrap import stable
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import clinic, default_id
from backend.scheduling.queue import check

GENERAL = {
    "symptomCourse": "Symptoms and course",
    "systemsReview": "Review of systems",
    "systemsExam": "Examination by system",
    "problems": "Problem list",
}
# Extra headings for the common outpatient form: (notes, examination). They are drafts
# until a doctor in the clinic reviews and publishes them. PRIVATE headings are kept out of
# the visit record. See private.py.
DETAILED = {
    "Paediatrics": (
        {
            "guardian": "Accompanied by (name and relationship)",
            "childHistory": "Birth, feeding and diet history",
            "immunisations": "Immunisation history and its source",
            "development": "Development and school",
        },
        {
            "growth": "Weight and height, with units and dates",
            "childExam": "Examination by system",
        },
    ),
    "Orthopaedics": (
        {
            "injury": "Injury or onset, and how it happened",
            "function": "Effect on movement, work and daily activity",
        },
        {
            "region": "Body region and side (left, right or both)",
            "movement": "Range of movement, with units",
            "neurovascular": "Nerve and circulation findings",
            "imagingReviewed": "Imaging reviewed, with dates",
        },
    ),
    "Ophthalmology": (
        {
            "visionHistory": "Vision symptoms and eye history",
            "correction": "Glasses or contact lenses used",
        },
        {
            "rightEye": "Right eye findings",
            "leftEye": "Left eye findings",
            "eyeMethod": "Measurement method and units",
        },
    ),
    "ENT": (
        {"entHistory": "Ear, nose and throat symptoms, with side"},
        {
            "rightEar": "Right ear findings",
            "leftEar": "Left ear findings",
            "noseExam": "Nose and sinuses",
            "throatExam": "Throat and neck",
        },
    ),
    "Dermatology": (
        {
            "skinCourse": "Skin symptoms, onset and spread",
            "skinTriggers": "Triggers, contacts and earlier treatment",
        },
        {
            "skinSites": "Body sites and side",
            "lesions": "Lesion description and size",
        },
    ),
    "Cardiology": (
        {
            "cardiacSymptoms": "Symptoms and exercise tolerance",
            "cardiacRisk": "Risk factors and family history",
        },
        {
            "cardiacExam": "Cardiovascular examination",
            "cardiacTests": "Investigations reviewed, with dates and source",
        },
    ),
    "Obstetrics and gynaecology": (
        {
            "menstrual": "Menstrual history and last period date",
            "pregnancyCare": "Current pregnancy, with dates and concerns",
            "womenPrivate": "Private history, including past pregnancies or safety at home",
        },
        {
            "obstetricExam": "Pregnancy findings, with dates and units",
            "womenExam": "Examination findings, with consent and chaperone",
        },
    ),
    "Mental health": (
        {
            "mentalShared": "Symptoms the care team needs to know",
            "mentalRisk": "Safety concerns and agreed safety plan",
            "mentalPrivate": "Private history",
        },
        {
            "mentalState": "Mental state examination",
            "therapyNotes": "Therapy notes",
        },
    ),
}
PRIVATE = {
    "womenPrivate",
    "womenExam",
    "mentalPrivate",
    "mentalState",
    "therapyNotes",
}
SUMMARY = ("complaint", "exam", "assessment", "plan", "advice", "followUp")
COMMON = {
    "id",
    "owner",
    "at",
    "entry",
    "previousDraft",
    "templateRevision",
    "history",
    "allergies",
    "current",
    "rx",
    "tests",
    "teeth",
    "treatment",
    "specialtyFields",
    "instructions",
    "carePlan",
    "reviewVisit",
    "patientFields",
    "orderDetails",
    "packages",
    "diagnoses",
    "referral",
    "estimate",
    "profileBase",
    "intakeRevision",
    "profileResolution",
    *SUMMARY,
}


def pack(specialty):
    tenant = clinic.get() or default_id()
    for name, kind in (("General medicine", "general"), ("Dentistry", "dental")):
        if specialty == stable(tenant, "specialty/" + name):
            return kind
    return None


def detailed(specialty):
    """The name of the extra headings available for a specialty, if any."""
    tenant = clinic.get() or default_id()
    for name in DETAILED:
        if specialty == stable(tenant, "specialty/" + name):
            return name
    return None


def headings(name):
    notes, exam = DETAILED[name]
    return {**notes, **exam}


def build(kind, revision=1, voice=True, tests_first=False):
    pages = ["notes", "assessment"]
    if kind == "dental":
        pages += ["treatment", "teeth"]
    pages += (
        ["investigations", "prescription"]
        if tests_first
        else ["prescription", "investigations"]
    )
    return dict(
        kind=kind,
        revision=revision,
        pages=pages,
        fields={**GENERAL, **continuity.REVIEW_FIELDS} if kind == "general" else {},
        reviewDefault=False,
        voice=voice,
        requiredOnSign=["complaint"],
        printVersion=1,
        summary=list(SUMMARY),
    )


def template(plan, service):
    item = plan["items"][service]
    current = plan.get("forms", {}).get(service)
    kind = pack(item["specialty"])
    if current and current.get("specialty") == item["specialty"]:
        return deepcopy(current)
    return dict(
        build(
            kind or "unpublished",
            revision=(current or {}).get("revision", 0) + 1,
            voice=bool(kind),
        ),
        specialty=item["specialty"],
    )


def publish(tx, actor, plan, data, now):
    uid = ref(data.get("service"))
    service = plan["items"].get(uid, {})
    check(
        service.get("kind") == "service" and service["active"],
        "Choose an active service.",
    )
    require_access(actor, "directory.manage", service["facility"])
    check(actor["role"] in CLINICIANS, "A clinical publisher is required.", 403)
    kind = pack(service["specialty"])
    check(
        (kind == "dental") == (actor["role"] == "Dentist"),
        "Publish only a supported pack in your discipline.",
        403,
    )
    previous = template(plan, uid)
    check(
        set(data)
        <= {
            "service",
            "revision",
            "voice",
            "testsFirst",
            "reviewDefault",
            "restore",
            "enabled",
            "detailed",
            "action",
            "request_id",
        },
        "Unexpected form configuration.",
        422,
    )
    key = "form-version-" + uid + "-"
    if data.get("restore"):
        check(type(data["restore"]) is int, "Invalid revision.", 422)
        config = tx.get(key + str(data["restore"]))
        check(
            config and config.get("specialty") == service["specialty"],
            "Revision unavailable.",
        )
        updated = deepcopy(config)
        updated["revision"] = previous["revision"] + 1
    else:
        check(
            type(data.get("voice")) is bool and type(data.get("testsFirst")) is bool,
            "Select form settings.",
            422,
        )
        enabled = data.get("enabled", bool(kind))
        check(
            type(enabled) is bool and (kind != "dental" or enabled),
            "Invalid pack selection.",
            422,
        )
        selected = (kind or "generic") if enabled else "unpublished"
        updated = dict(
            build(
                selected,
                previous["revision"] + 1,
                data["voice"] and selected in ("general", "dental"),
                data["testsFirst"],
            ),
            specialty=service["specialty"],
        )
        review = data.get("reviewDefault", False)
        check(
            type(review) is bool and (not review or kind == "general"),
            "Choose a supported visit default.",
            422,
        )
        updated["reviewDefault"] = review
        extra = data.get("detailed", False)
        name = detailed(service["specialty"])
        check(
            type(extra) is bool and (not extra or (name and selected == "generic")),
            "This specialty has no extra headings.",
            422,
        )
        if extra:
            updated.update(
                specialtyForm=name,
                fields=headings(name),
                # Firestore does not keep the order of a map, only of a list.
                order=list(headings(name)),
                examFields=list(DETAILED[name][1]),
                private=[k for k in headings(name) if k in PRIVATE],
            )
    if (
        previous["revision"] == 1
        or plan.get("forms", {}).get(uid, {}).get("specialty") != service["specialty"]
    ):
        tx.put(key + str(previous["revision"]), previous)
    tx.put(key + str(updated["revision"]), updated)
    plan.setdefault("forms", {})[uid] = updated
    return updated


def pin(tx, row):
    plan = tx.get(DIRECTORY_KEY)
    form = template(plan, row["service"])
    row["form"] = form
    row["tariff"] = plan["items"][row["service"]].get("fee")
    row["directoryRevision"] = plan["revision"]
    rollout = plan.get("operations", {}).get(row["facility"], {})
    if rollout.get("enabled") and not rollout.get("paused"):
        from backend.operations.common import book

        row["operations"] = True
        rate = next(
            (
                x
                for x in book(tx, row["facility"])["items"].values()
                if x.get("service") == row["service"] and x["active"]
            ),
            None,
        )
        if rate:
            row["consultationPrice"] = rate
            row["tariff"] = rate["price"]
    row["dental"] = form["kind"] == "dental" and row["dental"]
    row["profileBase"] = deepcopy(tx.get(record_key(row["patient"]))["profile"])


def privileged(tx, row, actor, now, sign=False, demo=False):
    plan = tx.get(DIRECTORY_KEY)
    duty = plan["items"][row["assignment"]]
    person = plan["items"].get(duty["practitioner"], {})
    check(
        not person.get("validThrough") or person["validThrough"] >= str(now.date()),
        "Credential expired.",
        403,
    )
    check(
        not duty.get("end") or duty["end"] >= str(now.date()),
        "This duty has expired.",
        403,
    )
    check(
        not duty.get("leaveFrom")
        or not duty["leaveFrom"] <= str(now.date()) <= duty["leaveThrough"],
        "Duty is on leave.",
        403,
    )
    form = row.get("form")
    if not form:
        check(
            row.get("dental"),
            "Older unsigned note. Start a new visit to use a published form.",
            403,
        )
        return
    kind = form["kind"]
    check(
        (kind in ("general", "generic") and actor["role"] == "Doctor")
        or (kind == "dental" and actor["role"] == "Dentist"),
        "This service requires a published form and an authorised clinician.",
        403,
    )
    if sign and kind in ("general", "generic"):
        check(
            demo or actor.get("registration"),
            "Ask the organisation to record your medical registration before signing.",
            403,
        )


def extend(tx, row, d, result, now):
    form = row.get("form")
    if not form:
        return
    check(not set(d) - COMMON, "Unsupported consultation field.", 422)
    check(
        d.get("templateRevision", 1) == form["revision"],
        "This form revision has changed.",
    )
    extras = d.get("specialtyFields", {})
    check(
        isinstance(extras, dict) and set(extras) <= set(form["fields"]),
        "Unknown specialty field.",
        422,
    )
    check(
        form["kind"] == "dental" or not (result["teeth"] or result.get("treatment")),
        "Dental sections are unavailable for this service.",
        422,
    )
    result["specialtyFields"] = {k: string(v, 1200, True) for k, v in extras.items()}
    if d.get("reviewVisit"):
        check(
            form["kind"] == "general"
            and "intervalChanges" in form["fields"]
            and d["reviewVisit"] is True,
            "Unsupported follow-up template.",
            422,
        )
        result["reviewVisit"] = True
    if d.get("carePlan") is not None:
        result["carePlan"] = continuity.save(tx, row, d["carePlan"], now)
    selected = d.get(
        "patientFields",
        list(SUMMARY) if row["dental"] else ["complaint", "advice", "followUp"],
    )
    check(
        isinstance(selected, list)
        and all(k in SUMMARY for k in selected)
        and len(set(selected)) == len(selected),
        "Invalid summary sections.",
        422,
    )
    if row.get("operations"):
        from backend.operations.diagnostics import details

        details(tx, row, d, result)
    result["patientFields"] = selected
    result["templateRevision"] = form["revision"]
    result["intakeRevision"] = tx.get("intake-" + row["id"], {}).get("revision", 0)
    if d.get("referral"):
        from backend.scheduling.roster import roster

        r = d["referral"]
        check(isinstance(r, dict), "Select a referral.", 422)
        target = roster(tx, now.date(), {"role": "Reception"}).get(ref(r.get("to")))
        check(
            target
            and target["facility"] == row["facility"]
            and target["providerId"] != row["owner"]
            and target["state"] == "Active",
            "Select another active clinician at this site.",
        )
        check(
            template(tx.get(DIRECTORY_KEY), target["service"])["kind"] != "unpublished",
            "Select a published referral service.",
        )
        from backend.clinical.records import as_date

        due = as_date(r.get("due"))
        check(due >= now.date(), "Referral deadline has passed.")
        result["referral"] = dict(
            to=target["id"],
            receiver=target["providerId"],
            recipient=target["label"],
            reason=string(r.get("reason"), 1000),
            request=string(r.get("request"), 500),
            due=str(due),
        )
    if d.get("estimate"):
        from backend.clinical.records import integer, rows

        result["estimate"] = [
            dict(
                name=string(r.get("name"), 100),
                amount=integer(r.get("amount"), 100000000, 0),
            )
            for r in rows(d["estimate"], 20)
        ]


def attach(tx, row, chart, actor, now):
    from backend.scheduling.roster import roster

    form = row.get("form")
    plan = tx.get(DIRECTORY_KEY)
    intake = tx.get("intake-" + row["id"], {})
    chart.update(
        form=form,
        tariff=row.get("tariff"),
        draft=row["draft"],
        encounter=row["id"],
        facility=row["facility"],
        signed=row.get("signed", False),
        pending=intake.get("pending", []),
        observations=intake.get("values", []),
        intakeRevision=intake.get("revision", 0),
        intakeReason=intake.get("bypass"),
        duty=row["serviceName"],
        location=row["roomName"],
        clinician=actor["name"],
        referralFrom=row.get("referralFrom"),
        targets=[
            dict(id=l["id"], label=l["label"])
            for l in roster(tx, now.date(), {"role": "Reception"}).values()
            if l["facility"] == row["facility"]
            and l["providerId"] != actor["id"]
            and l["state"] == "Active"
            and template(plan, l["service"])["kind"] != "unpublished"
        ],
    )
    if row.get("operations"):
        from backend.operations.common import book

        chart["services"] = [
            {
                k: v[k]
                for k in ("name", "code", "category", "requirements", "department")
            }
            for v in book(tx, row["facility"])["items"].values()
            if v["active"] and v["category"] not in ("Consultation", "Package")
        ]
        from backend.billing import packages

        chart["packages"] = packages.offered(book(tx, row["facility"])["items"])
        from backend.operations import alerts

        chart["orderAlerts"] = alerts.context(
            tx, tx.get(record_key(row["patient"])), now
        )
    from backend.safety import diseases

    chart["reporting"] = diseases.hints()
    continuity.attach(tx, row, chart)
    chart["escalation"] = intake.get("escalation")
    chart["documents"] = row.get("documents", [])
    chart["grants"] = tx.get(record_key(row["patient"]))["grants"]
    if row.get("referralFrom"):
        source = tx.get("referral-" + row["referralFrom"])
        if source and source["receiver"] == actor["id"]:
            chart["referralDetails"] = {
                k: source[k] for k in ("reason", "request", "due")
            }
    chart["profileChanged"] = bool(
        row.get("profileBase") is not None and row["profileBase"] != chart["profile"]
    )


def finalise(tx, row, p, actor, d, now, demo):
    privileged(tx, row, actor, now, True, demo)
    intake = tx.get("intake-" + row["id"], {})
    draft = p["draft"]
    check(
        draft and draft.get("intakeRevision", 0) == intake.get("revision", 0),
        "Observations changed. Review the latest intake.",
    )
    check(
        not intake.get("pending") and not intake.get("escalation"),
        "Acknowledge flagged observations before signing.",
    )
    check(
        row.get("profileBase", p["profile"]) == p["profile"],
        "Shared history or allergies changed. Reconcile before signing.",
    )
    if row.get("form"):
        draft["tariff"] = row.get("tariff")
        draft["signedForm"] = row["form"]
        draft["observations"] = intake.get("values", [])
        draft["acknowledgements"] = intake.get("acknowledgements", [])
        draft["intakeBypass"] = intake.get("bypass", "")
        draft["credentials"] = actor.get("registration", "DEMO ONLY" if demo else "")
        draft["serviceName"] = row["serviceName"]
        draft["site"] = row["facilityName"]
        if row.get("referralFrom"):
            draft["referralFrom"] = row["referralFrom"]
        if row.get("operations"):
            from backend.operations.diagnostics import create

            create(tx, row, p, draft, actor, now)
            return
        draft["requests"] = [
            dict(id=uuid4().hex, name=test, status="Requested")
            for test in draft.get("tests", [])
        ]
