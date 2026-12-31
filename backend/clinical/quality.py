"""Lead review of outpatient forms and clinician-scored, text-free evaluation counts."""

from datetime import timedelta

from backend.auth.permissions import allow
from backend.clinical import forms
from backend.clinical.records import as_date, integer, ref, require
from backend.clinical.service import audit
from backend.facilities.bootstrap import people, practitioner_id
from backend.facilities.directory import fingerprint
from backend.facilities.validation import duty_state
from backend.features.policy import ensure
from backend.infrastructure.tenants import clinic, default_id
from backend.scheduling.queue import check

LANGUAGES = ("English", "Hindi", "Hindi + English", "Other")
ISSUES = ("Sections", "Required fields", "Summary", "Voice", "Visit defaults")
COUNTS = ("samples", "matched", "omitted", "incorrect")
BASE = {"service", "revision", "stamp"}
FIELDS = {
    "assign": {"lead", "through"},
    "review": {"decision", "issues"},
    "score": {"sample", "language", "matched", "omitted", "incorrect", "confirmed"},
    "withdraw": {"sample"},
}


def context(tx, actor, plan, now, service, revision=None):
    check(not plan.get("paused"), "Directory access is paused.", 403)
    items = plan["items"]
    row = items.get(ref(service), {})
    check(row.get("kind") == "service" and row["active"], "Service unavailable.", 403)
    site, specialty = row["facility"], row["specialty"]
    check(
        items[site]["active"] and items[specialty]["active"], "Inactive service.", 403
    )
    ensure(tx.get("live", {}), "opd.parallel", now, site)
    day = str(now.date())
    manager = allow(actor, "directory.manage", site)
    tenant = clinic.get() or default_id()
    group = site + "-" + specialty
    key = "quality-lead-" + group
    config = tx.get(key, {"version": 0, "lead": "", "through": ""})
    me = practitioner_id(tenant, actor["id"])
    denied = "A current specialty lead or facility manager is required."
    check(manager or config["lead"] == me, denied, 403)
    clinicians = people(tenant, tx.get("org-staff", {}))
    role = "Dentist" if forms.pack(specialty) == "dental" else "Doctor"
    candidates = {}
    for duty in items.values():
        if (
            duty["kind"] != "assignment"
            or duty["facility"] != site
            or duty_state(duty, day, True) != "Active"
        ):
            continue
        other = items[duty["service"]]
        uid = duty["practitioner"]
        user = clinicians.get(uid, {})
        profile = items.get(uid, {})
        if (
            other["specialty"] == specialty
            and other["active"]
            and user.get("enabled")
            and user["role"] == role
            and profile.get("active", True)
            and (not profile.get("validThrough") or profile["validThrough"] >= day)
        ):
            candidates[uid] = user["name"]
    lead = config["lead"] == me and me in candidates and actor["role"] == role
    check(manager or lead, denied, 403)
    current = forms.template(plan, service)
    form = current
    if revision is not None and integer(revision) != current["revision"]:
        form = tx.get(f"form-version-{service}-{revision}")
        check(
            form and form["specialty"] == specialty and revision < current["revision"],
            "That revision is unavailable for this specialty.",
            404,
        )
    version = f"{group}-{service}-{form['revision']}"
    review_key = "quality-review-" + version
    decision = tx.get(review_key)
    stamp = fingerprint(
        [group, service, current, form, config["version"], plan["revision"]]
    )
    return {
        "service": service,
        "related": {
            item["id"]: item["name"]
            for item in items.values()
            if item["kind"] == "service"
            and item["active"]
            and item["facility"] == site
            and item["specialty"] == specialty
        },
        "name": row["name"],
        "specialty": items[specialty]["name"],
        "form": form,
        "latest": current["revision"],
        "decision": decision,
        "canManage": manager,
        "canReview": lead,
        "candidates": candidates if manager else {},
        "lead": config["lead"],
        "leadName": candidates.get(config["lead"], ""),
        "through": config["through"],
        "authorised": bool(config["through"] >= day and config["lead"] in candidates),
        "stamp": stamp,
        "today": day,
        "maxThrough": str(now.date() + timedelta(days=89)),
        "languages": LANGUAGES,
        "issues": ISSUES,
    }, (key, config, version, review_key)


def authorise(tx, actor, plan, now, cmd, replay=False):
    data = cmd.data
    require(
        cmd.action in FIELDS and set(data) == BASE | FIELDS[cmd.action],
        "Unexpected review fields.",
    )
    revision = integer(data["revision"])
    view, keys = context(tx, actor, plan, now, data["service"], revision)
    check(
        view["canManage"] if cmd.action == "assign" else view["canReview"],
        "This action requires a different role.",
        403,
    )
    if cmd.action == "score":
        check(
            view["authorised"], "Evaluation authorisation is missing or expired.", 403
        )
    if not replay:
        check(view["stamp"] == data["stamp"], "Settings changed. Reload the review.")
        check(
            view["latest"] == revision or cmd.action == "withdraw",
            "A new version is available. Reload before reviewing.",
        )
    return view, keys


def save(tx, actor, plan, now, cmd):
    view, (key, config, version, review_key) = authorise(tx, actor, plan, now, cmd)
    data = cmd.data
    action = cmd.action
    target = version
    at = now.isoformat()
    if action == "assign":
        uid = data["lead"]
        require(
            uid == "" or ref(uid) in view["candidates"],
            "Select an eligible specialty lead.",
        )
        through = data["through"]
        if through != "":
            end = str(as_date(through))
            require(
                uid and view["today"] <= end <= view["maxThrough"] and through == end,
                "Set a review period of up to 90 days.",
            )
        tx.put(
            key,
            {
                "version": config["version"] + 1,
                "lead": uid,
                "through": through,
                "by": actor["id"],
                "at": at,
            },
        )
        target = key + "-" + (uid or "revoked") + "-" + through
    elif action == "review":
        check(
            not view["decision"],
            "Already reviewed. Publish a new version for another decision.",
        )
        issues = data["issues"]
        require(
            isinstance(issues, list)
            and len(issues) <= len(ISSUES)
            and all(i in ISSUES for i in issues)
            and len(set(issues)) == len(issues)
            and data["decision"] == ("Changes requested" if issues else "Approved"),
            "Select issues for a change request only.",
        )
        check(view["form"]["kind"] != "unpublished", "Choose a published template.")
        tx.put(
            review_key,
            {
                "decision": data["decision"],
                "issues": issues,
                "reviewer": actor["name"],
                "by": actor["id"],
                "at": at,
                "form": view["form"],
            },
        )
        target = review_key
    else:
        sample = integer(data["sample"], 99999)
        target = f"quality-sample-{version}-{sample}"
        record = tx.get(target)
        if action == "score":
            check(not record, "This sample number was already used for this version.")
            check(
                view["form"]["voice"] and view["form"]["kind"] != "unpublished",
                "Choose a voice-enabled form.",
            )
            require(
                data["confirmed"] is True and data["language"] in LANGUAGES,
                "Confirm an authorised review and choose the spoken language.",
            )
            counts = {k: integer(data[k], 200, 0) for k in COUNTS[1:]}
            require(0 < sum(counts.values()) <= 200, "Review 1 to 200 facts.")
            record = dict(
                day=view["today"],
                language=data["language"],
                by=actor["id"],
                at=at,
                samples=1,
                **counts,
            )
        else:
            check(
                record and not record.get("withdrawn"),
                "No active sample with this number.",
            )
            record.update(withdrawn=at, withdrawnBy=actor["id"])
        month = "quality-month-" + version + "-" + record["day"][:7]
        days = tx.get(month, {})
        bucket = days.setdefault(record["day"], {}).setdefault(record["language"], {})
        for field in COUNTS:
            bucket[field] = (
                bucket.get(field, 0) + (1 if action == "score" else -1) * record[field]
            )
            check(bucket[field] >= 0, "Review totals require reconciliation.")
        tx.put(month, days)
        tx.put(target, record)
    audit(tx, actor, "quality." + action, "", now, target)
    return {"saved": True}


def report(tx, actor, plan, now, service, revision, start, end):
    view, (_, _, version, _) = context(tx, actor, plan, now, service, revision)
    first, last = as_date(start), as_date(end)
    require(
        first <= last <= now.date() and (last - first).days <= 30,
        "Select up to 31 review days through today.",
    )
    months = {
        "quality-month-" + version + "-" + str(first + timedelta(days=i))[:7]
        for i in range((last - first).days + 1)
    }
    tx.prefetch(list(months))
    totals = {}
    for month in months:
        for day, languages in tx.get(month, {}).items():
            if str(first) <= day <= str(last):
                for language, counts in languages.items():
                    if counts["samples"]:
                        bucket = totals.setdefault(language, {})
                        for field in COUNTS:
                            bucket[field] = bucket.get(field, 0) + counts[field]
    return {
        "asOf": now.isoformat(),
        "revision": view["form"]["revision"],
        "totals": totals,
    }
