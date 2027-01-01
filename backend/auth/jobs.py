"""One person, several jobs.

In a small clinic one doctor may also run the desk, the billing and the pharmacy.
A manager works the front desk and the billing desk of every facility they manage.
A manager can also give any member of staff another job until a date. The account
keeps its own role. At another desk the server treats the request as coming from
that job, and keeps the account's own role in "post".
"""

from contextvars import ContextVar

from backend.auth.permissions import CLINICIANS, HOUSEKEEPING, OPERATIONS

FRONT = "Reception"
SUPERVISOR = "Finance supervisor"
TESTS = ("Lab operator", "Imaging operator", "Result verifier")
GIVEN = (FRONT, "Cashier", SUPERVISOR, "Pharmacist", *TESTS)
# Managing a facility already includes these.
MANAGED = (FRONT, SUPERVISOR)
# What a page may ask for: the jobs it suits, best first.
DESKS = {
    "billing": (SUPERVISOR, "Cashier"),
    "pharmacy": ("Pharmacist",),
    "diagnostics": TESTS,
    "laboratory": ("Lab operator",),
    "imaging": ("Imaging operator",),
    "results": ("Result verifier",),
}
assert set(GIVEN) == {FRONT, "Pharmacist", *OPERATIONS}
desk = ContextVar("desk", default="")


def current(jobs, day):
    """The extra jobs that have not ended, each with its facilities."""
    found = {
        job: {site: until for site, until in rows.items() if until >= day}
        for job, rows in (jobs or {}).items()
    }
    return {job: rows for job, rows in found.items() if rows}


def places(person, job, day, implied=True):
    """Facilities where a person also does a job. "*" means every facility."""
    found = set(current(person.get("jobs"), day).get(job, {}))
    if found and job == FRONT:
        # Reception is one desk for the whole clinic.
        found = {"*"}
    if implied and job in MANAGED and person.get("directoryScope"):
        found.add(person["directoryScope"])
    return found


def act_as(actor, names, day, implied=True):
    """The same person in one of these jobs, or unchanged when none is theirs."""
    if "post" in actor or actor["role"] in names:
        return actor
    for job in names:
        where = places(actor, job, day, implied)
        if where:
            return dict(actor, role=job, post=actor["role"], where=sorted(where))
    return actor


def front(actor, day):
    return act_as(actor, (FRONT,), day)


def beside(actor, day):
    """Keep a clinician's own role, and add the front desk when they also run it."""
    if actor["role"] not in (*CLINICIANS, *TESTS):
        return front(actor, day)
    return dict(actor, front=True) if places(actor, FRONT, day) else actor


def reception(actor):
    return actor["role"] == FRONT or bool(actor.get("front"))


def clinician(actor):
    return actor["role"] in CLINICIANS or actor.get("post") in CLINICIANS


def covers(actor, site):
    """A manager of one facility works the desk of that facility only."""
    return "where" not in actor or bool({"*", site} & set(actor["where"]))


def at_desk(actor, day):
    """Apply the desk this request was sent from."""
    wanted = desk.get()
    suits = DESKS.get(wanted, ())
    if wanted == "diagnostics" and actor["role"] in CLINICIANS:
        return actor
    return act_as(actor, suits, day)


def others(tx, plan, actor, job, site, day, implied=True):
    """Whether anyone else in the clinic can do this job at a facility today."""
    grants = plan.get("operations", {}).get(site, {}).get("grants", {})
    return any(
        m["enabled"]
        and m["id"] != actor["id"]
        and (
            (m["role"] == job and (job == FRONT or grants.get(m["id"], "") >= day))
            or bool({"*", site} & places(m, job, day, implied))
        )
        for m in tx.get("org-staff", {}).values()
    )


def may_hold(role, job):
    """Housekeeping accounts never see patients, so they take no other job."""
    return job in GIVEN and role != job and role != HOUSEKEEPING
