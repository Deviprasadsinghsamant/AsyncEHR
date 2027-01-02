"""Pure decisions shared by owner previews, the API and background jobs."""

import logging
import os
from datetime import datetime, timezone

from fastapi import HTTPException

from backend.admin.subscription import policy as lifecycle
from backend.auth.permissions import HOUSEKEEPING, STAFF_ROLES
from backend.expansion.common import MODULES
from backend.scheduling.queue import check

CLINICAL = ("Doctor", "Dentist")
DESK = (*CLINICAL, "Reception")
REGISTRY = {}


def define(key, title, group, roles, requires=(), site=True, setup=""):
    REGISTRY[key] = dict(
        key=key,
        title=title,
        group=group,
        roles=roles,
        requires=requires,
        site=site,
        setup=setup,
    )


define(
    "opd.parallel",
    "Multiple consulting rooms",
    "Care",
    DESK,
    setup="Activate outpatient assignments in Team & services",
)
define("opd.referrals", "Clinician referrals", "Care", CLINICAL, ("opd.parallel",))
define(
    "intake.vitals",
    "Nursing intake",
    "Care",
    (*CLINICAL, "Nurse"),
    ("opd.parallel",),
    setup="Configure nursing coverage and service intake",
)
define(
    "pharmacy.counter",
    "Pharmacy counter and buying",
    "Care",
    (
        "Dentist",
        "Doctor",
        "Facility admin",
        "Finance supervisor",
        "Pharmacist",
    ),
    ("opd.parallel",),
    setup="Requires a pharmacy licence and an assigned pharmacist",
)
define(
    "facility.housekeeping",
    "Housekeeping, linen and medical waste",
    "Care",
    (*DESK, "Nurse", "Facility admin", HOUSEKEEPING),
    ("opd.parallel",),
    setup="A facility manager lists the places to clean",
)
define(
    "facility.roster",
    "Duty rosters, leave and attendance",
    "Care",
    STAFF_ROLES,
    ("opd.parallel",),
    setup="A facility manager adds the shifts and the people",
)
define("care.plans", "Treatment and ongoing care plans", "Care", CLINICAL, site=False)
define(
    "diagnostics.order",
    "Diagnostic orders",
    "Diagnostics",
    CLINICAL,
    ("opd.parallel",),
    setup="Activate operations and pricing",
)
define(
    "diagnostics.lab",
    "In-house laboratory",
    "Diagnostics",
    (*CLINICAL, "Lab operator", "Result verifier"),
    ("diagnostics.order",),
)
define(
    "diagnostics.imaging",
    "In-house imaging",
    "Diagnostics",
    (*CLINICAL, "Imaging operator", "Result verifier"),
    ("diagnostics.order",),
)
define(
    "diagnostics.release",
    "Patient release for new results",
    "Diagnostics",
    CLINICAL,
    ("diagnostics.order",),
)
define(
    "ward.admit",
    "Inpatient admissions",
    "Hospital",
    (*DESK, "Nurse"),
    ("opd.parallel",),
    setup="Requires ward rollout clearance and staffed beds",
)
define(
    "pharmacy.dispense",
    "Inpatient pharmacy",
    "Hospital",
    (*CLINICAL, "Pharmacist"),
    ("ward.admit",),
)
for module, (title, roles, description) in MODULES.items():
    define(
        "hospital." + module,
        title,
        "Hospital",
        roles,
        ("ward.admit",),
        setup="Requires approved pilot and module grants",
    )
define(
    "patient.booking",
    "Online appointment booking",
    "Patient access",
    (*DESK, "Patient"),
)
define(
    "patient.upload_requested",
    "Requested report uploads",
    "Patient access",
    (*CLINICAL, "Patient"),
    site=False,
)
define(
    "queue.display",
    "Waiting room displays",
    "Patient access",
    ("Facility admin",),
    ("opd.parallel",),
)
define(
    "ai.dictation",
    "Voice and chart assistance",
    "Automation",
    CLINICAL,
    setup="Requires configured service and patient permission",
)
define(
    "push.reminders",
    "Device reminders",
    "Automation",
    (
        *CLINICAL,
        "Patient",
        "Reception",
        "Finance supervisor",
        "Cashier",
        "Result verifier",
        "Facility admin",
    ),
    site=False,
    setup="Requires messaging setup and a registered device",
)
define(
    "analytics.kpi", "KPI reporting", "Reporting", ("Dentist", "Reception"), site=False
)
ROLES = (*STAFF_ROLES, "Patient")
# Contract definitions are immutable. Add a new version to introduce a new default.
clinic = {"patient.booking", "patient.upload_requested", "push.reminders"}
multi = clinic | {
    "opd.parallel",
    "opd.referrals",
    "intake.vitals",
    "diagnostics.order",
    "diagnostics.lab",
    "diagnostics.release",
    "queue.display",
}
PACKAGES = {
    "clinic@1": clinic,
    "multispecialty@1": multi,
    "hospital@1": multi | {"ward.admit", "diagnostics.imaging", "analytics.kpi"},
}
PACKAGES["legacy@1"] = PACKAGES["hospital@1"] | {
    "care.plans",
    "ai.dictation",
    "pharmacy.dispense",
    "pharmacy.counter",
    "facility.housekeeping",
    "facility.roster",
    *(
        "hospital." + m
        for m in (
            "emergency",
            "specialty",
            "network",
            "theatre",
            "icu",
            "maternity",
            "blood",
            "claims",
            "device",
            "exchange",
        )
    ),
}
LIMITS = ("doctors", "facilities", "aiMonthly")


def empty(plan="legacy@1"):
    return dict(plan=plan, overrides={}, facilities={}, limits={}, freeze=False)


def iso(now):
    return now.astimezone(timezone.utc).isoformat(timespec="seconds")


def valid_time(value):
    if value == "":
        return True
    try:
        return iso(datetime.fromisoformat(value)) == value
    except (TypeError, ValueError, OverflowError):
        return False


def display_policy(live):
    # Transactionally mirrored onto the paired screen registry to avoid one read per poll.
    return {
        k: live[k]
        for k in ("subscription", "entitlements", "managedFeatures")
        if k in live
    }


def current(live, now):
    doc = live.get("entitlements")
    if doc is None and not live.get("managedFeatures"):
        return empty()
    try:
        cfg = (
            doc["future"]
            if doc.get("starts") and doc["starts"] <= iso(now)
            else doc["current"]
        )
        if (
            valid_time(doc.get("starts", ""))
            and ("future" in doc) == bool(doc.get("starts"))
            and cfg["plan"] in PACKAGES
            and isinstance(cfg["overrides"], dict)
            and isinstance(cfg["limits"], dict)
            and isinstance(cfg["facilities"], dict)
            and isinstance(cfg["freeze"], bool)
            and all(
                k in REGISTRY
                and isinstance(v, dict)
                and v.get("mode") in ("allow", "deny")
                and valid_time(v.get("until", ""))
                for k, v in cfg["overrides"].items()
            )
            and all(
                isinstance(v, list)
                and all(k in REGISTRY and REGISTRY[k]["site"] for k in v)
                for v in cfg["facilities"].values()
            )
            and all(
                k in LIMITS and type(v) is int and v >= 0
                for k, v in cfg["limits"].items()
            )
        ):
            return cfg
    except (TypeError, KeyError, AttributeError):
        pass
    logging.warning(
        "Managed tenant has an invalid feature policy. Optional starts disabled."
    )
    return dict(
        empty("clinic@1"), invalid=True, freeze=True, limits={k: 0 for k in LIMITS}
    )


def decide(cfg, key, now, site="", *, restricted=False, role="", trail=()):
    if key not in REGISTRY or key in trail:
        return "Unknown or circular dependency"
    if cfg.get("invalid"):
        return "Policy needs repair"
    if key in os.getenv("DISABLED_FEATURES", "").split(","):
        return "Platform stop"
    if cfg["freeze"]:
        return "New work paused"
    if restricted:
        return "Subscription restricted"
    row = REGISTRY[key]
    if role and role not in row["roles"]:
        return "Outside this role"
    if key in cfg["facilities"].get(site, []):
        return "Excluded at this facility"
    flag = cfg["overrides"].get(key, {})
    mode = (
        flag.get("mode") if not flag.get("until") or iso(now) < flag["until"] else None
    )
    if mode == "deny":
        return "Clinic override"
    if not mode and key not in PACKAGES[cfg["plan"]]:
        return "Outside package"
    for dep in row["requires"]:
        if decide(cfg, dep, now, site, restricted=restricted, trail=trail + (key,)):
            return "Requires " + REGISTRY[dep]["title"]
    return ""


def restricted(live, now):
    return lifecycle(live, now.date())["state"] in ("restricted", "closed")


def enabled(live, key, now, site=""):
    return not decide(
        current(live, now), key, now, site, restricted=restricted(live, now)
    )


def ensure(live, key, now, site=""):
    reason = decide(
        current(live, now), key, now, site, restricted=restricted(live, now)
    )
    if reason:
        raise HTTPException(
            403,
            REGISTRY.get(key, {}).get("title", "Feature")
            + " unavailable. "
            + reason
            + ".",
            headers={"X-Feature-Denied": key},
        )


def caps(live, now, site=""):
    cfg = current(live, now)
    stopped = restricted(live, now)
    return {k: not decide(cfg, k, now, site, restricted=stopped) for k in REGISTRY}


def seats(live, roster, now):
    limit = current(live, now)["limits"].get("doctors")
    if limit is not None:
        count = sum(
            bool(x["enabled"]) and x["role"] in CLINICAL for x in roster.values()
        )
        check(
            count < limit,
            "Active doctor limit reached. Contact the organisation owner.",
            403,
        )


def site_for(plan, lane):
    return (
        plan.get("items", {}).get(lane, {}).get("facility", plan.get("primary", ""))
        if isinstance(lane, str)
        else plan.get("primary", "")
    )


def check_intake(live, now):
    if current(live, now)["freeze"]:
        check(False, "New work paused. Existing care remains available.", 403)
