"""Test and scan booking routes. Reception, operators and doctors share one screen."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.operations import bookings


def mount(router, run, mutation):
    @router.post("/bookings/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            result = bookings.read(tx, actor, plan, now, cmd.action, cmd.data)
            if cmd.action not in ("home", "setup"):
                # Only this view opens one order, and it has already checked the id.
                key = cmd.data["id"] if cmd.action == "offer" else ""
                pid = tx.get("order-" + key)["patient"] if key else ""
                audit(tx, actor, "bookings-" + cmd.action, pid, now, key)
            return result

        return run(request, invoke)

    @router.post("/bookings")
    def change(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            site = ref(cmd.data.get("facility"))
            if cmd.action in bookings.ROOMS:
                bookings.enter(tx, actor, plan, now, site)
                check(not plan.get("paused"), "Settings are paused.")
                result = bookings.manage(tx, site, actor, now, cmd.action, cmd.data)
                pid = ""
            else:
                check(
                    bookings.enter(tx, actor, plan, now, site),
                    "Test booking access required.",
                    403,
                )
                result = bookings.change(tx, site, actor, now, cmd.action, cmd.data)
                pid = result.pop("patient")
            audit(tx, actor, "booking-" + cmd.action, pid, now, result["id"])
            return result

        def recheck(tx, actor, plan, now):
            bookings.enter(tx, actor, plan, now, ref(cmd.data.get("facility")))

        return run(request, invoke, cmd, recheck=recheck)
