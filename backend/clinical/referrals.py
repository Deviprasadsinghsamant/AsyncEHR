from uuid import uuid4

from backend.clinical.records import ref, string
from backend.notifications.reminders import notify
from backend.scheduling.queue import Command, check, empty_live
from backend.scheduling.roster import roster


def save(tx, r):
    tx.put("referral-" + r["id"], r)
    for uid in (r["sender"], r["receiver"]):
        key = "referrals-" + uid
        listing = tx.get(key, {})
        if r["status"] == "Closed":
            listing.pop(r["id"], None)
        else:
            listing[r["id"]] = r
        tx.put(key, listing)


def send(tx, row, draft, now):
    if not draft.get("referral"):
        return
    from backend.features import policy as features

    features.ensure(tx.get("live", {}), "opd.referrals", now, row["facility"])
    d = draft["referral"]
    target = roster(tx, now.date(), {"role": "Reception"}).get(d["to"])
    check(
        target
        and target["state"] == "Active"
        and target["facility"] == row["facility"]
        and d["due"] >= str(now.date()),
        "Referral target or deadline changed.",
    )
    check(
        target["providerId"] == d["receiver"],
        "Receiving clinician changed. Review the referral.",
    )
    r = dict(
        d,
        id=uuid4().hex,
        source=row["id"],
        facility=row["facility"],
        sender=row["owner"],
        receiver=target["providerId"],
        patient=row["patient"],
        name=row["name"],
        status="Pending",
        at=now.isoformat(),
    )
    save(tx, r)
    notify(tx, "staff-" + r["receiver"], "incoming", now)
    row["referral"] = r["id"]


def alternatives(tx, actor, r, now):
    from backend.clinical.forms import template
    from backend.facilities.directory import DIRECTORY_KEY

    if r["sender"] != actor["id"] or r["status"] != "Pending":
        return []
    site = r.get("facility") or tx.get("encounter-" + r["source"], {}).get("facility")
    lanes = roster(tx, now.date(), {"role": "Reception"})
    return [
        dict(value=lane["id"], label=lane["label"], provider=lane["providerId"])
        for lane in lanes.values()
        if lane["facility"] == site
        and lane["state"] == "Active"
        and lane["providerId"] not in (r["receiver"], r["sender"])
        and template(tx.get(DIRECTORY_KEY), lane["service"])["kind"] != "unpublished"
    ]


def update(tx, actor, uid, data, now):
    from backend.scheduling.lanes import arrive, write_lane

    r = tx.get("referral-" + ref(uid))
    check(
        r and actor["id"] in (r["sender"], r["receiver"]), "Referral unavailable.", 403
    )
    live = tx.get("live")
    check(not live.get("pausedCare"), "Outpatient changes paused.")
    action = data.get("action")
    if action == "reassign":
        check(actor["id"] == r["sender"], "Referring clinician required.", 403)
        check(
            r["status"] == "Pending" and data.get("previous") == r["receiver"],
            "Referral changed. Refresh before reassigning.",
        )
        target = next(
            (
                x
                for x in alternatives(tx, actor, r, now)
                if x["value"] == data.get("to")
                and x["provider"] == data.get("provider")
            ),
            None,
        )
        check(target, "Choose a different active clinician at this facility.")
        previous = r["receiver"]
        listing = tx.get("referrals-" + previous, {})
        listing.pop(uid, None)
        tx.put("referrals-" + previous, listing)
        tx.put(
            "referral-transfer-" + data["request_id"].hex,
            dict(
                referral=uid,
                by=actor["id"],
                previous=previous,
                receiver=target["provider"],
                at=now.isoformat(),
                reason=string(data.get("reason"), 500),
            ),
        )
        r.update(
            to=target["value"], recipient=target["label"], receiver=target["provider"]
        )
        notify(tx, "staff-" + r["receiver"], "incoming", now)
    elif action == "close":
        check(
            actor["id"] == r["sender"] and r["status"] == "Returned",
            "Sender review required.",
            403,
        )
        r.update(status="Closed", closedAt=now.isoformat())
    else:
        lane = roster(tx, now.date(), actor).get(r["to"])
        check(
            actor["id"] == r["receiver"] and lane and lane["state"] == "Active",
            "Receiving clinician must be on duty.",
            403,
        )
        if action == "accept":
            from backend.admin.subscription import check_intake
            from backend.clinical.forms import template
            from backend.clinical.records import record_key
            from backend.facilities.directory import DIRECTORY_KEY

            check_intake(live, now.date())
            check(r["status"] == "Pending", "Already accepted.")
            check(
                template(tx.get(DIRECTORY_KEY), lane["service"])["kind"]
                != "unpublished",
                "Choose a published service.",
            )
            p = tx.get(record_key(r["patient"]))
            head = tx.get("lane-" + r["to"], empty_live())
            cmd = Command(
                request_id=data["request_id"],
                action="walkin",
                version=head["version"],
                day=now.date(),
                name=p["name"],
                phone=p["phone"],
                chart=p["id"],
            )
            ticket = arrive(tx, head, lane, cmd, actor, now)
            check(ticket["patient"] == p["id"], "Check chart identity.")
            ticket.update(referralFrom=uid, revision=1)
            write_lane(tx, lane, head)
            tx.put("ticket-" + ticket["id"], ticket)
            if tx.get(DIRECTORY_KEY).get("queueIndexed"):
                from backend.scheduling.visibility import index_ticket

                index_ticket(tx, ticket)
            r.update(status="Accepted", ticket=ticket["id"], acceptedAt=now.isoformat())
        else:
            check(
                action == "return"
                and r["status"] == "Accepted"
                and tx.get("encounter-" + r["ticket"], {}).get("signed"),
                "Sign the linked consultation before sending the report.",
            )
            r.update(
                status="Returned",
                report=string(data.get("report"), 2000),
                returnedAt=now.isoformat(),
            )
        notify(tx, "staff-" + r["sender"], "incoming", now)
    save(tx, r)
    return {"status": r["status"]}
