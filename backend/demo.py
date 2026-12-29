"""Synthetic visits only for the explicitly enabled loopback demo."""

from datetime import timedelta
from uuid import uuid4

from backend.auth.staff import provision
from backend.scheduling.queue import day_key, empty_day, empty_live, today


def seed_directory(store):
    """Offer a working setup path once, without undoing later demo changes."""
    from backend.auth.staff import staff_key

    if store.run(lambda get, put: get("demo-directory-ready")):
        return
    if not store.run(lambda get, put: get(staff_key("9000000088"))):
        provision(store, "9000000088", "Dr. Asha Rao", "Doctor", "demo-visit-only")

    def grant(get, put):
        user = get(staff_key("9000000000"))
        roster = get("org-staff") or {}
        if user and "9000000000" in roster:
            user["directoryScope"] = "*"
            roster["9000000000"]["directoryScope"] = "*"
            put(staff_key("9000000000"), user)
            put("org-staff", roster)
            put("demo-directory-ready", {"seeded": True})

    store.run(grant)


def seed(store):
    seed_portal(store)
    seed_suggestions(store)
    seed_plan(store)
    if store.run(lambda get, put: get("live")):

        def roster(get, put):
            from backend.auth.staff import staff_key

            user = get(staff_key("9000000000"))
            if user and not get("org-staff"):
                put(
                    "org-staff",
                    {
                        "9000000000": {
                            k: user[k] for k in ("id", "name", "role", "enabled")
                        }
                    },
                )

        store.run(roster)
        seed_progress(store)
        return
    provision(store, "9000000000", "Dr. Riya Shah", "Dentist", "demo-visit-only")

    def create(get, put):
        now = today()
        current = empty_day()
        live = empty_live()
        names = [
            "Aditya Nair",
            "Ananya Sen",
            "Ravi Das",
            "Zoya Ali",
            "Vinay Patil",
            "Meera Kapoor",
            "Arjun Mehta",
            "Diya Iyer",
            "Rahul Sharma",
            "Nisha Rao",
            "Kabir Verma",
            "Aarav Joshi",
            "Priya Shah",
            "Neha Gupta",
        ]
        visits = [
            "Dental checkup",
            "Follow-up",
            "Root canal",
            "Teeth cleaning",
            "Consultation",
        ]
        for i, name in enumerate(names[:11]):
            arrived = now - timedelta(
                minutes=[152, 125, 97, 72, 43, 34, 24, 18, 12, 7, 3][i]
            )
            row = dict(
                id=uuid4().hex,
                name=name,
                phone=f"90000001{i:02}",
                arrived=arrived.isoformat(),
                token=f"A{i + 1:02}",
                priority=i == 7,
                appointment=None,
                day=str(now.date()),
                visit="Walk-in",
                status="Waiting",
            )
            if i < 5:
                row.update(
                    status="Completed",
                    ended=(arrived + timedelta(minutes=21)).isoformat(),
                )
                current["closed"].append(row)
            else:
                if i == 5:
                    row.update(
                        status="In consultation",
                        started=(now - timedelta(minutes=14)).isoformat(),
                    )
                live["active"].append(row)
        current["sequence"] = 11
        start = max(0, min(1260, now.hour * 60 + now.minute // 30 * 30 - 30))
        for j, i in enumerate([5, 8, 11, 12, 13]):
            h, m = divmod(start + j * 30, 60)
            appt = dict(
                id=uuid4().hex,
                time=f"{h:02}:{m:02}",
                name=names[i],
                visit=visits[j],
                duration=30,
                phone=f"90000001{i:02}",
                history=[],
                status="Checked in" if j < 2 else "Scheduled",
            )
            current["appointments"].append(appt)
            if j < 2:
                live["active"][i - 5].update(
                    appointment=appt["id"], visit=appt["visit"]
                )
        put("live", live)
        put(day_key(now.date()), current)

    store.run(create)
    seed_progress(store)


def seed_portal(store):
    """One repeatable, isolated portal example for the local demo launcher only."""
    from backend.auth.staff import digest, hasher
    from backend.clinical.records import Batch, issue, register
    from backend.infrastructure.storage import LocalStore

    if not isinstance(getattr(store,"root",store), LocalStore):
        raise ValueError("Never create sample records in a cloud database.")

    def example(get, put):
        if get("sample-portal"):
            return
        now = today()
        tx = Batch(get)
        actor = {"id": "demo", "name": "Dr. Riya Shah"}
        p = register(
            tx,
            dict(
                name="Mira Example", phone="9000000119", dob="1990-01-01", verified=True
            ),
            actor,
            now,
        )
        issue(
            tx,
            p,
            "Summary",
            dict(
                assessment="Fictional consultation",
                plan="Review visit",
                advice="Example instructions for the patient portal.",
            ),
            actor,
            now,
            True,
        )
        info = dict(
            id=uuid4().hex,
            scope="Patient",
            name=p["name"],
            account="demo-patient",
            enabled=True,
            expires=str(now.date() + timedelta(days=365)),
            evidence="Local sample",
        )
        p["grants"].append(info)
        tx.put(
            "portal-" + digest(info["account"]),
            dict(
                **{**info, "expires": int(now.timestamp()) + 31536000},
                patient=p["id"],
                password=hasher.hash("demo-visit-only"),
                failures=[],
            ),
        )
        tx.put("sample-portal", {"seeded": True})
        tx.flush(put)

    store.run(example)


def seed_suggestions(store):
    """An assessment with no clinical meaning for the local walkthrough."""
    from backend.clinical.records import Batch, catalogue, change_catalogue
    from backend.infrastructure.storage import LocalStore

    if not isinstance(store, LocalStore):
        raise ValueError("Synthetic examples require local storage.")

    def create(get, put):
        if get("demo-suggestions"):
            return
        tx = Batch(get)
        catalog = catalogue(tx)
        actor = dict(id="demo")
        med = next(
            (
                m
                for m in catalog["medicines"]
                if m["active"] and m["name"] == "Example Tablet"
            ),
            None,
        )
        if not med:
            change_catalogue(
                tx,
                dict(
                    kind="medicines", name="Example Tablet", revision=catalog["version"]
                ),
                actor,
            )
            med = catalog["medicines"][-1]
        for category, test in (
            ("Laboratory", "Example lab test"),
            ("Imaging", "Example scan"),
        ):
            change_catalogue(
                tx,
                dict(
                    kind="protocols",
                    verified=True,
                    revision=catalog["version"],
                    phrase="Demo review",
                    basis="Fictional demo only",
                    category=category,
                    test=test,
                    medicine=med["id"] if category == "Laboratory" else "",
                ),
                actor,
            )
        tx.put("demo-suggestions", dict(seeded=True))
        tx.flush(put)

    store.run(create)


def seed_progress(store):
    from backend.auth.staff import digest
    from backend.billing.ledger import bill
    from backend.clinical import progress, treatment
    from backend.clinical.records import Batch, catalogue, record_key
    from backend.infrastructure.storage import LocalStore
    from backend.scheduling.queue import Command, execute

    if not isinstance(store, LocalStore):
        raise ValueError("Demo only")

    def create(get, put):
        if get("sample-progress"):
            return
        tx = Batch(get)
        account = tx.get("portal-" + digest("demo-patient"))
        if not account:
            return
        key = record_key(account["patient"])
        p = tx.get(key)
        if not p or p.get("courses") or p.get("draft") or p.get("lastTreatment"):
            return
        template = next(
            (
                x
                for x in catalogue(tx).get("plans", [])
                if x["name"] == "Demo restoration - 5 sittings"
                and x["active"]
                and x["author"] == "demo"
            ),
            None,
        )
        if not template:
            return
        now = today()
        start = now - timedelta(days=10)
        second = start + timedelta(days=7)
        if tx.get("money-" + str(second.date()), {}).get("close"):
            return
        actor = dict(id="demo", role="Dentist", name="Dr. Riya Shah")
        plan = treatment.patient_copy(tx, p, dict(template, start=str(start.date())))
        p["lastTreatment"] = plan
        treatment.quote(
            tx, p, dict(expires=str(now.date() + timedelta(days=30))), actor, start
        )
        course = p["courses"][0]
        course["shared"] = True
        for i, at in enumerate([start, second], 1):
            progress.update(
                p,
                "sitting-status",
                dict(course=course["id"], sitting=i, completed=True),
                at,
            )
        d = dict(id=course["quote"], selected=[0, 1], evidence="Demo only")
        bill(tx, p, "accept", d, actor, start)
        bill(tx, p, "invoice", d, actor, second)
        bill(
            tx,
            p,
            "pay",
            dict(
                id=p["timeline"][0]["id"], amount=150000, confirmed=True, method="Cash"
            ),
            actor,
            second,
        )
        day = now.date() + timedelta(days=4)
        if not tx.get(day_key(day), {}).get("appointments"):
            cmd = Command(
                action="book",
                version=tx.get("live")["version"],
                request_id=uuid4(),
                day=day,
                time="11:00",
                visit="Interim review",
                name=p["name"],
                phone=p["phone"],
            )
            booking = execute(tx.get, tx.put, cmd, actor, now, patient=p["id"])
            progress.update(
                p,
                "link-sitting",
                dict(course=course["id"], sitting=3, appointment=booking["record"]),
                now,
            )
        p["version"] += 1
        tx.put(key, p)
        tx.put("sample-progress", dict(seeded=True))
        tx.flush(put)

    store.run(create)


def seed_plan(store):
    from backend.clinical.records import Batch, catalogue, change_catalogue
    from backend.infrastructure.storage import LocalStore

    if not isinstance(store, LocalStore):
        raise ValueError("Demo only")

    def create(get, put):
        if get("sample-plan"):
            return
        tx = Batch(get)
        c = catalogue(tx)
        med = next(
            (
                x
                for x in c["medicines"]
                if x["active"] and x["name"] == "Example Tablet"
            ),
            None,
        )
        rx = (
            []
            if med is None
            else [
                dict(
                    id=med["id"],
                    dose="Example dose",
                    route="Oral",
                    timing="Example timing",
                    duration="Example duration",
                    quantity="Example quantity",
                    directions="Fictional example only",
                )
            ]
        )
        change_catalogue(
            tx,
            dict(
                kind="plans",
                revision=c["version"],
                name="Demo restoration - 5 sittings",
                rx=rx,
                notes="Fictional example. Review the treatment site and optional work.",
                terms="Optional items are quoted only when selected.",
                tests=["Example laboratory test", "Example scan"],
                sessions=[
                    dict(label=label, gap=0 if i == 0 else 7)
                    for i, label in enumerate(
                        [
                            "Assessment",
                            "Preparation",
                            "Interim review",
                            "Restoration",
                            "Final review",
                        ]
                    )
                ],
                lines=[
                    dict(name="Example assessment", price=50000, sitting=1),
                    dict(name="Example preparation", price=150000, sitting=2),
                    dict(name="Example restoration", price=300000, sitting=4),
                    dict(
                        name="Optional filling", price=80000, sitting=4, included=False
                    ),
                ],
            ),
            {"id": "demo"},
        )
        tx.put("sample-plan", dict(seeded=True))
        tx.flush(put)

    store.run(create)
