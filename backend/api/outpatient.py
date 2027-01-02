"""Scoped configuration, intake and clinical handoff commands."""

from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from backend.auth.jobs import beside
from backend.auth.permissions import CLINICIANS, require_access
from backend.auth.staff import authenticate, digest
from backend.clinical import forms, intake, quality, referrals
from backend.clinical.records import Action, Batch, as_date, check, record_key, ref
from backend.clinical.service import audit, perform
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import cookie_name
from backend.scheduling.queue import empty_live
from backend.wards.rollout import enabled as hospital_enabled


class Mutation(BaseModel):
    request_id: UUID
    action: str = Field(max_length=40)
    data: dict


def outpatient(store, cookie, demo, clock):
    router = APIRouter(prefix="/api/v2")

    def run(
        request,
        fn,
        command=None,
        resource="",
        recheck=None,
        *,
        legacy_read=False,
        guard=None,
    ):
        def execute(get, put):
            tx = Batch(get)
            actor = authenticate(
                tx.get, request.cookies.get(cookie_name(cookie), ""), directory=True
            )
            now = clock()
            plan = tx.get(DIRECTORY_KEY, {})
            if not legacy_read or command:
                check(plan.get("outpatientV2"), "Parallel outpatient care is off.")
            if command:
                if guard:
                    guard(tx, command, plan, now)
                key = "opd-event-" + command.request_id.hex
                sig = digest(
                    actor["id"]
                    + request.url.path
                    + resource
                    + command.model_dump_json()
                )
                previous = tx.get(key)
                if previous:
                    check(previous["signature"] == sig, "Request ID already used.")
                    if recheck:
                        recheck(tx, actor, plan, now)
                    return previous["result"]
            result = fn(tx, actor, plan, now)
            if not command and isinstance(result, dict) and "staff" in result:
                from backend.admin.subscription import policy
                from backend.features import policy as features

                result.update(
                    capabilities=features.caps(
                        tx.get("live", {}), now, plan.get("primary", "")
                    ),
                    siteCapabilities={
                        k: features.caps(tx.get("live", {}), now, k)
                        for k in result.get("sites", {})
                    },
                    clinic=policy(tx.get("live", {}), now.date())["name"],
                    multi=True,
                    hasWards=hospital_enabled(demo()) and bool(plan.get("wardPilot")),
                    demo=demo(),
                )
            if command:
                tx.put(
                    key,
                    {
                        "signature": sig,
                        "result": result,
                        "actor": actor["id"],
                        "action": command.action,
                        "at": now.isoformat(),
                        "resource": resource,
                    },
                )
            tx.flush(put)
            return result

        return store().run(execute)

    def nurses(tx):
        return {
            a["id"]: a["name"]
            for a in tx.get("org-staff", {}).values()
            if a["enabled"] and a["role"] == "Nurse"
        }

    @router.get("/clinical-quality")
    def review_template(request: Request, service: str, revision: int | None = None):
        def read(tx, actor, plan, now):
            return quality.context(tx, actor, plan, now, service, revision)[0]

        return run(request, read)

    @router.get("/clinical-quality/report")
    def quality_report(
        request: Request, service: str, revision: int, start: str, end: str
    ):
        def read(tx, actor, plan, now):
            return quality.report(tx, actor, plan, now, service, revision, start, end)

        return run(request, read)

    @router.post("/clinical-quality")
    def quality_command(request: Request, cmd: Mutation):
        def save(tx, actor, plan, now):
            return quality.save(tx, actor, plan, now, cmd)

        def recheck(tx, actor, plan, now):
            quality.authorise(tx, actor, plan, now, cmd, replay=True)

        return run(request, save, cmd, recheck=recheck)

    @router.get("/clinical-config")
    def config(request: Request, facility: str):
        def read(tx, actor, plan, now):
            require_access(actor, "directory.manage", ref(facility))
            services = {
                k: forms.template(plan, k)
                for k, v in plan["items"].items()
                if v.get("facility") == facility
                and v["kind"] == "service"
                and v["active"]
            }
            return dict(
                services=services,
                packs={k: forms.pack(plan["items"][k]["specialty"]) for k in services},
                detailed={
                    k: dict(
                        name=name,
                        headings=list(forms.headings(name).values()),
                        private=[
                            label
                            for key, label in forms.headings(name).items()
                            if key in forms.PRIVATE
                        ],
                    )
                    for k in services
                    if (name := forms.detailed(plan["items"][k]["specialty"]))
                },
                nurses=nurses(tx) if actor.get("directoryScope") == "*" else {},
                coverage=plan.get("nurses", {})
                if actor.get("directoryScope") == "*"
                else {},
                revision=plan["revision"],
            )

        return run(request, read)

    @router.post("/clinical-config")
    def configure(request: Request, cmd: Mutation):
        def save(tx, actor, plan, now):
            d = cmd.data
            check(
                not plan.get("paused") and plan["revision"] == d.get("revision"),
                "Refresh the directory before saving.",
            )
            if cmd.action == "publish":
                forms.publish(tx, actor, plan, d, now)
                target = d["service"]
            else:
                require_access(actor, "directory.manage")
                target = ref(d.get("nurse"))
                check(
                    cmd.action == "coverage" and target in nurses(tx),
                    "Choose an enabled nurse.",
                )
                selected = d.get("lanes")
                check(
                    isinstance(selected, list)
                    and len(selected) <= 30
                    and all(
                        plan["items"].get(ref(k), {}).get("kind") == "assignment"
                        and plan["items"][k]["active"]
                        for k in selected
                    ),
                    "Choose up to 30 active duties.",
                )
                coverage = plan.setdefault("nurses", {})
                if selected:
                    through = as_date(d.get("through"))
                    check(through >= now.date(), "Coverage has expired.")
                    coverage[target] = dict(
                        lanes=list(set(selected)), through=str(through)
                    )
                else:
                    coverage.pop(target, None)
            plan["revision"] += 1
            tx.put(DIRECTORY_KEY, plan)
            audit(tx, actor, cmd.action, "", now, target)
            return {"revision": plan["revision"]}

        from backend.features.guards import coverage

        return run(request, save, cmd, guard=coverage)

    @router.get("/intakes")
    def worklist(request: Request, lane: str = ""):
        def read(tx, actor, plan, now):
            choices = intake.duties(tx, actor, now)
            key = lane or next(iter(choices), "")
            check(not key or key in choices, "Duty unavailable.", 403)
            tickets = tx.get("lane-" + key, empty_live())["active"] if key else []
            return dict(
                staff=actor,
                wards=hospital_enabled(demo()) and bool(plan.get("wardPilot")),
                lanes=[dict(id=x["id"], label=x["label"]) for x in choices.values()],
                lane=key,
                tickets=[
                    {
                        k: t.get(k)
                        for k in (
                            "id",
                            "token",
                            "name",
                            "status",
                            "urgent",
                            "acknowledged",
                            "revision",
                        )
                    }
                    for t in tickets
                    if t["status"] in ("Intake", "Waiting", "In consultation")
                ],
            )

        return run(request, read)

    @router.get("/intakes/{uid}")
    def open_intake(request: Request, uid: str):
        def read(tx, actor, plan, now):
            lane, head, item, data = intake.context(tx, actor, uid, now)
            patient = tx.get(record_key(item["patient"]))
            audit(tx, actor, "intake-open", patient["id"], now, uid)
            return dict(
                data,
                header=intake.header(patient),
                units=intake.UNITS,
                status=item["status"],
                token=item["token"],
                ticketRevision=item["revision"],
                duty=lane["label"],
            )

        return run(request, read)

    @router.post("/intakes/{uid}/observations")
    def observations(request: Request, uid: str, cmd: Mutation):
        def save(tx, actor, plan, now):
            lane, _, item, prior = intake.context(tx, actor, uid, now)
            if (
                cmd.action == "record"
                and item["status"] != "Intake"
                and not prior.get("values")
            ):
                from backend.features import policy as features

                features.ensure(
                    tx.get("live", {}), "intake.vitals", now, lane["facility"]
                )
            result = intake.update(
                tx, actor, uid, dict(cmd.data, action=cmd.action), now
            )
            audit(tx, actor, "intake-" + cmd.action, cmd.data["patient"], now, uid)
            return result

        return run(request, save, cmd, uid)

    @router.get("/referrals")
    def inbox(request: Request):
        def read(tx, actor, plan, now):
            check(actor["role"] in CLINICIANS, "Clinician required.", 403)
            from backend.scheduling.roster import roster

            allowed = roster(tx, now.date(), actor)
            return {
                "items": [
                    dict(r, alternatives=referrals.alternatives(tx, actor, r, now))
                    for r in tx.get("referrals-" + actor["id"], {}).values()
                    if r["sender"] == actor["id"]
                    or allowed.get(r["to"], {}).get("state") == "Active"
                ]
            }

        return run(request, read)

    @router.post("/referrals/{uid}")
    def referral(request: Request, uid: str, cmd: Mutation):
        def save(tx, actor, plan, now):
            check(actor["role"] in CLINICIANS, "Clinician required.", 403)
            result = referrals.update(
                tx,
                actor,
                uid,
                dict(cmd.data, action=cmd.action, request_id=cmd.request_id),
                now,
            )
            audit(
                tx,
                actor,
                "referral-" + cmd.action,
                tx.get("referral-" + uid)["patient"],
                now,
                uid,
            )
            return result

        def recheck(tx, actor, plan, now):
            r = tx.get("referral-" + ref(uid))
            check(
                actor["role"] in CLINICIANS
                and r
                and actor["id"] in (r["sender"], r["receiver"]),
                "Referral unavailable.",
                403,
            )
            if actor["id"] != r["sender"]:
                from backend.scheduling.roster import roster

                check(
                    roster(tx, now.date(), actor).get(r["to"], {}).get("state")
                    == "Active",
                    "Duty unavailable.",
                    403,
                )

        return run(request, save, cmd, uid, recheck)

    @router.post("/encounters/{uid}/actions")
    def encounter_action(request: Request, uid: str, cmd: Action):
        return perform(
            store(),
            request.cookies.get(cookie_name(cookie), ""),
            cmd,
            demo=demo(),
            scoped=ref(uid),
        )

    from backend.actions.dashboard import mount as pending
    from backend.api.expansion import mount as hospital
    from backend.api.operations import mount
    from backend.api.wards import mount as wards

    services_gate = hospital(router, run, Mutation, store, demo)
    ward_gate = wards(router, run, Mutation, store, demo)
    pending(router, run, store, demo, ward_gate, services_gate)
    from backend.actions import routing

    @router.get("/actions/request/{uid}")
    def request_detail(request: Request, uid: str):
        return run(
            request,
            lambda tx, actor, plan, now: routing.detail(tx, actor, plan, now, uid),
        )

    @router.get("/actions/delivery/{uid}")
    def delivery_detail(request: Request, uid: str):
        return run(
            request,
            lambda tx, actor, plan, now: routing.recipient(tx, actor, plan, now, uid),
        )

    @router.post("/actions")
    def handle_request(request: Request, command: Mutation):
        def execute(tx, actor, plan, now):
            return routing.change(tx, actor, plan, now, command.action, command.data)

        # Receipts contain no chart or assignment data. Commands never replay writes.
        return run(request, execute, command)

    from backend.api.history import mount as history

    history(router, run, Mutation, store, demo, ward_gate, services_gate)
    from backend.api.bookings import mount as bookings

    def at_front(request, fn, command=None, recheck=None, **options):
        """The same routes, for people who also run the front desk."""

        def wear(f):
            return lambda tx, actor, plan, now: f(
                tx, beside(actor, str(now.date())), plan, now
            )

        return run(
            request,
            wear(fn),
            command,
            recheck=wear(recheck) if recheck else None,
            **options,
        )

    bookings(router, at_front, Mutation)
    from backend.api.transfers import mount as transfers

    transfers(router, at_front, Mutation)
    from backend.api.safety import mount as safety

    safety(router, run, Mutation)
    from backend.api.library import mount as library

    library(router, run, Mutation)
    from backend.api.pharmacy import mount as pharmacy

    pharmacy(router, run, Mutation)
    from backend.api.housekeeping import mount as housekeeping

    housekeeping(router, run, Mutation, lambda: hospital_enabled(demo()))
    from backend.api.rota import mount as rosters

    rosters(router, run, Mutation)
    mount(router, run, Mutation)
    return router
