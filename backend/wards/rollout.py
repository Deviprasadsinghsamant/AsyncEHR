"""Single-facility rollout. No demo accounts, sample clinical content or blanket grants."""

import os

from fastapi import Request

from backend.auth.permissions import require_access
from backend.clinical.records import as_date, check, ref, string
from backend.clinical.service import audit
from backend.expansion.common import KEY as SERVICES
from backend.expansion.common import MODULES
from backend.expansion.specialties import PACKS
from backend.facilities.bootstrap import practitioner_id
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.storage import CloudStore, LocalStore
from backend.infrastructure.tenants import clinic, default_id
from backend.wards.directory import KEY

ROLES = {"wards": ("Reception", "Pharmacist"), **{k: v[1] for k, v in MODULES.items()}}


def enabled(demo):
    from backend.demo_outpatient import CODE

    tenant = clinic.get() or default_id()
    if demo:
        return tenant == CODE
    return bool(
        tenant
        and tenant != CODE
        and os.getenv("K_SERVICE")
        and os.getenv("FIRESTORE_PROJECT")
        and not os.getenv("FIRESTORE_EMULATOR_HOST")
        and tenant in os.getenv("HOSPITAL_TENANTS", "").split(",")
    )


def boundary(store, demo):
    db = store()
    check(
        enabled(demo)
        and isinstance(getattr(db, "root", db), LocalStore if demo else CloudStore),
        "Hospital services unavailable.",
        404,
    )


def current_clinician(plan, member, today):
    profile = plan["items"].get(
        practitioner_id(clinic.get() or default_id(), member), {}
    )
    return profile.get("active", True) and (
        not profile.get("validThrough") or profile["validThrough"] >= str(today)
    )


def verify(tx, plan, actor, d):
    site = ref(d.get("facility"))
    require_access(actor, "directory.manage", site)
    item = plan["items"].get(site, {})
    check(
        site == plan["primary"] and item.get("active") and item["kind"] == "facility",
        "Choose the active primary facility.",
        403,
    )
    return site


def status(tx, plan, actor, d, now):
    site = verify(tx, plan, actor, d)
    config = tx.get(SERVICES, {})
    book = tx.get(KEY, {})
    staff = {
        s["id"]: dict(role=s["role"], name=s["name"])
        for s in tx.get("org-staff", {}).values()
        if s["enabled"]
    }
    modules = {"wards": book.get("release", {}), **config.get("modules", {})}
    return dict(
        version=plan["revision"],
        today=str(now.date()),
        people=staff,
        roles=ROLES,
        names={"wards": "Wards and pharmacy", **{k: v[0] for k, v in MODULES.items()}},
        packs=list(PACKS),
        active=bool(plan.get("wardPilot")),
        site=site,
        modules={
            k: {
                f: v[f]
                for f in (
                    "clinical",
                    "operations",
                    "training",
                    "recovery",
                    "evidence",
                    "through",
                    "active",
                    "specialties",
                    "resource",
                )
                if f in v
            }
            for k, v in modules.items()
        },
    )


def configure(tx, plan, actor, action, d, now):
    site = verify(tx, plan, actor, d)
    check(
        not plan.get("paused") and plan["revision"] == d.get("version"),
        "Refresh facility settings.",
    )
    module = d.get("module")
    check(isinstance(module, str) and module in ROLES, "Choose a service.", 422)
    book = tx.get(KEY)
    config = tx.get(SERVICES)
    if not book:
        check(
            action == "release"
            and module == "wards"
            and not config
            and not plan.get("wardPilot"),
            "Set up inpatient services first.",
        )
        book = dict(facility=site, version=1, paused=True, wards={}, release={})
        config = dict(
            site=site,
            modules={
                k: dict(active=False, grants={}, through={}, revision=0)
                for k in MODULES
            },
        )
    check(
        config and config["site"] == site == book["facility"] and "release" in book,
        "Check facility setup.",
    )
    settings = book["release"] if module == "wards" else config["modules"][module]
    members = {x["id"]: x for x in tx.get("org-staff", {}).values() if x["enabled"]}
    member = ""
    if action == "release":
        check(
            plan.get("operations", {}).get(site, {}).get("enabled")
            and not plan.get("pausedCare"),
            "Activate facility billing and outpatient care first.",
        )
        clinical = members.get(ref(d.get("clinical")))
        operations = members.get(ref(d.get("operations")))
        check(
            clinical
            and clinical["role"] in ("Doctor", "Dentist")
            and clinical.get("registration")
            and current_clinician(plan, clinical["id"], now.date())
            and operations
            and clinical["id"] != operations["id"],
            "Choose a registered clinical lead and a separate operations lead.",
        )
        check(
            not settings.get("evidence"), "This service already has a release record."
        )
        settings.update(
            clinical=clinical["name"],
            clinicalId=clinical["id"],
            operations=operations["name"],
            operationsId=operations["id"],
            training=string(d.get("training"), 500),
            recovery=string(d.get("recovery"), 500),
            evidence=string(d.get("evidence"), 160),
            grants={},
            through={},
            active=False,
        )
        if module in ("device", "exchange"):
            settings["resource"] = string(d.get("resource"), 60)
        if module == "wards":
            plan["wardPilot"] = True
    else:
        check(
            action == "access" and settings.get("evidence"),
            "Record the service review first.",
        )
        member = ref(d.get("member"))
        person = members.get(member)
        if d.get("through"):
            expiry = as_date(d["through"])
            check(
                expiry >= now.date() and person and person["role"] in ROLES[module],
                "Choose an eligible member and coverage date.",
            )
            if person["role"] in ("Doctor", "Dentist"):
                check(
                    person.get("registration")
                    and current_clinician(plan, member, now.date()),
                    "A current registered clinician is required.",
                )
            if module == "specialty":
                selected = d.get("specialties")
                check(
                    isinstance(selected, list)
                    and 0 < len(selected) <= len(PACKS)
                    and all(isinstance(k, str) and k in PACKS for k in selected),
                    "Choose approved specialties.",
                )
                settings.setdefault("specialties", {})[member] = sorted(set(selected))
            settings["grants"][member] = person["role"]
            settings["through"][member] = str(expiry)
        else:
            check(member in settings["grants"], "Assignment already removed.")
            for key in ("grants", "through", "specialties"):
                settings.get(key, {}).pop(member, None)
    settings["revision"] = settings.get("revision", 0) + 1
    plan["revision"] += 1
    if module == "wards":
        book["version"] += 1
        tx.put(KEY, book)
    if module != "wards" or action == "release":
        tx.put(SERVICES, config)
    tx.put(DIRECTORY_KEY, plan)
    tx.put(
        f"hospital-rollout-{plan['revision']}",
        dict(
            site=site,
            module=module,
            actor=actor["id"],
            at=now.isoformat(),
            action=action,
            member=member,
            settings=settings,
        ),
    )
    audit(tx, actor, "hospital-" + action, "", now, member or site)
    return dict(version=plan["revision"])


def mount(router, run, mutation, store, demo):
    @router.post("/hospital/setup")
    def setup(request: Request, cmd: mutation):
        boundary(store, demo())
        check(not demo(), "Use demo service settings.", 404)

        def invoke(tx, user, plan, now):
            if cmd.action == "status":
                return status(tx, plan, user, cmd.data, now)
            return configure(tx, plan, user, cmd.action, cmd.data, now)

        def recheck(tx, user, plan, now):
            verify(tx, plan, user, cmd.data)

        return run(
            request, invoke, None if cmd.action == "status" else cmd, recheck=recheck
        )
