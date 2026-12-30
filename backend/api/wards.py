"""Ward and pharmacy routes use a single validated facility and explicit coverage."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.wards import admissions as ad
from backend.wards import care, rollout, views
from backend.wards import directory as dr
from backend.wards import medicines as rx


def mount(router, run, mutation, store, demo):
    def gate(tx, plan, actor, now):
        book = tx.get(dr.KEY)
        check(
            plan.get("wardPilot")
            and book
            and plan["items"].get(book["facility"], {}).get("active")
            and (
                demo()
                or (
                    book["facility"] == plan["primary"]
                    and book.get("release", {}).get("evidence")
                )
            ),
            "Ward setup unavailable.",
            403,
        )
        if not demo():
            if actor["role"] in ("Pharmacist", "Reception"):
                settings = book["release"]
                ad.allowed(
                    settings["grants"].get(actor["id"]) == actor["role"]
                    and settings["through"].get(actor["id"], "") >= str(now.date())
                )
            if actor["role"] in ("Doctor", "Dentist") and not dr.manager(actor, book):
                ad.allowed(bool(actor.get("registration")))
        return book

    @router.post("/wards/read")
    def read(request: Request, cmd: mutation):
        rollout.boundary(store, demo())

        def invoke(tx, actor, plan, now):
            book = gate(tx, plan, actor, now)
            if cmd.action in ("pharmacy", "stock-history"):
                result = care.pharmacy(tx, actor, book, cmd.action, cmd.data)
                audit(tx, actor, cmd.action, "", now, book["facility"])
                if cmd.action == "pharmacy":
                    result["simulation"] = demo()
                    from backend.features import policy as features

                    result["capabilities"] = features.caps(
                        tx.get("live", {}), now, book["facility"]
                    )
                return result
            result = views.query(tx, book, actor, cmd.action, cmd.data, now)
            if cmd.action == "home":
                result["simulation"] = demo()
            if cmd.action != "home":
                pid = result.get("patient", {}).get("id", "")
                audit(
                    tx,
                    actor,
                    "ward-" + cmd.action,
                    pid,
                    now,
                    cmd.data.get("id")
                    if cmd.action in ("detail", "events")
                    else cmd.data["ward"],
                )
            return result

        return run(request, invoke)

    @router.post("/wards")
    def command(request: Request, cmd: mutation):
        rollout.boundary(store, demo())

        def check_access(tx, actor, plan, now):
            book = gate(tx, plan, actor, now)
            from backend.features.guards import admission

            admission(tx, cmd.action, book["facility"], now)
            if (
                not demo()
                and actor["role"] in ("Doctor", "Dentist")
                and cmd.action not in ad.SETUP
            ):
                ad.allowed(bool(actor.get("registration")))
            if cmd.action in rx.STOCK + rx.PHARMACY:
                ad.allowed(actor["role"] == "Pharmacist")
            elif cmd.action in ad.SETUP:
                ad.allowed(dr.manager(actor, book))
            else:
                ad.allowed(dr.access(tx, book, actor, ref(cmd.data.get("ward")), now))
            return book

        def invoke(tx, actor, plan, now):
            book = check_access(tx, actor, plan, now)
            if cmd.action in rx.STOCK:
                result = rx.stock(tx, actor, cmd.action, cmd.data, now)
            else:
                handler = care.command if cmd.action in care.ACTIONS else ad.command
                result = handler(tx, book, actor, cmd.action, cmd.data, now)
            target = result.get("id", book["facility"])
            pid = tx.get("admission-" + target)["patient"] if "stay" in result else ""
            audit(tx, actor, "ward-" + cmd.action, pid, now, target)
            return result

        return run(request, invoke, cmd, recheck=check_access)

    return gate
