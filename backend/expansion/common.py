from backend.auth.staff import digest
from backend.clinical.records import check, record_key, ref, string
from backend.wards import directory

D = "Doctor"
N = "Nurse"
R = "Reception"
F = "Finance supervisor"
B = "Lab operator"
V = "Result verifier"
M = "Dentist"
MODULES = {
    "emergency": ("Emergency", (D, N, R), "Rapid intake, reassessment and disposition"),
    "specialty": (
        "Specialty consults",
        (D,),
        "Private notes and reviewed patient summaries",
    ),
    "network": (
        "Referral network",
        (D, M),
        "Partner requests, return reports and follow-up",
    ),
    "theatre": (
        "Operating theatre",
        (D, N),
        "Room schedule, safety checks and recovery",
    ),
    "icu": ("Intensive care", (D, N), "Unit allocation, reviews and step-down"),
    "maternity": ("Maternity", (D, N), "Episode, delivery record and linked newborns"),
    "blood": (
        "Blood bank",
        (D, N, B, V),
        "Quarantine, independent checks and traceability",
    ),
    "claims": ("Insurance", (F,), "Coverage, claims, denials and remittances"),
    "device": (
        "Device readings",
        (D, N),
        "Staged observations and bedside verification",
    ),
    "exchange": (
        "Record exchange",
        (D,),
        "Consented import, export and acknowledgements",
    ),
}
KEY = "expansion-v1"


def seed(get, put, plan):
    if not plan or get(KEY):
        return
    staff = get("org-staff")
    operator = staff["9000000000"]
    configs = {}
    for module, (_, roles, _) in MODULES.items():
        primary = staff["9000000088"]
        grants = {
            p["id"]: p["role"]
            for number, p in staff.items()
            if p["role"] in roles
            and number
            in (
                "9000000000",
                "9000000001",
                "9000000088",
                "9000000077",
                "9000000078",
                "9000000061",
                "9000000063",
                "9000000065",
            )
        }
        configs[module] = dict(
            active=True,
            grants=grants,
            clinical=primary["name"],
            operations=operator["name"],
            training="Local rehearsal only",
            recovery="Pause new work and reconcile active cases",
            revision=1,
        )
    put(KEY, dict(site=plan["primary"], modules=configs))


def require(ok):
    check(ok, "Access to this workflow is restricted.", 403)


def field(d, k, n=500):
    return string(d.get(k), n)


def option(d, k, values):
    value = field(d, k, 120)
    check(value in values, "Select a valid " + k + ".", 422)
    return value


def unique(tx, domain, value, case):
    key = "sim-" + domain + "-" + digest(value.strip().casefold())
    check(not tx.get(key), "Reference already recorded.")
    tx.put(key, dict(case=case))


def patient(tx, d):
    p = tx.get(record_key(d.get("patient")))
    check(
        p and field(d, "identity", 6).upper() == p["id"][-6:].upper(),
        "Confirm the correct chart.",
    )
    return p


def identify(c, d):
    check(
        c.get("patient")
        and field(d, "identity", 6).upper() == c["patient"][-6:].upper(),
        "Check the chart code.",
    )


def staff(tx, config, module, mid, role):
    key = ref(mid)
    person = next(
        (
            x
            for x in tx.get("org-staff").values()
            if x["id"] == key and x["enabled"] and x["role"] == role
        ),
        None,
    )
    check(
        person and config["modules"][module]["grants"].get(key) == role,
        "Choose an authorised team member.",
    )
    return key


def stay(tx, c, actor, now):
    claim = tx.get("admission-claim-" + c["patient"], {})
    r = tx.get("admission-" + claim["id"]) if claim.get("stay") else None
    check(
        r
        and r["status"] == "Admitted"
        and r["stay"] == c.get("stay", r["stay"])
        and not r.get("summary")
        and not r.get("transfer"),
        "Choose a current inpatient with no pending ward transfer or signed discharge.",
    )
    if actor["role"] in (D, N):
        book = tx.get(directory.KEY)
        require(
            directory.access(tx, book, actor, r["ward"], now)
            and actor["id"] in (r["doctor"], r["nurse"])
        )
    c["stay"] = r["stay"]
    return r


def lock(tx, key, c, release=False):
    key = "unit-lock-" + key
    owner = tx.get(key, {})
    if release:
        check(owner.get("id") == c["id"], "Resource ownership changed.")
        tx.put(key, {})
    else:
        check(not owner, "Resource already assigned.")
        tx.put(key, dict(id=c["id"]))


def guard(tx, r, c, release=False):
    guards = r.setdefault("unitCases", {})
    if release:
        check(guards.get(c["id"]) == c["module"], "Review the linked stay.")
        guards.pop(c["id"])
    else:
        check(not r.get("offer"), "Resolve the pending shift handover first.")
        check(c["id"] not in guards, "Case already linked.")
        guards[c["id"]] = c["module"]
    tx.put("admission-" + r["id"], r)
