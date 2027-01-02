"""Fill one empty clinic with invented staff, patients and visits, to show the product.

The owner runs this from a trusted terminal and types the password there. It refuses a
clinic that already has its own departments or any of the sample logins, and it never
changes existing staff or charts. Every name is invented.

    python -m operations.showcase --project PROJECT --clinic CLINIC
    python -m operations.showcase --project PROJECT --clinic CLINIC --today
"""

import argparse
import os
import time
from datetime import timedelta
from getpass import getpass
from uuid import uuid4

import pyotp
from fastapi import HTTPException

from backend.admin.subscription import policy
from backend.auth.staff import digest, hasher, staff_key
from backend.clinical.records import Batch, issue, record_key, register
from backend.facilities.bootstrap import practitioner_id, propose, stable
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import clinic as tenant
from backend.operations import bookings, slots
from backend.scheduling import lanes
from backend.scheduling.queue import Command, check, empty_live, today
from backend.scheduling.roster import allocate

MARK = "showcase"
# These are printed in the public project guide, so they must never open a live clinic.
PUBLIC = ("demo-visit-only", "demo-owner-only")
DENTIST, DOCTOR, DESK = "9000000000", "9000000088", "9000000001"
MANAGER = "9000000068"
NURSE, PHARMACY, CLEANING = "9000000077", "9000000066", "9000000067"
STAFF = {
    DENTIST: ("Dr. Riya Shah", "Dentist"),
    DOCTOR: ("Dr. Asha Rao", "Doctor"),
    DESK: ("Aarav Reception", "Reception"),
    NURSE: ("Meera Nurse", "Nurse"),
    "9000000078": ("Nisha Nurse", "Nurse"),
    "9000000061": ("Ravi Lab", "Lab operator"),
    "9000000062": ("Neha Imaging", "Imaging operator"),
    "9000000063": ("Pia Verifier", "Result verifier"),
    "9000000064": ("Raj Cashier", "Cashier"),
    "9000000065": ("Anu Finance", "Finance supervisor"),
    PHARMACY: ("Mira Pharmacy", "Pharmacist"),
    CLEANING: ("Hema Housekeeping", "Housekeeping"),
    MANAGER: ("Kavya Manager", "Facility admin"),
}
PORTAL = "Mira Example"
# An invented patient needs no yearly renewal, unlike the access given to real people.
PORTAL_DAYS = 3650
# Name, birth date, doctor, days since the last visit, complaint, finding, plan
PATIENTS = (
    (PORTAL, "1990-01-01", DOCTOR, 21, "Seasonal cough", "Chest clear", "Rest, fluids"),
    ("Aditya Nair", "1984-06-18", DOCTOR, 35, "Headache", "Normal exam", "Diary"),
    ("Zoya Ali", "1996-11-02", DOCTOR, 60, "Tiredness", "Mild pallor", "Blood count"),
    (
        "Vinay Patil",
        "1971-03-27",
        DOCTOR,
        14,
        "Knee pain",
        "Mild swelling",
        "Exercises",
    ),
    (
        "Ananya Sen",
        "1992-08-09",
        DENTIST,
        28,
        "Tooth sensitivity",
        "Worn edge",
        "Review",
    ),
    ("Kabir Verma", "1979-12-15", DENTIST, 45, "Bleeding gums", "Plaque", "Cleaning"),
    ("Diya Iyer", "2001-05-30", DENTIST, 90, "Checkup", "No decay seen", "Six months"),
    ("Rahul Sharma", "1966-02-11", DENTIST, 7, "Broken filling", "Chipped", "Refill"),
)
QUEUE = PATIENTS[1:7]


def ready(tx, now):
    """Stop before any change when this is not an empty clinic."""
    check(tx.get("org-staff"), "No clinic has this code. Nothing was changed.", 404)
    live = tx.get("live", empty_live())
    state = policy(live, now.date())["state"]
    check(
        state not in ("restricted", "closed"),
        "This clinic's subscription has ended. Extend it in the owner console first.",
    )
    check(
        not tx.get(DIRECTORY_KEY) and not live.get("outpatientV2"),
        "This clinic already has its own departments. Nothing was changed.",
    )
    check(
        not live["active"],
        "Visits are still open: "
        + ", ".join(f"{t['token']} from {t['day']}" for t in live["active"][:5])
        + ". Sign in as this clinic's dentist and press Finish visit or Mark left.",
    )
    tx.prefetch([staff_key(n) for n in STAFF])
    taken = [n for n in STAFF if tx.get(staff_key(n))]
    check(not taken, "These logins already exist: " + ", ".join(taken))
    return live


def accounts(tx, hashes, seed):
    roster = tx.get("org-staff", {})
    for number, (name, role) in STAFF.items():
        user = dict(id=uuid4().hex, name=name, role=role, enabled=True)
        if number in (DENTIST, MANAGER):
            user["directoryScope"] = "*"
        roster[number] = dict(user)
        tx.put(
            staff_key(number),
            dict(
                user,
                password=hashes[number],
                totp=seed,
                sessions={},
                mfa_sessions=[],
                failures=[],
            ),
        )
    tx.put("org-staff", roster)
    return roster


def departments(tx, code, live, now):
    """Two more doctors beside the clinic's own dentist, who keeps the first chair."""
    from backend.demo_outpatient import seed_operations

    team = tx.get("org-staff")
    own = {k: v for k, v in team.items() if k not in STAFF}
    plan = propose(code, policy(live, now.date())["name"], own, now.date())
    rows, site = plan["items"], plan["primary"]

    def add(kind, tag, **values):
        key = stable(code, "showcase/" + tag)
        rows[key] = dict(kind=kind, id=key, active=True, facility=site, **values)
        return key

    def duty(tag, number, service, room):
        add(
            "assignment",
            tag,
            practitioner=practitioner_id(code, team[number]["id"]),
            service=service,
            room=room,
            start=str(now.date()),
            end=None,
            weekdays=list(range(7)),
            # A demonstration can happen at any hour.
            opens="00:00",
            closes="23:45",
            leaveFrom=None,
            leaveThrough=None,
        )

    medicine = add("department", "medicine", name="Medicine")
    consult = add(
        "service",
        "consult",
        name="General consultation",
        department=medicine,
        specialty=stable(code, "specialty/General medicine"),
        duration=30,
        fee=None,
        intake=False,
    )
    duty("doctor", DOCTOR, consult, add("room", "room", resource="Room", name="Room 2"))
    chair = add("room", "chair", resource="Chair", name="Chair 2")
    duty("dentist", DENTIST, stable(code, "dental-consult"), chair)
    plan.update(revision=1, outpatientV2=True, queueIndexed=True, queueVisibility=True)
    allocate(plan)
    seed_operations(tx.get, tx.put, plan, consult)
    plan["nurses"] = {
        team[NURSE]["id"]: dict(lanes=list(plan["prefixes"]), through="2099-12-31")
    }
    tx.put(DIRECTORY_KEY, plan)
    live.update(outpatientV2=True, pausedCare=False, version=live["version"] + 1)
    tx.put("live", live)
    return site


def machines(tx, site, now):
    """Two places to book tests, so that the earliest free time can be shown."""
    for name, category, modality, minutes in (
        ("X-ray 1", "Imaging", "X-ray", 15),
        ("Sample counter", "Laboratory", "Laboratory", 10),
    ):
        slots.save(
            tx,
            site,
            dict(
                revision=slots.rooms(tx, site)["revision"],
                name=name,
                category=category,
                modality=modality,
                weekdays=list(range(7)),
                opens="08:00",
                closes="20:00",
                pause=[],
                minutes=minutes,
                limit=30,
                urgent=2,
                services=[],
                preparation="",
                active=True,
            ),
            now,
        )
    bookings.fill(tx, site, now, True)


def person(tx, number):
    member = tx.get("org-staff")[number]
    return dict(id=member["id"], name=member["name"], role=member["role"])


def patients(tx, now, portal, password):
    """Charts with one earlier visit each. One patient can open the portal."""
    charts = {}
    for n, (name, born, doctor, days, complaint, exam, plan) in enumerate(PATIENTS):
        actor, then = person(tx, doctor), now - timedelta(days=days)
        phone = f"90000001{n:02}"
        p = register(tx, dict(name=name, phone=phone, dob=born), person(tx, DESK), then)
        note = dict(
            complaint=complaint,
            exam=exam,
            assessment="Example only",
            plan=plan,
            advice="Come back if it gets worse.",
            followUp="",
            tests=[],
            teeth=[],
        )
        visit = issue(
            tx,
            p,
            "Visit",
            dict(note, history="", allergies="", current="", rx=[], attested=True),
            actor,
            then,
        )
        issue(
            tx,
            p,
            "Summary",
            dict(note, visit=visit["id"], registration="DEMO ONLY"),
            actor,
            then,
            True,
        )
        p["profile"]["allergies"] = "None known"
        charts[name] = p["id"]
        if name == PORTAL:
            info = dict(
                id=uuid4().hex,
                scope="Patient",
                name=name,
                account=portal,
                enabled=True,
                expires=str(now.date() + timedelta(days=PORTAL_DAYS)),
                evidence="Invented patient for demonstrations",
            )
            p["grants"].append(info)
            tx.put(
                "portal-" + digest(portal),
                dict(
                    info,
                    expires=int(now.timestamp()) + PORTAL_DAYS * 86400,
                    patient=p["id"],
                    password=password,
                    failures=[],
                ),
            )
    return charts


def command(tx, now, lane, action, **more):
    """The same step that the front desk takes, so that every list stays right."""
    plan = tx.get(DIRECTORY_KEY)
    return lanes.execute(
        tx,
        Command(
            request_id=uuid4(),
            version=tx.get("lane-" + lane, empty_live())["version"],
            directoryRevision=plan["revision"],
            assignment=lane,
            action=action,
            **more,
        ),
        person(tx, DESK),
        now,
        tx.get("live"),
    )


def lane_of(tx, number):
    plan = tx.get(DIRECTORY_KEY)
    mine = practitioner_id(tenant.get(), person(tx, number)["id"])
    return next(
        k
        for k, r in plan["items"].items()
        if r["kind"] == "assignment" and r["practitioner"] == mine and r["active"]
    )


def fill_today(tx, now):
    """Put the sample patients in today's queue. Earlier sample visits are closed."""
    mark = tx.get(MARK)
    check(mark, "Set up the sample clinic first, without --today.")
    added = 0
    for name, _, doctor, *_ in QUEUE:
        chart, lane = mark["charts"][name], lane_of(tx, doctor)
        row = tx.get(record_key(chart))
        open_ = [
            t
            for t in tx.get("lane-" + lane, empty_live())["active"]
            if t.get("patient") == chart
        ]
        if any(t["day"] == str(now.date()) for t in open_):
            continue
        for ticket in open_:
            if ticket["status"] != "In consultation":
                command(
                    tx,
                    now,
                    lane,
                    "leave",
                    day=now.date(),
                    id=ticket["id"],
                    reason="Earlier demonstration",
                )
        command(
            tx,
            now,
            lane,
            "walkin",
            day=now.date(),
            name=row["name"],
            phone=row["phone"],
            chart=chart,
        )
        added += 1
    return added


def build(store, code, password, seed, now=None):
    """Everything in order. Logins are saved last, so a failure leaves none behind."""
    from backend.demo_housekeeping import plan_cleaning
    from backend.demo_pharmacy import stock
    from backend.demo_roster import plan_roster

    now = now or today()
    # Hashing is slow on purpose, so it happens before the clinic is touched.
    hashes = {n: hasher.hash(password) for n in STAFF}
    secret, portal = hasher.hash(password), code + "-patient"

    def create(get, put):
        tx = Batch(get)
        live = ready(tx, now)
        accounts(tx, hashes, seed)
        site = departments(tx, code, live, now)
        machines(tx, site, now)
        charts = patients(tx, now, portal, secret)
        stock(tx.get, tx.put, now)
        plan_cleaning(tx.get, tx.put, now)
        plan_roster(tx.get, tx.put, now)
        tx.put(MARK, dict(charts=charts, portal=portal, at=now.isoformat()))
        tx.flush(put)

    token = tenant.set(code)
    try:
        store.run(create)
    finally:
        tenant.reset(token)
    return portal


def refresh(store, code, now=None):
    from backend.demo_roster import renew_roster

    def change(get, put):
        tx = Batch(get)
        added = fill_today(tx, now or today())
        renew_roster(tx, now or today())
        tx.flush(put)
        return added

    token = tenant.set(code)
    try:
        return store.run(change)
    finally:
        tenant.reset(token)


def choose_password():
    while True:
        found = getpass("Password for every sample login (15 characters or more): ")
        if found.strip().lower() in PUBLIC:
            print(
                "That password is printed in the public project guide. Choose another."
            )
        elif not 15 <= len(found) <= 128 or found != found.strip():
            print("Use 15 to 128 characters, without a space at either end.")
        elif found != getpass("Type it again: "):
            print("The two did not match.")
        else:
            return found


def choose_code(code):
    """One authenticator entry opens every sample login."""
    seed = pyotp.random_base32()
    print(
        "\nIn your authenticator app, add an account and choose to enter a setup key."
    )
    print("  Account name:", code + " demo")
    print("  Setup key:   ", " ".join(seed[i : i + 4] for i in range(0, 32, 4)))
    print("  Type of key:  Time based\n")
    while not pyotp.TOTP(seed).verify(input("Six-digit code it shows now: ").strip()):
        print("That code did not match. Try the next one.")
    return seed


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--project", required=True)
    parser.add_argument("--clinic", required=True)
    parser.add_argument("--today", action="store_true", help="fill today's queue again")
    args = parser.parse_args()
    from backend.infrastructure.storage import CloudStore
    from backend.infrastructure.tenants import default_id, scope

    store = scope(CloudStore(args.project, default_id()), args.clinic)
    if not args.today:

        def first(get, put):
            tx = Batch(get)
            live = ready(tx, today())
            team = len(tx.get("org-staff", {}))
            return policy(live, today().date()), team

        plan, team = store.run(first)
        print(f"Clinic: {plan['name']} ({args.clinic}), with {team} staff of its own.")
        print(
            f"This adds {len(STAFF)} sample staff, {len(PATIENTS)} invented patients "
            "and a sample pharmacy."
        )
        print("The clinic changes from one doctor to several. That cannot be undone.")
        if input("Type the clinic name to go on: ").strip() != plan["name"]:
            raise SystemExit("Stopped. Nothing was changed.")
        password = choose_password()
        portal = build(store, args.clinic, password, choose_code(args.clinic))
        print("\nDone. Staff sign in with a mobile number, your password and the code:")
        for number, (name, role) in STAFF.items():
            print(f"  {number}  {role:<20} {name}")
        print(f"Patient portal: {portal}, with the same password and no code.")
        if plan.get("through"):
            print(
                "Subscription ends",
                plan["through"],
                "- extend it in the owner console.",
            )
    print("Patients added to today's queue:", refresh(store, args.clinic))


if __name__ == "__main__":
    if os.getenv("K_SERVICE"):
        raise SystemExit("Run this from a trusted terminal.")
    started = time.time()
    try:
        main()
    except HTTPException as problem:
        raise SystemExit(problem.detail) from None
    print(f"Finished in {time.time() - started:.0f} seconds.")
