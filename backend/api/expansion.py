"""Partner services require independent release records and active role grants."""

from fastapi import Request

from backend.clinical.records import check
from backend.clinical.service import audit
from backend.expansion import service
from backend.operations.common import sites
from backend.wards import rollout


def mount(router, run, mutation, store, demo):
    rollout.mount(router, run, mutation, store, demo)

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
        if not demo():
            service.require(plan["primary"] == config["site"])
            registered = {
                person["id"]
                for person in tx.get("org-staff", {}).values()
                if person["enabled"]
                and person.get("registration")
                and rollout.current_clinician(plan, person["id"], now.date())
            }
            # Filter a projection only. Never persist a transient loss of coverage.
            config = dict(
                config,
                modules={
                    k: dict(
                        s,
                        grants={
                            mid: role
                            for mid, role in s["grants"].items()
                            if s.get("evidence")
                            and (
                                role not in (service.D, service.M) or mid in registered
                            )
                            and s.get("through", {}).get(mid, "") >= str(now.date())
                        },
                    )
                    for k, s in config["modules"].items()
                },
            )
            if user["role"] in (service.D, service.M) and (
                not user.get("registration")
                or not rollout.current_clinician(plan, user["id"], now.date())
            ):
                for settings in config["modules"].values():
                    settings["grants"].pop(user["id"], None)
            user["_packs"] = (
                config["modules"]["specialty"]
                .get("specialties", {})
                .get(user["id"], [])
            )
        return config

    @router.post("/hospital/read")
    def read(request: Request, cmd: mutation):
        rollout.boundary(store, demo())

        def invoke(tx, user, plan, now):
            config = gate(tx, plan, user, now)
            result = service.read(tx, config, user, cmd.action, cmd.data, now)
            if cmd.action == "list":
                from backend.features import policy as features

                result["entitled"] = features.enabled(
                    tx.get("live", {}),
                    "hospital." + cmd.data["module"],
                    now,
                    config["site"],
                )
                if not result["entitled"]:
                    result["canCreate"] = False
            if cmd.action == "home":
                result["simulation"] = demo()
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
        rollout.boundary(store, demo())

        def recheck(tx, user, plan, now):
            config = gate(tx, plan, user, now)
            m = service.permit(config, user, cmd.action, cmd.data)
            from backend.features.guards import hospital

            hospital(tx, m, cmd.action, config["site"], now)
            if not demo():
                service.require(config["modules"][m].get("evidence"))
                if cmd.action == "configure":
                    return tx.get(service.KEY)
            return config

        def invoke(tx, user, plan, now):
            config = recheck(tx, user, plan, now)
            result = service.command(tx, config, user, cmd.action, cmd.data, now)
            pid = tx.get("hospital-" + result["id"], {}).get("patient", "")
            audit(tx, user, "hospital-" + cmd.action, pid, now, result["id"])
            return result

        return run(request, invoke, cmd, recheck=recheck)

    return gate
