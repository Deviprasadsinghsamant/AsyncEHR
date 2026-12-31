from datetime import date, timedelta
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from backend.admin.organisation import staff_account, stage_invitation, summary
from backend.admin.subscription import notice, policy
from backend.admin.support import manages
from backend.auth.permissions import require_access
from backend.auth.staff import authenticate, staff_key
from backend.clinical.records import Batch
from backend.facilities.directory import DIRECTORY_KEY, commit, page, snapshot
from backend.facilities.models import Command, DoctorInvitation
from backend.features import policy as features
from backend.infrastructure.tenants import clinic, cookie_name, default_id
from backend.scheduling.queue import check, empty_live, phone_number, today
from backend.scheduling.roster import allocate, roster


class OutpatientSwitch(BaseModel):
    revision: int
    pause: bool = False


def facilities(store, staff_cookie):
    router = APIRouter(prefix="/api/v2/directory")

    def run(request, fn):
        def execute(get, put):
            tx = Batch(get)
            actor = authenticate(
                tx.get,
                request.cookies.get(cookie_name(staff_cookie), ""),
                directory=True,
            )
            now = today()
            check(
                not tx.get(DIRECTORY_KEY, {}).get("paused"),
                "Team and services setup is paused by your organisation.",
                403,
            )
            name = (
                ""
                if tx.get(DIRECTORY_KEY)
                else policy(tx.get("live", {}), now.date())["name"]
            )
            previous = sum(
                x["kind"] == "facility" and x["active"]
                for x in tx.get(DIRECTORY_KEY, {}).get("items", {}).values()
            )
            result = fn(tx, clinic.get() or default_id(), actor, now, name)
            if DIRECTORY_KEY in tx.modified:
                total = sum(
                    x["kind"] == "facility" and x["active"]
                    for x in tx.get(DIRECTORY_KEY)["items"].values()
                )
                if total > previous:
                    limit = features.current(tx.get("live", {}), now)["limits"].get(
                        "facilities"
                    )
                    check(
                        limit is None or total <= limit,
                        "Active facility limit reached. Contact the organisation owner.",
                        403,
                    )
            tx.flush(put)
            return result

        return store().run(execute)

    @router.get("")
    def directory(
        request: Request,
        offset: int = Query(0, ge=0),
        limit: int = Query(150, ge=1, le=200),
        token: str = Query("", max_length=64),
    ):
        def read(tx, tenant, actor, instant, name):
            day = str(instant.date())
            plan, rows = snapshot(tx, tenant, actor, day, name)
            result = page(plan, rows, actor, day, offset, limit, token)
            if not offset:
                result.update(
                    clinic=policy(tx.get("live", {}), instant.date())["name"],
                    planNotice=notice(tx.get("live", {}), instant.date())
                    if manages(actor)
                    else None,
                    wards=bool(plan.get("wardPilot")),
                    capabilities=features.caps(tx.get("live", {}), instant),
                    featureLabels=[
                        dict(key=r["key"], title=r["title"], setup=r["setup"])
                        for r in features.REGISTRY.values()
                    ]
                    if actor.get("directoryScope")
                    else [],
                    siteFeatures={
                        s["id"]: features.caps(tx.get("live", {}), instant, s["id"])
                        for s in plan["items"].values()
                        if s["kind"] == "facility"
                        and s["active"]
                        and actor.get("directoryScope") in ("*", s["id"])
                    },
                )
            return result

        return run(request, read)

    @router.post("")
    def save(request: Request, command: Command):
        return run(
            request,
            lambda tx, tenant, actor, now, name: commit(
                tx, tenant, actor, command, now, name
            ),
        )

    @router.get("/transition")
    def transition(request: Request, start: date, days: int = Query(7, ge=1, le=31)):
        """Bounded read-only reconciliation without returning any patient details."""
        from backend.scheduling.queue import day_key

        def read(tx, tenant, actor, now, name):
            require_access(actor, "directory.manage")
            plan = tx.get(DIRECTORY_KEY, {})
            live = tx.get("live", empty_live())
            check(plan.get("revision"), "Initialise the directory first.")
            check(
                bool(live.get("outpatientV2")) == bool(plan.get("outpatientV2")),
                "Directory and queue disagree. Pause and reconcile the migration.",
            )
            check(
                abs((start - now.date()).days) <= 365,
                "Choose a date within a year of today.",
                422,
            )
            dates = [start + timedelta(days=i) for i in range(days)]
            tx.prefetch([day_key(d) for d in dates])
            rows = []
            for day in dates:
                record = tx.get(day_key(day), {})
                appts = [
                    a
                    for a in record.get("appointments", [])
                    if a.get("status") == "Scheduled"
                ]
                unresolved = sum(
                    not plan["items"].get(a.get("assignment"), {}).get("active")
                    for a in appts
                )
                rows.append(
                    dict(
                        day=str(day),
                        bookings=len(appts),
                        unassigned=unresolved,
                        legacySlots=len(record.get("online", [])),
                    )
                )
            return dict(
                multi=bool(plan.get("outpatientV2")),
                activeLegacy=len(live["active"]),
                days=rows,
                asOf=now.isoformat(),
                revision=plan["revision"],
            )

        return run(request, read)

    @router.post("/outpatient")
    def switch(request: Request, data: OutpatientSwitch):
        def change(tx, tenant, actor, now, name):
            require_access(actor, "directory.manage")
            plan = tx.get(DIRECTORY_KEY, {})
            check(
                plan.get("revision") == data.revision and data.revision,
                "Refresh team settings.",
            )
            live = tx.get("live", empty_live())
            if not plan.get("outpatientV2"):
                features.ensure(live, "opd.parallel", now)
                check(
                    not data.pause and not live["active"],
                    "Finish all active queue tickets before switching.",
                )
                allocate(plan)
                plan["outpatientV2"] = True
                check(
                    any(
                        l["state"] in ("Active", "Upcoming", "Off duty", "On leave")
                        for l in roster(tx, now.date(), {"role": "Reception"}).values()
                    ),
                    "Add a current or upcoming assignment first.",
                )
            plan["revision"] += 1
            plan["pausedCare"] = data.pause
            live.update(
                outpatientV2=True, pausedCare=data.pause, version=live["version"] + 1
            )
            tx.put("live", live)
            tx.put(DIRECTORY_KEY, plan)
            tx.put(
                "outpatient-change-" + uuid4().hex,
                dict(
                    actor=actor["id"],
                    at=now.isoformat(),
                    revision=plan["revision"],
                    paused=data.pause,
                ),
            )
            return {"revision": plan["revision"]}

        return run(request, change)

    @router.post("/invite")
    def invite(request: Request, data: DoctorInvitation):
        def create(tx, tenant, actor, now, name):
            require_access(actor, "directory.manage")
            check(tx.get(DIRECTORY_KEY), "Initialise the directory first.")
            mobile = phone_number(data.phone)
            key = staff_key(mobile)
            roster = tx.get("org-staff", {})
            check(
                not tx.get(key) and mobile not in roster,
                "Staff already exists. Use the organisation console to replace an invitation.",
            )
            features.seats(tx.get("live", {}), roster, now)
            user = staff_account(data.name, "Doctor")
            token = stage_invitation(user)
            roster[mobile] = summary(user)
            tx.put(key, user)
            tx.put("org-staff", roster)
            tx.put(
                "facility-invite-" + uuid4().hex,
                {
                    "actor": actor["id"],
                    "target": user["id"],
                    "at": now.isoformat(),
                    "role": "Doctor",
                },
            )
            return {"invite": token}

        return run(request, create)

    return router
