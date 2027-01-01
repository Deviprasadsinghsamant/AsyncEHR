"""Signed diagnostic requests, performance and accountable result handoff."""

from datetime import datetime, timedelta

from backend.actions.deadlines import mark, review_due
from backend.auth.jobs import others
from backend.auth.permissions import CLINICIANS
from backend.auth.staff import digest
from backend.billing import packages
from backend.billing.accounts import capture
from backend.clinical.records import (
    as_date,
    catalogue,
    check,
    document,
    find,
    issue,
    record_key,
    ref,
    require,
    rows,
    string,
    uid,
)
from backend.documents import reports
from backend.facilities.directory import DIRECTORY_KEY
from backend.interop import lab
from backend.notifications.reminders import notify
from backend.operations import alerts, slots
from backend.operations.common import (
    OPERATOR,
    VERIFY,
    book,
    clinicians,
    publish,
)

TYPES = ("Laboratory", "Imaging")
PRE = ("Ordered", "Accepted", "Collected", "Received", "Scheduled", "External")
SIDES = ("Unspecified", "Left", "Right", "Bilateral", "Midline", "Not applicable")


def details(tx, encounter, raw, draft):
    tests = draft["tests"]
    choices = rows(raw.get("orderDetails", []), 20)
    by_name = {string(item.get("name"), 120): item for item in choices}
    require(
        len(set(t.casefold() for t in tests)) == len(tests)
        and len(choices) == len(by_name)
        and set(by_name) <= set(tests),
        "Check duplicated or removed requests.",
    )
    defaults = (
        {
            x["name"].casefold(): x["category"]
            for x in catalogue(tx).get("tests", [])
            if x["active"]
        }
        if tests
        else {}
    )
    entries = book(tx, encounter["facility"])["items"] if tests else {}
    result = []
    for name in tests:
        d = by_name.get(name, {})
        service = next(
            (
                r
                for r in entries.values()
                if r["name"].casefold() == name.casefold()
                and r["category"] in TYPES
                and r["active"]
            ),
            None,
        )
        category = (
            d.get("category")
            or (service or {}).get("category")
            or defaults.get(name.casefold(), "Laboratory")
        )
        if category in ("Chairside", "Other"):
            category = "Laboratory"
        destination = d.get("destination", "In-house")
        priority = d.get("priority", "Routine")
        side = d.get("side", "Unspecified")
        require(
            category in TYPES
            and destination in ("In-house", "External")
            and priority in ("Routine", "Urgent")
            and side in SIDES,
            "Check order type, priority, destination and side.",
        )
        require(
            category == "Imaging" or side == "Unspecified",
            "Only imaging uses laterality.",
        )
        require(
            not service or category == service["category"],
            "The order type differs from the service book.",
        )
        item = dict(
            name=name,
            category=category,
            destination=destination,
            priority=priority,
            side=side,
            site=string(d.get("site", ""), 100, True),
            instructions=string(d.get("instructions", ""), 500, True),
            code=(service or {}).get("code", ""),
        )
        for field, limit in (("repeat", 80), ("precaution", 300)):
            if d.get(field):
                item[field] = string(d[field], limit)
        result.append(item)
    draft["orderDetails"] = result
    draft["packages"] = packages.chosen(entries, raw.get("packages") or [], result)


def offer_active(row, now):
    offer = row.get("handover") or {}
    return offer.get("through", "") >= str(now.date()) and (
        bool(row.get("chase") or row.get("uploadDue"))
        or row["review"]
        in (
            "Pending",
            "Acknowledged",
        )
    )


def assigned(row, actor, now, tx=None):
    if actor["role"] in CLINICIANS:
        if offer_active(row, now) and row["handover"]["to"] == actor["id"]:
            return True
        link = row.get("wardReview")
        if link and tx and actor["id"] in (link["owner"], link["backup"]):
            from backend.wards import directory

            if directory.access(tx, tx.get(directory.KEY), actor, link["ward"], now):
                return True
        return actor["id"] == row["requester"] or (
            row.get("cover") == actor["id"]
            and row.get("through", "") >= str(now.date())
        )
    return actor["role"] == VERIFY or (
        OPERATOR.get(actor["role"]) == row["category"]
        and row["destination"] == "In-house"
    )


def save(tx, row, actor, now, action, reason=""):
    if row["review"] == "Acknowledged" and not row.get("reviewDue"):
        # Legacy results without a deadline must not get a fresh window on acknowledgement.
        row["reviewDue"] = row.get("updated") or now.isoformat()
    if row["review"] in ("Pending", "Awaiting verification") and not row.get(
        "reviewDue"
    ):
        row["reviewDue"] = review_due(tx, row, now)
    row["revision"] += 1
    row["updated"] = now.isoformat()
    log = dict(
        action=action,
        by=actor["name"],
        actor=actor["id"],
        at=row["updated"],
        reason=reason,
    )
    if action in (
        "offer-cover",
        "accept-cover",
        "decline-cover",
        "cancel-cover",
        "cover",
    ):
        log["recipient"] = row.get("handover", {}).get("to", row.get("cover", ""))
    row.setdefault("events", []).append(log)
    slots.sync(tx, row, now)
    summary = {
        k: row[k]
        for k in (
            "id",
            "label",
            "name",
            "category",
            "destination",
            "priority",
            "status",
            "review",
            "requester",
            "requestedBy",
            "updated",
            "revision",
            "facility",
            "urgent",
            "cover",
            "through",
        )
    }
    for field in (
        "operator",
        "operatorName",
        "partnerState",
        "partnerDue",
        "coverName",
        "acceptedCover",
        "allowRelease",
        "handover",
        "reviewDue",
        "uploadDue",
        "released",
        "chase",
        "contact",
        "refused",
        "safetyHold",
    ):
        if field in row:
            summary[field] = (
                bool(row[field]) if field in ("contact", "refused") else row[field]
            )
    if row.get("booking"):
        summary["scheduled"] = row["booking"]["start"]
    if row.get("wardReview"):
        from backend.wards.transition import changed_result

        summary["wardReview"] = row["wardReview"]
        changed_result(tx, row, now)
    publish(tx, "orders-" + row["facility"], row, summary)
    mark(tx, "orders-" + row["facility"], row["page"])
    critical = "critical-" + row["facility"]
    if row["urgent"] or row.get("flagged"):
        flagged = tx.get(critical, {})
        row["flagged"] = bool(
            row["urgent"]
            and (
                row["review"] != "Action recorded"
                or row.get("chase")
                or not row.get("contact")
            )
        )
        if row["flagged"]:
            flagged[row["id"]] = summary
        else:
            flagged.pop(row["id"], None)
        tx.put(critical, flagged)
    from backend.billing import reconciliation

    reconciliation.order(tx, row, action, now)
    tx.put("order-" + row["id"], row)


def create(tx, encounter, patient, draft, actor, now):
    from backend.features import policy as features

    live = tx.get("live", {})
    site = encounter["facility"]
    draft["requests"] = []
    alerts.review(tx, patient, draft["orderDetails"], now, draft)
    created = []
    for item in draft["orderDetails"]:
        external = item["destination"] == "External"
        features.ensure(live, "diagnostics.order", now, site)
        if not external:
            features.ensure(
                live,
                "diagnostics.imaging"
                if item["category"] == "Imaging"
                else "diagnostics.lab",
                now,
                site,
            )
        status = "External" if external else "Ordered"
        key = uid()
        row = dict(
            item,
            id=key,
            patient=patient["id"],
            label=patient["name"],
            encounter=encounter["id"],
            facility=encounter["facility"],
            requester=actor["id"],
            requestedBy=actor["name"],
            allowRelease=features.enabled(live, "diagnostics.release", now, site),
            ordered=now.isoformat(),
            status=status,
            revision=0,
            review="Awaiting report",
            urgent=False,
            cover="",
            through="",
            samples=[],
            versions=[],
        )
        if encounter.get("ward"):
            row["ward"] = encounter["ward"]
        created.append(row)
        draft["requests"].append(dict(item, id=key, status=status))
    if draft.get("packages"):
        items = book(tx, site)["items"]
        packages.book(tx, encounter, patient, items, draft, created, now)
    for row in created:
        save(tx, row, actor, now, "Ordered")
    alerts.note(tx, created, now)
    encounter["orders"] = [r["id"] for r in draft["requests"]]


def get_order(tx, site, actor, key, now):
    row = tx.get("order-" + ref(key))
    check(
        row and row["facility"] == site and assigned(row, actor, now, tx),
        "Order unavailable.",
        403,
    )
    return row


def needs_cover(row, team, now):
    return (
        (row["review"] != "Action recorded" or bool(row.get("chase")))
        and row["requester"] not in team
        and not (row.get("cover") in team and row.get("through", "") >= str(now.date()))
    )


def handed_over(row, actor, now, team):
    return (
        row.get("acceptedCover")
        and row.get("cover") in team
        and row.get("cover") != actor["id"]
        and row.get("through", "") >= str(now.date())
    )


def available(tx, row, actor, now):
    status = row["status"]
    mine = row.get("operator") == actor["id"]
    actions = []
    if actor["role"] in CLINICIANS:
        if offer_active(row, now) and row["handover"]["to"] == actor["id"]:
            return ["accept-cover", "decline-cover"]
        if row.get("acceptedCover") and handed_over(
            row, actor, now, clinicians(tx, row["facility"], now)
        ):
            return []
        if status in PRE and not row.get("uploadDue"):
            actions.append("cancel")
        if row.get("refused") and status in PRE:
            actions.append("offer-again")
        if status == "External":
            actions.extend(
                ["review-file"]
                if row.get("uploadDue")
                else ["request-file", "review-file", "link-file"]
            )
        if (
            row["review"] in ("Pending", "Acknowledged")
            or row.get("chase")
            or row.get("uploadDue")
        ):
            if row["review"] in ("Pending", "Acknowledged"):
                actions.append(
                    "acknowledge" if row["review"] == "Pending" else "follow-up"
                )
            elif row.get("chase"):
                actions.append("complete-follow-up")
            if offer_active(row, now):
                if row["handover"]["from"] == actor["id"]:
                    actions.append("cancel-cover")
            else:
                actions.append("offer-cover")
        if status == "Final" and row["review"] == "Action recorded":
            actions.append("withdraw" if row.get("released") else "release")
        if (
            row["review"] not in ("Pending", "Acknowledged")
            and not row.get("chase")
            and not row.get("uploadDue")
        ):
            actions.append("cover")
        actions = lab.available(tx, row, now, actions)
    elif actor["role"] == VERIFY:
        actions = ["cover"]
        # A second person checks each report. When one person runs the tests alone,
        # they check their own.
        if status == "Preliminary" and (
            row["preliminary"]["author"] != actor["id"]
            or not others(
                tx,
                tx.get(DIRECTORY_KEY, {}),
                actor,
                VERIFY,
                row["facility"],
                str(now.date()),
            )
        ):
            actions += ["verify", "return"]
        if row["urgent"] and not row.get("contact"):
            actions.append("contact")
    elif status == "Ordered" or (status == "Scheduled" and not row.get("operator")):
        # Reception may book a scan before an operator accepts it.
        actions = ["accept", "decline"]
    elif mine or status == "Final":
        if status == "Accepted":
            actions = [
                "collect" if row["category"] == "Laboratory" else "schedule",
                "decline",
            ]
        if status == "Collected":
            actions = ["receive", "reject"]
        if status == "Received":
            actions = ["perform", "reject"]
        if status == "Scheduled":
            actions = ["perform", "unschedule"]
        if status == "Performed":
            actions = ["report"]
        if status == "Final":
            actions = ["correct"]
    elif status in ("Accepted", "Collected", "Received", "Performed", "Scheduled"):
        actions = ["takeover"]
    return actions


def drill(tx, r, actor, now):
    p = tx.get(record_key(r["patient"]))
    result = dict(
        r,
        actions=available(tx, r, actor, now),
        rooms=bool(slots.choices(tx, r)),
        patientHeader=dict(
            name=p["name"], dob=p.get("dob"), age=p.get("age"), ending=p["phone"][-4:]
        ),
    )
    from backend.features import policy as features

    for action, feature in (
        ("request-file", "patient.upload_requested"),
        ("release", "diagnostics.release"),
    ):
        if action == "release" and r.get("allowRelease", True):
            continue
        if action in result["actions"] and not features.enabled(
            tx.get("live", {}), feature, now, r["facility"]
        ):
            result["actions"].remove(action)
    lab.present(tx, r, result, actor, now)
    result["covers"] = clinicians(tx, r["facility"], now)
    result["selfId"] = actor["id"]
    if not offer_active(r, now):
        result.pop("handover", None)
    result["needsCover"] = needs_cover(r, result["covers"], now)
    if r["destination"] == "External" and actor["role"] in CLINICIANS:
        result["uploads"] = [
            x for x in p.get("reports", []) if x.get("order") == r["id"]
        ]
    tx.prefetch(["document-" + x for x in r["versions"]])
    result["reports"] = [document(tx, p, x) for x in r["versions"]]
    if r.get("service"):
        result["service"] = {
            k: r["service"][k]
            for k in (
                "name",
                "code",
                "category",
                "department",
                "requirements",
                "template",
            )
        }
    if actor["role"] not in CLINICIANS:
        result.pop("followUp", None)
        result.pop("actionHistory", None)
        result.pop("priorReviews", None)
        result.pop("followCompletions", None)
    return result


def reserve(tx, r, d, now):
    check(not slots.choices(tx, r), "Book this test from Tests & scans.")
    try:
        start = datetime.fromisoformat(string(d.get("start"), 19))
    except ValueError:
        require(False, "Choose a scan start time.")
    require(
        start.tzinfo is None and start.second == 0 and start.date() >= now.date(),
        "Choose a local scan time in IST.",
    )
    length = d.get("minutes")
    require(
        type(length) is int and 1 <= length <= 480, "Enter a scan duration in minutes."
    )
    end = start + timedelta(minutes=length)
    require(end.date() == start.date(), "Select a slot within one day.")
    resource = string(d.get("resource"), 60)
    key = (
        "scan-"
        + r["facility"]
        + "-"
        + str(start.date())
        + "-"
        + digest(resource.casefold())
    )
    day = tx.get(key, {})
    check(
        not any(
            x["start"] < end.isoformat() and start.isoformat() < x["end"]
            for x in day.values()
        ),
        "Resource already booked.",
    )
    day[r["id"]] = dict(start=start.isoformat(), end=end.isoformat())
    tx.put(key, day)
    r["booking"] = dict(
        day[r["id"]],
        key=key,
        resource=resource,
        modality=string(d.get("modality"), 60),
        site=string(d.get("site"), 100),
        side=d.get("side"),
    )
    require(
        d.get("side") in SIDES[1:]
        and (r["side"] == "Unspecified" or r["side"] == d["side"]),
        "Confirm the ordered side.",
    )


def proposed(d, actor, now):
    observations = []
    for line in rows(d.get("observations", []), 30):
        observations.append(
            dict(
                name=string(line.get("name"), 80),
                value=string(line.get("value"), 120),
                unit=string(line.get("unit"), 40),
                reference=string(line.get("reference", ""), 150, True),
            )
        )
    return dict(
        narrative=string(d.get("narrative"), 4000),
        observations=observations,
        author=actor["id"],
        authoredBy=actor["name"],
        at=now.isoformat(),
        urgent=d.get("urgent") is True,
    )


def alert(tx, r, now):
    if r.get("wardReview"):
        for key in ("owner", "backup"):
            if r["wardReview"][key] != r["requester"]:
                notify(tx, "staff-" + r["wardReview"][key], "incoming", now)
    notify(tx, "staff-" + r["requester"], "incoming", now)
    if r.get("cover") and r["through"] >= str(now.date()):
        notify(tx, "staff-" + r["cover"], "incoming", now)


def verify(tx, r, p, actor, now, d):
    report = r.pop("preliminary")
    previous = r["versions"][-1] if r["versions"] else None
    if previous:
        old = find(p["timeline"], previous)
        r.setdefault("priorReviews", []).append(
            {
                "version": len(r["versions"]),
                "due": r.get("reviewDue"),
                "followDue": r.get("chase"),
                "review": r["review"],
                "contact": r.get("contact"),
            }
        )
        old.update(status="Superseded")
        if old["released"]:
            notify(tx, p["id"], "update", now)
    content = dict(
        service=r["name"],
        category=r["category"],
        performed=report["performed"] if report.get("partner") else r["performed"],
        source=r["id"],
        authoredBy=report["authoredBy"],
        authoredAt=report["at"],
        verifiedBy=actor["name"],
        narrative=report["narrative"],
        observations=report["observations"],
        version=len(r["versions"]) + 1,
        urgent=report["urgent"] or d.get("urgent") is True,
    )
    if previous:
        content.update(supersedes=previous, reason=r["correction"])
    if report.get("partner"):
        lab.verified(r, report, content)
    elif r.get("study"):
        content.update(
            study=r["study"],
            modality=r["booking"]["modality"],
            site=r["booking"]["site"],
            side=r["booking"]["side"],
        )
    else:
        content["accession"] = r["samples"][-1]["accession"]
    meta = issue(tx, p, "Result", content, actor, now)
    if previous:
        old["correction"] = meta["id"]
    r["versions"].append(meta["id"])
    r.pop("acknowledged", None)
    r.pop("acknowledgedBy", None)
    r.pop("contact", None)
    r.pop("handover", None)
    r.pop("reviewDue", None)
    r.pop("patientStep", None)
    r.update(status="Final", review="Pending", released=False, urgent=content["urgent"])
    alert(tx, r, now)


def seen(tx, r, p, now):
    """The patient's part is over, so the room queue and their portal move on."""
    if (r.get("booking") or {}).get("room"):
        slots.mark(tx, r, state="Done", finished=now.isoformat())
        slots.slip(tx, r, p)


def change(tx, site, actor, now, action, d):
    r = get_order(tx, site, actor, d.get("id"), now)
    check(
        r["revision"] == d.get("revision"), "Order changed. Review the latest version."
    )
    check(
        action in available(tx, r, actor, now), "Action unavailable at this stage.", 403
    )
    p = tx.get(record_key(r["patient"]))
    reason = string(
        d.get("reason", ""),
        500,
        action
        not in (
            "decline",
            "cancel",
            "reject",
            "unschedule",
            "return",
            "correct",
            "cover",
            "contact",
            "takeover",
            "offer-cover",
            "decline-cover",
            "cancel-cover",
            "complete-follow-up",
        ),
    )
    timestamp = now.isoformat()
    if action in ("collect", "perform", "receive"):
        check(
            d.get("patient") == p["id"]
            and string(d.get("identity"), 6).upper() == p["id"][-6:].upper(),
            "Recheck patient identity and chart code.",
        )
    if action.startswith("partner-"):
        reason = lab.change(tx, r, p, actor, now, action, d)
        if reason == "Duplicate ignored":
            return {"id": r["id"], "revision": r["revision"], "duplicate": True}
    elif action in ("accept", "takeover"):
        r.update(operator=actor["id"], operatorName=actor["name"])
        if action == "accept":
            r["queue"] = string(d.get("queue"), 80)
            if r["status"] == "Ordered":
                r["status"] = "Accepted"
            r["service"] = next(
                (
                    x
                    for x in book(tx, site)["items"].values()
                    if x["active"]
                    and x["category"] == r["category"]
                    and x["code"] == r.get("code")
                    and x["name"].casefold() == r["name"].casefold()
                ),
                None,
            )
    elif action in ("decline", "cancel", "unschedule"):
        if r.get("booking"):
            slots.release(tx, r, now)
            slots.slip(tx, r, p)
        r.pop("refused", None)
        if action == "unschedule":
            r["status"] = "Accepted"
        else:
            r["status"] = "Declined" if action == "decline" else "Cancelled"
            r["review"] = "Pending" if action == "decline" else "Action recorded"
            alerts.forget(tx, r)
            for x in p.get("reports", []):
                if x.get("order") == r["id"] and x["status"] == "Requested":
                    reports.change_report(p, x, actor, now, "cancel-report")
            alert(tx, r, now)
    elif action == "collect":
        code = string(d.get("accession"), 80).upper()
        key = "accession-" + site + "-" + digest(code)
        check(not tx.get(key), "Accession already in use.")
        tx.put(key, {"order": r["id"]})
        r["samples"].append(
            dict(
                accession=code,
                collected=timestamp,
                by=actor["name"],
                replaces=r["samples"][-1]["accession"] if r["samples"] else "",
            )
        )
        r["status"] = "Collected"
        seen(tx, r, p, now)
    elif action in ("receive", "reject"):
        sample = r["samples"][-1]
        check(
            string(d.get("accession"), 80).upper() == sample["accession"],
            "Accession mismatch.",
        )
        if action == "reject":
            sample.update(rejected=timestamp, reason=reason)
            r["status"] = "Accepted"
        else:
            sample.update(received=timestamp)
            r["status"] = "Received"
    elif action == "offer-again":
        r.pop("refused")
    elif action == "schedule":
        reserve(tx, r, d, now)
        r["status"] = "Scheduled"
    elif action == "perform":
        if r["category"] == "Imaging":
            booking = r["booking"]
            check(
                booking["start"] <= now.replace(tzinfo=None).isoformat()
                or booking.get("arrived"),
                "The scan slot has not started yet.",
            )
            slots.ready(r)
            if booking.get("room"):
                side = d.get("side")
                require(
                    side in SIDES[1:] and r["side"] in ("Unspecified", side),
                    "Confirm the ordered side.",
                )
                booking.update(side=side, site=string(d.get("site"), 100))
            r["study"] = string(d.get("study"), 100)
            key = "study-" + site + "-" + digest(r["study"].casefold())
            check(not tx.get(key), "Study already recorded.")
            tx.put(key, {"order": r["id"]})
        else:
            check(
                string(d.get("accession"), 80).upper() == r["samples"][-1]["accession"],
                "Accession mismatch.",
            )
        seen(tx, r, p, now)
        r.update(status="Performed", performed=timestamp)
        price = r.get("service") or {"name": r["name"], "department": r["queue"]}
        capture(tx, r, r["category"], packages.performed(tx, r, price, now), now)
    elif action in ("report", "correct"):
        if action == "correct":
            r.update(
                correction=reason, operator=actor["id"], operatorName=actor["name"]
            )
        preliminary = proposed(d, actor, now)
        r.pop("returned", None)
        r.update(status="Preliminary", preliminary=preliminary)
        tx.put("preliminary-" + r["id"] + "-" + str(r["revision"]), preliminary)
        if preliminary["urgent"]:
            r.update(urgent=True, review="Awaiting verification")
            alert(tx, r, now)
    elif action == "return":
        r.update(status="Performed" if not r["versions"] else "Final", returned=reason)
        if r.get("partnerLink"):
            r.update(
                status="Final" if r["versions"] else "External",
                partnerState="Returned for correction",
            )
            r.pop("preliminary", None)
        if r["versions"] and r["review"] == "Awaiting verification":
            r["review"] = "Pending"
    elif action == "verify":
        verify(tx, r, p, actor, now, d)
    elif action == "offer-cover":
        target = ref(d.get("cover"))
        through = as_date(d.get("through"))
        team = clinicians(tx, site, now)
        check(
            target in team and target != actor["id"] and through >= now.date(),
            "Choose another active clinician and valid expiry.",
        )
        r["handover"] = {
            "to": target,
            "name": team[target],
            "from": actor["id"],
            "by": actor["name"],
            "through": str(through),
            "at": timestamp,
        }
        notify(tx, "staff-" + target, "incoming", now)
    elif action in ("accept-cover", "decline-cover", "cancel-cover"):
        proposal = r.pop("handover")
        if action == "accept-cover":
            check(actor["id"] in clinicians(tx, site, now), "Coverage expired.", 403)
            r.update(
                acceptedCover=True,
                cover=actor["id"],
                coverName=actor["name"],
                through=proposal["through"],
                coverStart=timestamp,
            )
        notify(tx, "staff-" + proposal["from"], "incoming", now)
    elif action == "cover":
        r.pop("handover", None)
        cover = ref(d.get("cover"))
        through = as_date(d.get("through"))
        available_team = clinicians(tx, site, now)
        check(
            cover in available_team
            and cover != r["requester"]
            and through >= now.date(),
            "Choose another active clinician and valid expiry.",
        )
        r.update(
            acceptedCover=False,
            cover=cover,
            coverName=available_team[cover],
            through=str(through),
            coverStart=timestamp,
        )
        alert(tx, r, now)
    elif action == "contact":
        r["contact"] = dict(by=actor["name"], at=timestamp, details=reason)
        alert(tx, r, now)
    elif action == "acknowledge":
        r.update(
            review="Acknowledged", acknowledged=timestamp, acknowledgedBy=actor["name"]
        )
    elif action == "complete-follow-up":
        r.setdefault("followCompletions", []).append(
            {
                "due": r["chase"],
                "at": timestamp,
                "by": actor["id"],
                "version": len(r["versions"]),
            }
        )
        r.pop("chase")
        r.pop("handover", None)
        if r["versions"]:
            find(p["timeline"], r["versions"][-1])["stepComplete"] = True
    elif action == "follow-up":
        outcome = d.get("outcome", "Action recorded")
        require(
            outcome
            in ("Discussed", "Further action", "No follow-up", "Action recorded"),
            "Choose a review outcome.",
        )
        if outcome == "Further action":
            due = as_date(d.get("followDue"))
            require(due >= now.date(), "Choose today or a future follow-up date.")
            r["chase"] = min(r.get("chase") or str(due), str(due))
        r.pop("handover", None)
        r["patientStep"] = string(d.get("patientStep", ""), 500, True)
        r.update(review="Action recorded", followUp=string(d.get("followUp"), 1000))
        r.setdefault("actionHistory", []).append(
            {
                "at": timestamp,
                "by": actor["name"],
                "action": r["followUp"],
                "outcome": outcome,
                "due": r.get("chase"),
                "patientStep": r["patientStep"],
                "version": len(r["versions"]),
                "reviewDue": r.get("reviewDue"),
            }
        )
    elif action in ("release", "withdraw"):
        meta = find(p["timeline"], r["versions"][-1])
        r["released"] = meta["released"] = action == "release"
        if r["released"] and r.get("patientStep"):
            meta["nextStep"] = r["patientStep"]
        else:
            meta.pop("nextStep", None)
        notify(tx, p["id"], "update", now)
    elif action == "request-file":
        check(
            not any(
                x.get("order") == r["id"]
                and (
                    x["status"] == "Submitted"
                    or x["status"] == "Requested"
                    and x["due"] >= str(now.date())
                )
                for x in p.get("reports", [])
            ),
            "Existing upload request still active.",
        )
        item = reports.request_report(
            p,
            dict(
                label=r["name"],
                instructions=d.get("instructions", ""),
                due=d.get("due"),
            ),
            actor,
            now,
        )
        item["order"] = r["id"]
        notify(tx, p["id"], "update", now)
    elif action == "review-file":
        from backend.clinical.tasks import resolve_task

        upload = find(p.get("reports", []), ref(d.get("upload")))
        check(upload.get("order") == r["id"], "Upload does not belong to this order.")
        item = reports.change_report(
            p, dict(d, id=upload["id"]), actor, now, "review-report"
        )
        r.pop("uploadDue", None)
        r.pop("handover", None)
        resolve_task(
            tx,
            dict(id=item["task"], reply=item["reply"], state="Closed"),
            actor,
            now,
            True,
        )
        notify(tx, p["id"], "update", now)
    elif action == "link-file":
        upload = find(p.get("reports", []), ref(d.get("upload")))
        check(
            upload.get("order") == r["id"] and upload["status"] == "Reviewed",
            "Review the patient-supplied report before linking.",
        )
        r.update(status="Linked", patientDocument=upload["document"], review="Pending")
        alert(tx, r, now)
    if action in (
        "cancel",
        "verify",
        "complete-follow-up",
        "release",
        "withdraw",
        "request-file",
        "review-file",
    ):
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
    save(tx, r, actor, now, action, reason)
    return {"id": r["id"], "revision": r["revision"]}
