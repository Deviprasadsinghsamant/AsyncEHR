"""Same-session hospital rehearsal API. No public or cloud transport."""

from fastapi import Request

from backend.clinical.records import check
from backend.clinical.service import audit
from backend.demo_outpatient import CODE
from backend.expansion import service
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import clinic
from backend.operations.common import sites


def mount(router, run, mutation, store, demo):
    def local():
        db = store()
        check(
            demo()
            and clinic.get() == CODE
            and isinstance(getattr(db, "root", db), LocalStore),
            "Hospital simulation unavailable.",
            404,
        )

    def gate(tx, plan, user, now):
        config = tx.get(service.KEY)
        check(
            config
            and plan.get("wardPilot")
            and plan["items"].get(config["site"], {}).get("active"),
            "Facility unavailable.",
            403,
        )
        if user["role"] in (service.F, service.B, service.V):
            service.require(config["site"] in sites(tx, user, plan, now))
        return config

    @router.post("/hospital/read")
    def read(request: Request, cmd: mutation):
        local()

        def invoke(tx, user, plan, now):
            config = gate(tx, plan, user, now)
            result = service.read(tx, config, user, cmd.action, cmd.data, now)
            if cmd.action != "home":
                audit(
                    tx,
                    user,
                    "hospital-" + cmd.action,
                    result.get("item", {}).get("patient", ""),
                    now,
                    cmd.data.get("id", cmd.data["module"]),
                )
            return result

        return run(request, invoke)

    @router.post("/hospital")
    def write(request: Request, cmd: mutation):
        local()

        def recheck(tx, user, plan, now):
            config = gate(tx, plan, user, now)
            service.permit(config, user, cmd.action, cmd.data)
            return config

        def invoke(tx, user, plan, now):
            config = recheck(tx, user, plan, now)
            result = service.command(tx, config, user, cmd.action, cmd.data, now)
            pid = tx.get("hospital-" + result["id"], {}).get("patient", "")
            audit(tx, user, "hospital-" + cmd.action, pid, now, result["id"])
            return result

        return run(request, invoke, cmd, recheck=recheck)
