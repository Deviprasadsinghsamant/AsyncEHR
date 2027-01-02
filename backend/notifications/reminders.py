"""Small-clinic outbox. No external side effects in retryable Firestore transactions."""

from datetime import datetime, timedelta
from uuid import uuid4

from backend.auth.staff import digest
from backend.clinical.records import Batch, check, require, string
from backend.notifications import delivery
from backend.scheduling.queue import day_key

DEVICES = "push-devices"
BOX = "push-outbox"
WORKFLOW_STAFF = (
    "Doctor",
    "Reception",
    "Finance supervisor",
    "Cashier",
    "Result verifier",
    "Facility admin",
    "Nurse",
    "Pharmacist",
    "Lab operator",
    "Imaging operator",
    "Housekeeping",
)


def bind(tx, actor, cookie, data, now):
    doctor = actor["role"] == "Dentist" or (
        actor["role"] in WORKFLOW_STAFF and tx.get("live", {}).get("outpatientV2")
    )
    check(doctor or actor.get("scope") == "Patient", "Notifications unavailable.", 403)
    device = digest(string(data.get("device"), 64))
    devices = tx.get(DEVICES, {})
    # A browser belongs to only one signed-in identity at a time.
    if data.get("enabled") is True:
        from backend.features import policy as features

        features.ensure(tx.get("live", {}), "push.reminders", now)
        check(delivery.config(), "Web push is not configured.", 503)
        token = string(data.get("token"), 4096)
        require(len(token) >= 30, "Invalid registration.")
        devices = {
            k: v
            for k, v in devices.items()
            if v["token"] != token and v["until"] > now.timestamp()
        }
        check(device in devices or len(devices) < 150, "Device limit reached.")
        account, _, session = cookie.partition(".")
        devices[device] = dict(
            token=token,
            owner=actor["id"],
            role=actor["role"],
            target="doctor" if doctor else actor["patient"],
            auth=account if doctor else "portal-" + digest(account),
            session=digest(session),
            quiet=not doctor and data.get("quiet") is True,
            until=int(now.timestamp()) + 30 * 86400,
        )
    elif devices.get(device, {}).get("owner") == actor["id"]:
        devices.pop(device, None)
    tx.put(DEVICES, devices)


def enqueue(box, devices, target, kind, now, event, deadline):
    for key, item in devices.items():
        match = item["target"] == target
        if item["target"] == "doctor":
            match = (
                target == "doctor" and item.get("role", "Dentist") == "Dentist"
            ) or target == "staff-" + item["owner"]
        if not match or item["until"] <= now:
            continue
        identity = digest(event + key + item["owner"])
        if identity not in box and len(box) >= 1800:
            continue
        if identity not in box:
            box[identity] = dict(
                device=key,
                owner=item["owner"],
                kind=kind,
                due=now,
                deadline=deadline,
                attempt=0,
                scheduled=event.startswith("slot-"),
            )
        yield identity


def notify(tx, target, kind, instant):
    if not delivery.config():
        return
    now = int(instant.timestamp())
    from backend.features import policy as features

    if not features.enabled(tx.get("live", {}), "push.reminders", instant):
        return
    devices = tx.get(DEVICES, {})
    if devices:
        box = tx.get(BOX, {})
        if list(enqueue(box, devices, target, kind, now, uuid4().hex, now + 86400)):
            tx.put(BOX, box)


def collect(tx, instant, box, devices):
    now = int(instant.timestamp())
    current = set()
    patients = any(d["target"] != "doctor" for d in devices.values())
    for day in (instant.date(), instant.date() + timedelta(days=1)):
        appointments = tx.get(day_key(day), {}).get("appointments", [])
        for a in appointments:
            if a["status"] != "Scheduled":
                continue
            start = int(
                datetime.fromisoformat(f"{day}T{a['time']}")
                .replace(tzinfo=instant.tzinfo)
                .timestamp()
            )
            recipient = "staff-" + a["providerId"] if a.get("providerId") else "doctor"
            for target, lead in ((recipient, 900), (a.get("patient"), 86400)):
                if target and 0 < start - now <= lead:
                    event = f"slot-{a['id']}-{start}"
                    current.update(
                        enqueue(box, devices, target, "reminder", now, event, start)
                    )
        if patients:
            for key, x in tx.get(f"test-reminders-{day}", {}).items():
                start = int(
                    datetime.fromisoformat(x["start"])
                    .replace(tzinfo=instant.tzinfo)
                    .timestamp()
                )
                if 0 < start - now <= 86400:
                    event = f"slot-{key}-{start}"
                    current.update(
                        enqueue(
                            box, devices, x["patient"], "reminder", now, event, start
                        )
                    )
    if instant.hour >= 8:
        for item in tx.get("inbox", {}).get("items", []):
            if (
                item["kind"] == "Recall"
                and item["state"] == "Open"
                and not item.get("facility")
                and item["due"] == str(instant.date())
            ):
                current.update(
                    enqueue(
                        box,
                        devices,
                        "staff-" + item["author"] if item.get("author") else "doctor",
                        "reminder",
                        now,
                        "slot-" + item["id"],
                        int(instant.replace(hour=23, minute=59, second=59).timestamp()),
                    )
                )
    for key in list(box):
        if box[key]["scheduled"] and key not in current:
            del box[key]


def authorized(tx, d, now):
    account = tx.get(d["auth"], {})
    if not account.get("enabled") or account["id"] != d["owner"] or now >= d["until"]:
        return False
    if d["target"] == "doctor":
        return (
            account["role"] in ("Dentist", *WORKFLOW_STAFF)
            and account["role"] == d.get("role", "Dentist")
            and account["sessions"].get(d["session"], 0) > now
        )
    return (
        account["scope"] == "Patient"
        and account["patient"] == d["target"]
        and account["session"] == d["session"]
        and min(account["expires"], account.get("expiry", 0)) > now
    )


def dispatch(store, instant):
    now = int(instant.timestamp())

    def claim(get, put):
        tx = Batch(get)
        devices = tx.get(DEVICES, {})
        if not devices:
            return []
        from backend.features import policy as features

        if not features.enabled(tx.get("live", {}), "push.reminders", instant):
            if tx.get(BOX, {}):
                put(BOX, {})
            return []
        previous = tx.get(BOX, {})
        box = {k: v.copy() for k, v in previous.items() if v["deadline"] > now}
        collect(tx, instant, box, devices)
        if tx.get("live", {}).get("outpatientV2") and any(
            d["target"] == "doctor" and d["until"] > now for d in devices.values()
        ):
            from backend.actions.escalation import recipients

            end = int(
                (instant + timedelta(days=1))
                .replace(hour=0, minute=0, second=0, microsecond=0)
                .timestamp()
            )
            for uid in recipients(tx, instant):
                for ident in enqueue(
                    box,
                    devices,
                    "staff-" + uid,
                    "reminder",
                    now,
                    "workflow-" + str(instant.date()),
                    end,
                ):
                    box[ident]["workflow"] = True
        jobs = []
        for key, item in list(box.items()):
            d = devices.get(item["device"])
            if not d or d["owner"] != item["owner"]:
                del box[key]
                continue
            if item["due"] > now or item["attempt"] >= 5 or len(jobs) >= 8:
                continue
            if d.get("quiet") and (instant.hour >= 21 or instant.hour < 8):
                resume = instant.replace(hour=8, minute=0, second=0, microsecond=0)
                if instant.hour >= 21:
                    resume += timedelta(days=1)
                item["due"] = int(resume.timestamp())
                continue
            if not authorized(tx, d, now):
                del box[key]
                continue
            item.update(
                due=now + max(180, 60 * 2 ** item["attempt"]),
                attempt=item["attempt"] + 1,
            )
            jobs.append((key, item.copy(), d))
        if previous != box:
            put(BOX, box)
        return jobs

    jobs = store.run(claim)

    # Check the current device and grant again after the transaction has committed.
    def verify(get, put):
        tx = Batch(get)
        from backend.features import policy as features

        if not features.enabled(tx.get("live", {}), "push.reminders", instant):
            return []
        current = tx.get(DEVICES, {})
        scheduled = {key: job for key, job, _ in jobs if job["scheduled"]}
        if scheduled:
            collect(tx, instant, scheduled, current)
        eligible = set()
        if any(item.get("workflow") for _, item, _ in jobs):
            from backend.actions.escalation import recipients

            eligible = recipients(tx, instant)
        return [
            job
            for job in jobs
            if (not job[1]["scheduled"] or job[0] in scheduled)
            and (not job[1].get("workflow") or job[2]["owner"] in eligible)
            and current.get(job[1]["device"]) == job[2]
            and authorized(tx, job[2], now)
        ]

    if jobs:
        jobs = store.run(verify)
    results = [
        (
            key,
            item,
            d,
            delivery.send(
                d["token"],
                (("/c/" + store.code + "/") if hasattr(store, "code") else "")
                + (
                    "portal"
                    if d["target"] != "doctor"
                    else "care"
                    if d.get("role", "Dentist") == "Dentist"
                    else "desk"
                ),
                item["kind"],
            ),
        )
        for key, item, d in jobs
    ]

    def settle(get, put):
        devices = get(DEVICES) or {}
        box = get(BOX) or {}
        changed = False
        issues = []
        counts = {}
        for key, item, d, status in results:
            if box.get(key) != item:
                continue
            counts[status] = counts.get(status, 0) + 1
            if status == "invalid" and devices.get(item["device"]) == d:
                del devices[item["device"]]
                changed = True
            if status == "invalid" or (
                status == "retry"
                and (item["attempt"] >= 5 or item["due"] >= item["deadline"])
            ):
                issues.append(
                    dict(
                        id=uuid4().hex,
                        target=d["target"],
                        staff=d["owner"] if d["target"] == "doctor" else "",
                        kind=item["kind"],
                        at=instant.isoformat(),
                        reason="Device expired"
                        if status == "invalid"
                        else "Delivery failed",
                    )
                )
            if status != "retry":
                box[key]["due"] = item["deadline"]
        if counts:
            from backend.scheduling.queue import IST

            day = str(instant.astimezone(IST).date())
            address = "pilot-delivery-" + day[:7]
            month = get(address) or {}
            daily = month.setdefault(day, {})
            for field, count in {**counts, "failed": len(issues)}.items():
                daily[field] = daily.get(field, 0) + count
            put(address, month)
        if issues:
            inbox = get("inbox") or {"items": []}
            # Do not silently discard unresolved failures on a busy day.
            inbox["deliveryIssues"] = issues + inbox.get("deliveryIssues", [])
            put("inbox", inbox)
        if changed:
            put(DEVICES, devices)
        put(BOX, box)

    if results:
        store.run(settle)
    return {"processed": len(results), "retry": sum(r[-1] == "retry" for r in results)}
