"""Repeatable two-room demo for the local, fictional-data launcher only."""

from backend.auth.staff import provision, staff_key
from backend.demo import seed_directory, seed_portal
from backend.facilities.bootstrap import practitioner_id, propose, stable
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import DIRECTORY, scope
from backend.scheduling.queue import empty_live, today
from backend.scheduling.roster import allocate

CODE = "org-000000000002"
MANAGER = "9000000068"


DEPARTMENTS = {
    "9000000061": ("Ravi Lab", "Lab operator"),
    "9000000062": ("Neha Imaging", "Imaging operator"),
    "9000000063": ("Pia Verifier", "Result verifier"),
    "9000000064": ("Raj Cashier", "Cashier"),
    "9000000065": ("Anu Finance", "Finance supervisor"),
}


def seed_operations(get, put, plan, service=""):
    if not plan or "operations" in plan:
        return
    site = plan["primary"]
    team = get("org-staff")
    plan["operations"] = {
        site: dict(
            enabled=True,
            approvedBy="Local demo",
            grants={team[n]["id"]: "2099-12-31" for n in DEPARTMENTS},
        )
    }
    book = dict(version=3, items={})
    for i, (code, name, category, price) in enumerate(
        [
            ("OPD", "General consultation", "Consultation", 60000),
            ("CBC", "Complete blood count", "Laboratory", 50000),
            ("XR", "Chest X-ray", "Imaging", 90000),
        ],
        1,
    ):
        entry = dict(
            code=code,
            name=name,
            department=category,
            category=category,
            price=price,
            version=i,
            active=True,
            service=service if code == "OPD" else "",
            template="",
            requirements="",
            facility=site,
            by="Local demo",
            effective=today().isoformat(),
        )
        book["items"][code] = entry
        put(f"tariff-version-{site}-{i}", entry)
    put("tariff-" + site, book)
    put(DIRECTORY_KEY, plan)


def seed_parallel(root):
    if not isinstance(root, LocalStore):
        raise ValueError("Local demo only.")
    store = scope(root, CODE)
    staff = store.run(lambda get, put: get("org-staff") or {})
    for n, (name, role) in DEPARTMENTS.items():
        if n not in staff:
            provision(store, n, name, role, "demo-visit-only")
    from backend.expansion.common import seed as seed_expansion
    from backend.wards.directory import seed as seed_wards

    if "9000000066" not in staff:
        provision(store, "9000000066", "Mira Pharmacy", "Pharmacist", "demo-visit-only")
    if "9000000067" not in staff:
        provision(
            store, "9000000067", "Hema Housekeeping", "Housekeeping", "demo-visit-only"
        )
    if MANAGER not in staff:
        provision(store, MANAGER, "Kavya Manager", "Facility admin", "demo-visit-only")

        def everywhere(get, put):
            key, team = staff_key(MANAGER), get("org-staff")
            put(key, dict(get(key), directoryScope="*"))
            team[MANAGER]["directoryScope"] = "*"
            put("org-staff", team)

        store.run(everywhere)
    if "9000000078" not in staff:
        provision(store, "9000000078", "Nisha Nurse", "Nurse", "demo-visit-only")
    if "9000000077" not in store.run(lambda get, put: get("org-staff") or {}):
        provision(store, "9000000077", "Meera Nurse", "Nurse", "demo-visit-only")
    if store.run(lambda get, put: get("live")):
        from backend.clinical.records import Batch
        from backend.scheduling.visibility import activate

        def upgrade(get, put):
            tx = Batch(get)
            plan = tx.get(DIRECTORY_KEY)
            seed_operations(tx.get, tx.put, plan, stable(CODE, "demo/service"))
            seed_wards(tx.get, tx.put, plan, today())
            seed_expansion(tx.get, tx.put, plan)
            if plan and not plan.get("wardPilot"):
                plan["wardPilot"] = True
                tx.put(DIRECTORY_KEY, plan)
            if plan and "nurses" not in plan:
                plan["nurses"] = {
                    tx.get("org-staff")["9000000077"]["id"]: dict(
                        lanes=list(plan["prefixes"]), through="2099-12-31"
                    )
                }
                tx.put(DIRECTORY_KEY, plan)
            if plan and "queueVisibility" not in plan:
                activate(tx, plan)
                plan["queueVisibility"] = True
                tx.put(DIRECTORY_KEY, plan)
            tx.flush(put)

        store.run(upgrade)
        return
    for phone, name, role in (
        ("9000000000", "Dr. Riya Shah", "Dentist"),
        ("9000000001", "Aarav Reception", "Reception"),
    ):
        if phone not in store.run(lambda get, put: get("org-staff") or {}):
            provision(store, phone, name, role, "demo-visit-only")
    seed_directory(store)
    seed_portal(store)

    def setup(get, put):
        team = get("org-staff")
        title = "Riverside Outpatient Centre"
        plan = propose(CODE, title, team, today().date())
        rows = plan["items"]

        def add(kind, **values):
            uid = stable(CODE, "demo/" + kind)
            rows[uid] = dict(
                kind=kind, id=uid, active=True, facility=plan["primary"], **values
            )
            return uid

        dept = add("department", name="Medicine")
        service = add(
            "service",
            name="General consultation",
            department=dept,
            specialty=stable(CODE, "specialty/General medicine"),
            duration=30,
            fee=None,
            intake=False,
        )
        room = add("room", resource="Room", name="Room 2")
        duty = rows[stable(CODE, "solo")]
        duty.update(weekdays=list(range(7)), opens="00:00", closes="23:45")
        add(
            "assignment",
            **{
                k: duty[k]
                for k in (
                    "weekdays",
                    "opens",
                    "closes",
                    "start",
                    "end",
                    "leaveFrom",
                    "leaveThrough",
                )
            },
            service=service,
            room=room,
            practitioner=practitioner_id(CODE, team["9000000088"]["id"]),
        )
        plan.update(
            revision=1,
            wardPilot=True,
            outpatientV2=True,
            queueIndexed=True,
            queueVisibility=True,
        )
        allocate(plan)
        seed_operations(get, put, plan, service)
        seed_wards(get, put, plan, today())
        seed_expansion(get, put, plan)
        plan["nurses"] = {
            team["9000000077"]["id"]: dict(
                lanes=list(plan["prefixes"]), through="2099-12-31"
            )
        }
        put(DIRECTORY_KEY, plan)
        put(
            "live",
            dict(
                empty_live(),
                outpatientV2=True,
                subscription=dict(
                    state="active",
                    name=title,
                    through="2099-12-31",
                    grace=0,
                    reference="Synthetic",
                ),
            ),
        )

    store.run(setup)

    def index(get, put):
        directory = get(DIRECTORY) or {"codes": []}
        if CODE not in directory["codes"]:
            directory["codes"].append(CODE)
            put(DIRECTORY, directory)

    root.run(index)
