"""Role-filtered clinical, billing and patient portal services."""

from uuid import uuid4

from fastapi import HTTPException

from backend.admin.subscription import check_intake, policy
from backend.auth.jobs import clinician
from backend.auth.permissions import CLINICIANS
from backend.auth.portal import grant, portal_actor
from backend.auth.staff import authenticate, digest
from backend.billing.ledger import bill, close_day, day_view
from backend.clinical import (
    continuity,
    dictation,
    forms,
    library,
    metrics,
    privacy,
    private,
    progress,
    referrals,
)
from backend.clinical.records import (
    DENTIST,
    FINANCIAL,
    Batch,
    as_date,
    catalogue,
    change_catalogue,
    check,
    check_revision,
    clinical_draft,
    document,
    find,
    image_record,
    integer,
    issue,
    link_visit,
    phone_index,
    record_key,
    ref,
    register,
    require,
    sign,
    string,
)
from backend.clinical.tasks import resolve_task, task
from backend.documents import reports
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.pharmacy import counter as pharmacy
from backend.safety import implants
from backend.scheduling import calendar, encounters
from backend.scheduling.availability import availability, publish, reserve
from backend.scheduling.queue import Command, empty_live, execute, today


def audit(tx, actor, action, patient, now, target=""):
    item = dict(
        actor=actor["id"],
        action=action,
        patient=patient,
        at=now.isoformat(),
        target=target,
    )
    if "post" in actor:
        # Which of their jobs this person was doing.
        item["job"] = actor["role"]
    tx.put("audit-" + uuid4().hex, item)
    if patient:
        key = "access-" + patient
        log = tx.get(key, {"recent": []})
        log["recent"] = [item] + log["recent"][:49]
        tx.put(key, log)


def treated(item, actor):
    """A doctor who also runs the desk reads what they wrote themselves, and every
    record when no other doctor works at the clinic."""
    if not clinician(actor):
        return False
    # Older timeline entries carry only the author's name.
    mine = (
        item["actor"] == actor["id"]
        if "actor" in item
        else item.get("author") == actor["name"]
    )
    return mine or bool(actor.get("sole"))


FOR_DOCTORS = (
    "Visit",
    "Specialty summary",
    "Procedure",
    "Summary",
    "Discharge",
    "Referral outcome",
    "Referral letter",
    "Transfer letter",
    "Referral received",
    "Referral reply",
    "Imported summary",
    "Prescription",
    "Pharmacy bill",
    "Pharmacy credit note",
    "Image",
    "Report",
    "Result",
    "Addendum",
    private.KIND,
)


def visible(item, actor):
    if item.get("authorOnly") and actor["role"] != "Patient":
        return private.readable(item, actor)
    if actor["role"] == "Doctor":
        return item["kind"] in FOR_DOCTORS
    if actor["role"] == DENTIST:
        return True
    if actor["role"] == "Reception":
        return item["kind"] in FINANCIAL or (
            item["kind"] in FOR_DOCTORS and treated(item, actor)
        )
    scope = actor["scope"]
    if item.get("patientOnly") and scope != "Patient":
        return False
    return item["released"] and (
        scope in ("Patient", "Family")
        or (scope == "Billing" and item["kind"] in FINANCIAL)
    )


def patient_view(tx, p, actor):
    result = {
        k: p[k]
        for k in ("id", "name", "dob", "phone", "version", "age", "ageAt")
        if k in p
    }
    if actor.get("scope") == "Patient":
        result["card"] = p.get("card", "")
    result["timeline"] = private.timeline(p["timeline"], actor, visible)
    if actor["role"] == DENTIST or actor.get("scope") == "Patient":
        result["progress"] = progress.view(p, actor["role"] == DENTIST, today())
    if actor.get("scope") != "Billing":
        result["appointments"] = list(p["appointments"].values())
    if actor["role"] == DENTIST:
        result.update({k: p[k] for k in ("profile", "draft", "findings", "grants")})
    if actor["role"] == "Doctor":
        result.update(
            profile=p["profile"], findings=[], progress=progress.view(p, True, today())
        )
    if actor["role"] in ("Doctor", DENTIST):
        result["lastTreatment"] = p.get("lastTreatment")
        result["aiAllowed"] = dictation.permitted(p)
        result["aiScope"] = dictation.scope()
        result["reports"] = p.get("reports", [])
        result["legal"] = list(p.get("legal", {}).values())
        result["coded"] = library.earlier(p)
        result["implants"] = implants.carried(p)
    elif actor.get("scope") == "Patient":
        result["delegates"] = privacy.grants(p, today())
        result["reports"] = [
            {
                k: v
                for k, v in row.items()
                if k
                in (
                    "id",
                    "label",
                    "due",
                    "requestedBy",
                    "instructions",
                    "status",
                    "reply",
                    "submitted",
                )
            }
            for row in p.get("reports", [])
        ]
    if actor["role"] == "Patient":
        result["personal"] = tx.get("personal-" + actor["id"], {"entries": []})[
            "entries"
        ]
        from backend.clinical.tasks import public_request

        result["requests"] = [
            public_request(x)
            for x in tx.get("requests-" + actor["id"], {"items": []})["items"]
        ]
        if tx.get("live", {}).get("outpatientV2"):
            from backend.actions.routing import options
            from backend.safety import register

            if actor["scope"] in ("Patient", "Family"):
                result["implants"] = implants.carried(p)
                result["feedback"] = register.mine(tx, actor["id"])
                result["feedbackAreas"] = list(register.AREAS)

            result["requestSites"] = options(tx, tx.get(DIRECTORY_KEY), today().date())
    return result


def read(tx, actor, cmd, now):
    d = cmd.data
    doctor = actor["role"] in ("Doctor", DENTIST)
    portal = actor["role"] == "Patient"
    action = cmd.action
    if action == "availability":
        return availability(tx, d, actor, now)
    if action == "kpis" and not portal:
        return metrics.dashboard(tx, d, now)
    if action == "home" and not portal:
        live = tx.get("live", empty_live())
        return {
            "staff": actor,
            "voice": doctor and dictation.enabled(),
            "consultationLayout": live.get("consultationLayout", "steps"),
            "today": str(now.date()),
            "multi": bool(live.get("outpatientV2")),
            "wards": bool(
                live.get("outpatientV2") and tx.get(DIRECTORY_KEY, {}).get("wardPilot")
            ),
            "unfinished": list(tx.get("unfinished-" + actor["id"], {}).values())
            if doctor and live.get("outpatientV2")
            else [],
            "active": encounters.current(tx, actor)
            if live.get("outpatientV2")
            else live["active"],
            "clinic": policy(live, now.date())["name"],
            "deliveryIssues": tx.get("inbox", {}).get("deliveryIssues", [])
            if doctor and not live.get("outpatientV2")
            else [],
            "inbox": [
                x
                for x in tx.get("inbox", {}).get("items", [])
                if not live.get("outpatientV2")
                or (x["kind"] == "Report received" and not x.get("order"))
            ]
            if doctor
            else [],
            "report": None
            if d.get("skipLedger")
            else day_view(tx, as_date(d.get("day", str(now.date())))),
        }
    if action == "lookup" and not portal:
        return tx.get(phone_index(string(d.get("phone"), 24)), {"people": []})
    if action == "catalogue" and doctor:
        header = tx.get("catalogue", {"version": 0})
        return (
            catalogue(tx) if header["version"] != cmd.version else {"unchanged": True}
        )
    pid = actor["patient"] if portal else ref(cmd.patient)
    p = tx.get(record_key(pid))
    check(p, "Patient unavailable.", 404)
    if action == "view":
        chart = patient_view(tx, p, actor)
        if actor.get("scope") == "Patient":
            chart["queueEnabled"] = bool(
                tx.get(DIRECTORY_KEY, {}).get("queueVisibility")
            )
        if doctor and tx.get("live", {}).get("outpatientV2"):
            if d.get("entry"):
                row = encounters.owned(tx, actor, d["entry"], now, pid)
                forms.attach(tx, row, chart, actor, now)
            elif (p.get("draft") or {}).get("owner") != actor["id"]:
                chart["draft"] = None
        if portal:
            chart["overview"] = continuity.overview(tx, p, actor, chart, now)
        return dict(chart=chart, staff=actor, today=str(now.date()))
    if action == "access" and doctor:
        return tx.get("access-" + pid, {"recent": []})
    if action == "document":
        doc = document(tx, p, d.get("id"))
        check(visible(doc, actor), "Document unavailable.", 403)
        if doc["kind"] == "Report":
            doc["pages"] = reports.pages(tx, doc)
        if doc["kind"] == private.KIND and doc["authorOnly"] == actor["id"]:
            doc["colleagues"] = private.colleagues(tx, actor)
        return private.present(doc, actor)
    raise HTTPException(403, "Not authorized.")


def write(tx, actor, cmd, now, demo):
    d = cmd.data
    action = cmd.action
    doctor = actor["role"] in ("Doctor", DENTIST)
    portal = actor["role"] == "Patient"
    if action == "consultation-layout":
        check(doctor, "Dentist access required.", 403)
        layout = d.get("layout")
        require(layout in ("steps", "scroll"), "Select a consultation layout.")
        live = tx.get("live", empty_live())
        current = live.get("consultationLayout", "steps")
        check(
            d.get("previous") == current or current == layout,
            "Clinic layout changed on another device. Refresh and retry.",
        )
        if layout != current:
            live["consultationLayout"] = layout
            tx.put("live", live)
        return dict(consultationLayout=layout, target=layout)
    if action == "publish" and not portal:
        return publish(tx, d, actor, now)
    if action == "catalogue-change" and doctor:
        change_catalogue(tx, d, actor)
        return {}
    if action == "review-delivery" and doctor:
        check(
            not tx.get("live", {}).get("outpatientV2"),
            "Open Pending actions to resolve delivery issues.",
            403,
        )
        inbox = tx.get("inbox", {"items": []})
        issues = inbox.get("deliveryIssues", [])
        issue_row = find(issues, ref(d.get("id")))
        issues.remove(issue_row)
        tx.put("inbox", inbox)
        return {
            "patient": issue_row["target"] if issue_row["target"] != "doctor" else ""
        }
    if action == "resolve" and doctor:
        return {"patient": resolve_task(tx, d, actor, now)}
    if action == "close-day" and not portal:
        close_day(tx, d, actor, now)
        return {}
    if action == "register" and doctor:
        check_intake(tx.get("live", empty_live()), now.date())
        p = register(tx, d, actor, now)
        from backend.registration import identity

        identity.apply(tx, p, d)
    else:
        pid = actor["patient"] if portal else ref(cmd.patient)
        p = tx.get(record_key(pid))
        check(p, "Patient unavailable.", 404)
        if not (
            doctor
            and action in ("save", "discard")
            and d.get("entry")
            and tx.get("live", {}).get("outpatientV2")
        ):
            check_revision(p, cmd.version)
    if action in ("book", "reserve", "link"):
        check(
            not p.get("duplicateOf"),
            "Contact registration to use the preferred patient chart.",
        )
    response = {"patient": p["id"]}
    encounter = None
    if doctor and action == "plan-quote" and not d.get("entry") and p.get("draft"):
        check(p["draft"]["owner"] == actor["id"], "Draft unavailable.", 403)
    if (
        doctor
        and action == "plan-quote"
        and d.get("entry")
        and tx.get("live", {}).get("outpatientV2")
    ):
        row = encounters.owned(tx, actor, d["entry"], now, p["id"])
        check(row["dental"], "Dental consultation required.", 403)
        legacy = p.get("draft")
        p["draft"] = row["draft"]
        encounter = row
    if (
        doctor
        and action in ("save", "discard", "sign")
        and tx.get("live", {}).get("outpatientV2")
    ):
        check(not tx.get("live").get("pausedCare"), "Outpatient changes paused.")
        legacy = p.get("draft")
        if d.get("entry"):
            encounter = encounters.owned(tx, actor, d["entry"], now, p["id"])
            check(not encounter.get("signed"), "Visit already signed.", 403)
            forms.privileged(tx, encounter, actor, now)
            if action == "save":
                if d.get("profileResolution") == "reviewed":
                    check_revision(p, cmd.version)
                    encounter["profileBase"] = dict(p["profile"])
                check(
                    d.get("intakeRevision", 0)
                    == tx.get("intake-" + encounter["id"], {}).get("revision", 0),
                    "Intake changed. Refresh observations and review before saving.",
                )
            check(
                encounter["status"] == "In consultation" or encounter["draft"],
                "Start this visit before documenting.",
            )
            p["draft"] = encounter["draft"]
            if p["draft"] and not p["draft"].get("id"):
                p["draft"].update(entry=encounter["id"], owner=encounter["owner"])
            check(
                d.get("previousDraft") == (p["draft"] or {}).get("id", ""),
                "Encounter changed. Reload before editing.",
            )
        else:
            check(
                legacy and legacy["owner"] == actor["id"],
                "Start a visit from your assigned queue first.",
            )
    if portal:
        if action == "reserve":
            response["booking"] = reserve(tx, p, cmd, actor, now)
            if not tx.get("live", {}).get("outpatientV2"):
                notify(tx, "doctor", "incoming", now)
        elif action == "personal" and actor["scope"] in ("Patient", "Family"):
            key = "personal-" + actor["id"]
            entries = tx.get(key, {"entries": []})
            entries["entries"].insert(
                0, dict(text=string(d.get("text"), 2000), at=now.isoformat())
            )
            tx.put(key, entries)
        elif action == "request":
            task(tx, p, d, actor, now)
        elif action == "feedback" and tx.get("live", {}).get("outpatientV2"):
            from backend.safety import register as safety

            safety.from_portal(tx, p, actor, now, d)
        else:
            raise HTTPException(403, "Not authorized.")
        return response

    if action in ("quote", "accept", "invoice", "pay", "refund", "credit"):
        bill(tx, p, action, d, actor, now)
    elif action == "book":
        live = tx.get("live", empty_live())
        require(
            d.get("duration") in (15, 30, 45, 60, 90), "Choose a supported duration."
        )
        booking = Command(
            request_id=cmd.request_id,
            version=live["version"],
            action="book",
            day=as_date(d.get("day")),
            time=string(d.get("time"), 5),
            duration=integer(d.get("duration"), 90),
            visit=string(d.get("visit"), 60),
            name=p["name"],
            phone=p["phone"],
        )
        if live.get("outpatientV2"):
            check(not live.get("pausedCare"), "Outpatient changes paused.")
            check_intake(live, now.date())
            booking.assignment = ref(d.get("assignment"))
            booking.directoryRevision = integer(d.get("directoryRevision"), 1000000000)
            receipt = {
                "record": calendar.schedule(tx, booking, actor, now, p["id"])["id"]
            }
        else:
            receipt = execute(tx.get, tx.put, booking, actor, now, patient=p["id"])
        if "sitting" in d:
            check(doctor, "Dentist required.", 403)
            if not d.get("course"):
                d = dict(d, course=progress.ensure(p, progress.active_plan(p))["id"])
            progress.update(
                p, "link-sitting", dict(d, appointment=receipt["record"]), now
            )
        notify(tx, p["id"], "update", now)
    elif action == "release":
        meta = find(p["timeline"], ref(d.get("id")))
        check(
            visible(meta, actor)
            and not meta.get("accountSite")
            and not meta.get("authorOnly")
            and meta["kind"]
            in FINANCIAL | {"Summary", "Prescription", "Image", "Addendum"},
            "This record cannot be released.",
            403,
        )
        meta["released"] = d.get("release") is True
        if meta["released"]:
            notify(tx, p["id"], "update", now)
    elif not doctor:
        raise HTTPException(403, "Dentist access required.")
    elif action in ("register", "link"):
        if d.get("entry"):
            require(
                action == "register" or d.get("verified") is True,
                "Verify patient identity.",
            )
            link_visit(tx, p, d["entry"])
    elif action in ("share-progress", "track-plan", "sitting-status", "link-sitting"):
        course = progress.update(p, action, d, now)
        response["target"] = course["id"] + (
            "/" + str(d["sitting"])
            if action in ("sitting-status", "link-sitting")
            else ""
        )
        if action == "sitting-status":
            metrics.record_activity(
                tx, now.date(), "sittings" if d["completed"] else "reopened"
            )
            response["target"] += "/done" if d["completed"] else "/reopened"
        if action == "share-progress":
            response["target"] += "/shared" if d["shared"] else "/private"
        if course["shared"]:
            notify(tx, p["id"], "update", now)
    elif action == "plan-quote":
        from backend.clinical.treatment import quote

        quote(tx, p, d, actor, now)
        metrics.record_activity(tx, now.date(), "planQuotes")
    elif action == "ai-permission":
        allow = d.get("enabled")
        require(type(allow) is bool, "Choose a permission setting.")
        if allow:
            check(
                dictation.enabled() and d.get("scope") == dictation.scope(),
                "Processing scope changed. Refresh and review.",
                409,
            )
        scope = (
            dictation.scope()
            if allow
            else dictation.permission(p).get("scope", "voice-v1")
        )
        p.pop(dictation.PERMISSION, None)
        p["aiPermission"] = dict(
            scope=scope if allow else "", at=now.isoformat(), by=actor["id"]
        )
        issue(
            tx,
            p,
            "Consent",
            dict(
                scope="AI dictation and written chart review"
                if scope == "chart-v1"
                else "AI dictation",
                decision="Given" if allow else "Withdrawn",
                evidence="Clinician recorded patient permission"
                if allow
                else "Processing disabled",
            ),
            actor,
            now,
        )
    elif action == "consent":
        decision = d.get("decision")
        require(
            decision in ("Given", "Declined", "Withdrawn")
            and d.get("confirmed") is True,
            "Confirm the consent decision.",
        )
        issue(
            tx,
            p,
            "Consent",
            dict(
                scope=string(d.get("scope"), 200),
                decision=decision,
                evidence=string(d.get("evidence"), 1000),
            ),
            actor,
            now,
        )
    elif action == "request-report":
        response["request"] = reports.request_report(p, d, actor, now)["id"]
        notify(tx, p["id"], "update", now)
    elif action in ("review-report", "cancel-report"):
        check(
            not find(p.get("reports", []), ref(d.get("id"))).get("order"),
            "Use Orders and results for this report.",
            403,
        )
        item = reports.change_report(p, d, actor, now, action)
        if action == "review-report":
            resolve_task(
                tx,
                dict(id=item["task"], reply=item["reply"], state="Closed"),
                actor,
                now,
                True,
            )
        notify(tx, p["id"], "update", now)
    elif action == "save":
        check(
            not p["draft"] or p["draft"]["owner"] == actor["id"],
            "Draft owned by another clinician.",
        )
        p["draft"] = dict(
            **clinical_draft(tx, p, d, encounter),
            owner=actor["id"],
            id=uuid4().hex,
            at=now.isoformat(),
        )
        if encounter:
            forms.extend(tx, encounter, d, p["draft"], now)
        response.update(
            course=(p["draft"].get("treatment") or {}).get("course"),
            draft=p["draft"]["id"],
            saved=p["draft"]["at"],
            version=p["version"] + 1,
        )
    elif action == "discard":
        check(p["draft"] and p["draft"]["owner"] == actor["id"], "Draft unavailable.")
        p["draft"] = None
    elif action == "sign":
        plan = bool((p.get("draft") or {}).get("treatment"))
        if encounter:
            forms.finalise(tx, encounter, p, actor, d, now, demo)
            response.update(continuity.commit(tx, p, encounter, actor, now, d))
            referrals.send(tx, encounter, p["draft"], now)
            previousCount = len(p["timeline"])
        follow_up = (p.get("draft") or {}).get("followUp") or "Review signed visit"
        diagnoses = (p.get("draft") or {}).get("diagnoses", [])
        response["documentId"] = sign(tx, p, d, actor, now, demo)
        opened = library.signed(
            tx, p, diagnoses, encounter["facility"] if encounter else "", actor, now
        )
        if opened:
            response["reports"] = opened
        pharmacy.arrived(
            tx, p, response["documentId"], encounter and encounter["facility"], now
        )
        if d.get("recallDue"):
            recall = task(
                tx,
                p,
                {
                    "kind": "Recall",
                    "text": follow_up,
                    "due": d["recallDue"],
                    "facility": encounter["facility"] if encounter else "",
                    "service": encounter["service"] if encounter else "",
                },
                actor,
                now,
            )
            recall["source"] = response["documentId"]
            response["recall"] = recall["id"]
        if encounter:
            encounter["documents"] = [
                m["id"] for m in p["timeline"][: len(p["timeline"]) - previousCount]
            ]
            response["documents"] = encounter["documents"]
            response["orders"] = encounter.get("orders", [])
        metrics.record_activity(tx, now.date(), "signed")
        if plan:
            metrics.record_activity(tx, now.date(), "signedPlans")
    elif action == "correct":
        target = document(tx, p, d.get("id"))
        require(
            target["kind"]
            in ("Visit", "Prescription", "Summary", "Image", private.KIND)
            and target.get("authorOnly", actor["id"]) == actor["id"],
            "Choose a clinical document.",
        )
        meta = find(p["timeline"], target["id"])
        check(meta["status"] == "Issued", "This document already has a correction.")
        meta["status"] = "Cancelled" if target["kind"] == "Prescription" else "Amended"
        reason = string(d.get("reason"), 1000)
        correction = issue(
            tx,
            p,
            "Addendum",
            dict(original=target["id"], reason=reason),
            actor,
            now,
            meta["released"],
        )
        meta["correction"] = correction["id"]
        if target["kind"] == "Prescription" and pharmacy.withdrawn(tx, target["id"]):
            response["supplied"] = True
        if meta.get("authorOnly"):
            # The reason can repeat private details, so it follows the same rule.
            correction.update(
                authorOnly=meta["authorOnly"], allowed=dict(meta.get("allowed", {}))
            )
        if meta["released"]:
            notify(tx, p["id"], "update", now)
    elif action in private.ACTIONS:
        response["target"] = private.change(tx, p, actor, action, d, now)["id"]
    elif action == "image":
        image_record(tx, p, d, actor, now)
    elif action == "recall":
        task(tx, p, {**d, "kind": "Recall"}, actor, now)
    elif action == "grant":
        response.update(grant(tx, p, d, now))
    elif action == "revoke":
        item = find(p["grants"], ref(d.get("id")))
        privacy.revoke(tx, p, item)
    elif action == "change-contact":
        privacy.change_contact(tx, p, d, actor, now)
    elif action == "reinvite":
        response.update(privacy.reinvite(tx, p, d, now))
    else:
        raise HTTPException(403, "Not authorized.")
    if encounter and action == "plan-quote":
        p["draft"] = legacy
    elif encounter:
        encounter.update(
            draft=p["draft"],
            revision=encounter["revision"] + 1,
            signed=action == "sign",
            updated=now.isoformat(),
        )
        encounters.store_note(tx, encounter)
        p["draft"] = legacy
        if action != "sign":
            response["version"] = cmd.version
            return response
    p["version"] += 1
    tx.put(record_key(p["id"]), p)
    return response


def perform(store, cookie, cmd, portal=False, demo=False, scoped=None):
    now = today()
    if dictation.LEGACY and cmd.action == dictation.LEGACY + "-permission":
        cmd.action = "ai-permission"
    # Clients from the previous release may still send this field. Never fingerprint it.
    if cmd.action == "sign":
        cmd.data.pop("confirmation", None)

    def run(get, put):
        tx = Batch(get)
        actor = (
            portal_actor(tx, cookie, now)
            if portal
            else authenticate(tx.get, cookie, directory=bool(scoped))
        )
        if not portal and "post" in actor and clinician(actor):
            actor["sole"] = (
                sum(
                    m["enabled"] and m["role"] in CLINICIANS
                    for m in tx.get("org-staff", {}).values()
                )
                == 1
            )
        if scoped:
            row = encounters.owned(tx, actor, scoped, now)
            forms.privileged(tx, row, actor, now)
            check(
                cmd.action
                in (
                    "view",
                    "save",
                    "sign",
                    "discard",
                    "catalogue",
                    "catalogue-change",
                    "document",
                    "release",
                    "correct",
                    *private.ACTIONS,
                    "ai-permission",
                    "access",
                    "grant",
                    "revoke",
                    "reinvite",
                ),
                "Unsupported visit action.",
                403,
            )
            check(
                not cmd.patient or cmd.patient == row["patient"],
                "Patient mismatch.",
                403,
            )
            cmd.patient = row["patient"]
            cmd.data["entry"] = scoped
            if cmd.action == "catalogue-change":
                check(
                    cmd.data.get("kind") in ("medicines", "tests")
                    and not any(
                        cmd.data.get(k) for k in ("retire", "activate", "replace")
                    ),
                    "Only new medicines and tests may be added.",
                    403,
                )
            if cmd.action in ("release", "correct"):
                check(
                    cmd.data.get("id") in row.get("documents", []),
                    "Choose an issued document from this visit.",
                    403,
                )
        from backend.features import guards
        from backend.features import policy as features

        guards.chart(tx, cmd, actor, now)
        pid = actor.get("patient", cmd.patient)
        if pid:
            ref(pid)
        if cmd.action in (
            "home",
            "kpis",
            "lookup",
            "catalogue",
            "availability",
            "view",
            "access",
            "document",
        ):
            result = read(tx, actor, cmd, now)
            if cmd.action in ("home", "view"):
                site = ""
                if (
                    cmd.action == "view"
                    and actor["role"] in ("Doctor", "Dentist")
                    and cmd.data.get("entry")
                    and tx.get("live", {}).get("outpatientV2")
                ):
                    site = tx.get("encounter-" + ref(cmd.data["entry"]), {}).get(
                        "facility", ""
                    )
                flags = features.caps(tx.get("live", {}), now, site)
                if portal:
                    flags = {
                        k: v
                        for k, v in flags.items()
                        if "Patient" in features.REGISTRY[k]["roles"]
                    }
                result["capabilities"] = flags
                if cmd.action == "view":
                    result["chart"]["capabilities"] = flags
                    if not flags.get("opd.referrals"):
                        result["chart"]["targets"] = []
                else:
                    result["voice"] = result["voice"] and flags["ai.dictation"]
            if cmd.action == "home":
                result["demo"] = demo
                result["reportSession"] = digest("reports:" + cookie)
            if cmd.action not in ("catalogue", "availability"):
                audit(
                    tx,
                    actor,
                    cmd.action,
                    pid,
                    now,
                    cmd.data.get("id", "") if cmd.action == "document" else "",
                )
        else:
            key = "operation-" + str(cmd.request_id)
            previous = tx.get(key)
            fingerprint = digest(cmd.model_dump_json())
            if previous:
                check(
                    previous["actor"] == actor["id"]
                    and previous["fingerprint"] == fingerprint,
                    "This request was already used.",
                )
                return previous["result"]
            if cmd.action == "sign" and not demo:
                check(
                    not portal
                    and (
                        actor["role"] == DENTIST or scoped and actor["role"] == "Doctor"
                    ),
                    "Clinician required.",
                    403,
                )
                # The doctor who runs a small clinic has nobody else to record it.
                if (
                    (actor["role"] == DENTIST or actor.get("directoryScope") == "*")
                    and cmd.data.get("registration")
                    and not actor.get("registration")
                ):
                    registration = string(cmd.data["registration"], 80)
                    require(
                        any(c.isdigit() for c in registration)
                        and registration.isprintable(),
                        "Enter your council registration number.",
                    )
                    staff_key = cookie.partition(".")[0]
                    account = tx.get(staff_key)
                    actor["registration"] = registration
                    tx.put(staff_key, dict(account, registration=registration))
                    roster = tx.get("org-staff", {})
                    for member in roster.values():
                        if member["id"] == actor["id"]:
                            member["registration"] = registration
                            tx.put("org-staff", roster)
                            break
            result = write(tx, actor, cmd, now, demo)
            if scoped and cmd.action == "correct":
                row.setdefault("documents", []).append(
                    tx.get(record_key(cmd.patient))["timeline"][0]["id"]
                )
                encounters.store_note(tx, row)
            if cmd.action == "sign" and actor.get("registration"):
                result["registration"] = actor["registration"]
            audit(
                tx,
                actor,
                cmd.action,
                result.get("patient", pid),
                now,
                ref(cmd.data["id"])
                if cmd.action in ("release", "revoke", "reinvite")
                else result.get("target", ""),
            )
            tx.put(
                key,
                {"fingerprint": fingerprint, "actor": actor["id"], "result": result},
            )
        tx.flush(put)
        return result

    return store.run(run)
