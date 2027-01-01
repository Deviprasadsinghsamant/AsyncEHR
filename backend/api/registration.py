from fastapi import APIRouter, Request

from backend.admin.subscription import check_intake, policy
from backend.auth.jobs import front
from backend.auth.staff import authenticate, digest
from backend.clinical.records import Action, Batch, check
from backend.clinical.service import audit
from backend.facilities.directory import DIRECTORY_KEY
from backend.features import policy as features
from backend.infrastructure.tenants import cookie_name
from backend.registration import identity, migration, recovery
from backend.scheduling.queue import empty_live, today

IMPORTS = (
    "rehearse",
    "import-history",
    "preview",
    "stage",
    "resume",
    "discard",
    "commit",
)
READS = ("import-history", "lookup", "profile", "outages", "preview", "resume")


def registration(store, cookie):
    router = APIRouter()

    @router.post("/api/registration")
    def dispatch(request: Request, cmd: Action):
        def run(get, put):
            tx = Batch(get)
            actor = authenticate(
                tx.get, request.cookies.get(cookie_name(cookie), ""), directory=True
            )
            live = tx.get("live", empty_live())
            now = today()
            intake = (
                actor["role"] == "Dentist"
                or front(actor, str(now.date()))["role"] == "Reception"
            )
            manager = actor.get("directoryScope") == "*" and actor["role"] in (
                "Dentist",
                "Doctor",
                "Facility admin",
                "Reception",
            )
            importer = manager and (intake or actor["role"] == "Doctor")
            action, d = cmd.action, cmd.data
            check(intake or manager, "Registration access required.", 403)
            if action == "home":
                jobs = tx.get(migration.JOBS, {}) if importer else {}
                return {
                    "staff": actor,
                    "clinic": policy(live, now.date())["name"],
                    "multi": bool(live.get("outpatientV2")),
                    "wards": bool(
                        live.get("outpatientV2")
                        and tx.get(DIRECTORY_KEY, {}).get("wardPilot")
                    ),
                    "capabilities": features.caps(live, now),
                    "config": identity.config(tx),
                    "today": str(now.date()),
                    "canSetup": manager,
                    "canRegister": intake,
                    "canImport": importer,
                    "jobs": [
                        dict(batch=k, **v)
                        for k, v in jobs.items()
                        if v["by"] == actor["id"]
                    ],
                }
            if action == "fields":
                return identity.config(tx)
            allowed = (
                manager
                if action == "configure"
                else importer
                if action in IMPORTS
                else intake
            )
            check(allowed, "This operation requires an authorised role.", 403)
            key = "registration-event-" + cmd.request_id.hex
            if action not in READS:
                signature = digest(actor["id"] + cmd.model_dump_json())
                previous = tx.get(key)
                if previous:
                    check(previous["signature"] == signature, "Request ID was reused.")
                    return previous["result"]
            if action in ("create", "stage", "commit"):
                check(
                    not live.get("pausedCare"),
                    "Registration paused. Contact your administrator.",
                )
                check_intake(live, now.date())
                features.check_intake(live, now)
            patient = ""
            if action == "configure":
                result = {
                    "revision": identity.update_config(tx, d, now, actor)["revision"]
                }
            elif action in IMPORTS:
                result = migration.staged(tx, d, actor, now, action)
            elif action == "lookup":
                result = {"people": identity.lookup(tx, d)}
            elif action == "profile":
                result = identity.chart(tx, d.get("patient"))
                patient = result["id"]
            elif action == "create":
                result = identity.create(tx, d, actor, now)
            elif action == "outages":
                result = {"rows": list(tx.get(recovery.OPEN, {}).values())}
            elif action == "record":
                patient = identity.person(tx, d.get("patient"))["id"]
                result = recovery.save(tx, d, actor, now, patient)
            elif action == "review-slip":
                result = recovery.review(tx, d, actor, now)
            else:
                result = identity.change(tx, d, action, actor, now)
            if action not in READS:
                tx.put(key, {"signature": signature, "result": result})
            audit(
                tx,
                actor,
                "registration-" + action,
                result.get("patient", patient),
                now,
                result.get("batch", ""),
            )
            tx.flush(put)
            return result

        return store().run(run)

    return router
