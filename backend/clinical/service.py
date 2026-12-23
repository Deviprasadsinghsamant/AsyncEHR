"""Role-filtered clinical, billing and patient portal services."""

from uuid import uuid4

from fastapi import HTTPException

from backend.admin.subscription import check_intake, policy
from backend.auth.portal import grant, portal_actor
from backend.auth.staff import authenticate, digest
from backend.billing.ledger import bill, close_day, report
from backend.clinical import dictation, metrics, privacy, progress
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
from backend.notifications.reminders import notify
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
    tx.put("audit-" + uuid4().hex, item)
    if patient:
        key = "access-" + patient
        log = tx.get(key, {"recent": []})
        log["recent"] = [item] + log["recent"][:49]
        tx.put(key, log)


def visible(item, actor):
    if actor["role"] == DENTIST:
        return True
    if actor["role"] == "Reception":
        return item["kind"] in FINANCIAL
    scope = actor["scope"]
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
    result["timeline"] = [m for m in p["timeline"] if visible(m, actor)]
    if actor["role"] == DENTIST or actor.get("scope") == "Patient":
        result["progress"] = progress.view(p, actor["role"] == DENTIST, today())
    if actor.get("scope") != "Billing":
        result["appointments"] = list(p["appointments"].values())
    if actor["role"] == DENTIST:
        result.update({k: p[k] for k in ("profile", "draft", "findings", "grants")})
    if actor["role"] == DENTIST:
        result["lastTreatment"] = p.get("lastTreatment")
        result["groqAllowed"] = dictation.permitted(p)
        result["groqScope"] = dictation.scope()
        result["reports"] = p.get("reports", [])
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
        result["requests"] = tx.get("requests-" + actor["id"], {"items": []})["items"]
    return result


def read(tx, actor, cmd, now):
    d = cmd.data
    doctor = actor["role"] == DENTIST
    portal = actor["role"] == "Patient"
    action = cmd.action
    if action == "availability":
        return availability(tx, d, actor, now)
    if action == "kpis" and not portal:
        return metrics.dashboard(tx, d, now)
    if action == "home" and not portal:
        live = tx.get("live", empty_live())
        return dict(
            staff=actor,
            voice=doctor and dictation.enabled(),
            consultationLayout=live.get("consultationLayout", "steps"),
            today=str(now.date()),
            active=live["active"],
            clinic=policy(live, now.date())["name"],
            deliveryIssues=tx.get("inbox", {}).get("deliveryIssues", [])
            if doctor
            else [],
            inbox=tx.get("inbox", {"items": []})["items"] if doctor else [],
            report=None
            if d.get("skipLedger")
            else report(tx, as_date(d.get("day", str(now.date())))),
        )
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
        return dict(
            chart=patient_view(tx, p, actor), staff=actor, today=str(now.date())
        )
    if action == "access" and doctor:
        return tx.get("access-" + pid, {"recent": []})
    if action == "document":
        doc = document(tx, p, d.get("id"))
        check(visible(doc, actor), "Document unavailable.", 403)
        if doc["kind"] == "Report":
            doc["pages"] = reports.pages(tx, doc)
        return doc
    raise HTTPException(403, "Not authorized.")


def write(tx, actor, cmd, now, demo):
    d = cmd.data
    action = cmd.action
    doctor = actor["role"] == DENTIST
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
    if action == "close-day" and doctor:
        close_day(tx, d, actor, now)
        return {}
    if action == "register" and doctor:
        check_intake(tx.get("live", empty_live()), now.date())
        p = register(tx, d, actor, now)
    else:
        pid = actor["patient"] if portal else ref(cmd.patient)
        p = tx.get(record_key(pid))
        check(p, "Patient unavailable.", 404)
        check_revision(p, cmd.version)
    response = {"patient": p["id"]}
    if portal:
        if action == "reserve":
            response["booking"] = reserve(tx, p, cmd, actor, now)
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
            notify(tx, "doctor", "incoming", now)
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
    elif action == "groq-permission":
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
            else p.get("groqPermission", {}).get("scope", "voice-v1")
        )
        p["groqPermission"] = dict(
            scope=scope if allow else "", at=now.isoformat(), by=actor["id"]
        )
        issue(
            tx,
            p,
            "Consent",
            dict(
                scope="Groq dictation and written chart review"
                if scope == "chart-v1"
                else "Groq dictation",
                decision="Given" if allow else "Withdrawn",
                evidence="Dentist recorded patient permission"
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
            **clinical_draft(tx, p, d),
            owner=actor["id"],
            id=uuid4().hex,
            at=now.isoformat(),
        )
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
        response["documentId"] = sign(tx, p, d, actor, now, demo)
        metrics.record_activity(tx, now.date(), "signed")
        if plan:
            metrics.record_activity(tx, now.date(), "signedPlans")
    elif action == "correct":
        target = document(tx, p, d.get("id"))
        require(
            target["kind"] in ("Visit", "Prescription", "Summary", "Image"),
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
        if meta["released"]:
            notify(tx, p["id"], "update", now)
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
    p["version"] += 1
    tx.put(record_key(p["id"]), p)
    return response


def perform(store, cookie, cmd, portal=False, demo=False):
    now = today()
    # Clients from the previous release may still send this field. Never fingerprint it.
    if cmd.action == "sign":
        cmd.data.pop("confirmation", None)

    def run(get, put):
        tx = Batch(get)
        actor = (
            portal_actor(tx, cookie, now) if portal else authenticate(tx.get, cookie)
        )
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
                check(not portal and actor["role"] == DENTIST, "Dentist required.", 403)
                if cmd.data.get("registration") and not actor.get("registration"):
                    registration = string(cmd.data["registration"], 80)
                    require(
                        any(c.isdigit() for c in registration)
                        and registration.isprintable(),
                        "Enter your dental council registration number.",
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
            tx.put(key, dict(fingerprint=fingerprint, actor=actor["id"], result=result))
        tx.flush(put)
        return result

    return store.run(run)
