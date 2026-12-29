"""Local-only service boundary for Phases 6 and 7. No live inpatient operations."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.demo_outpatient import CODE
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import clinic
from backend.wards import admissions as ad
from backend.wards import care, views
from backend.wards import directory as dr
from backend.wards import medicines as rx


def mount(router, run, mutation, store, demo):
    def local_only():
        db = store()
        check(
            demo()
            and clinic.get() == CODE
            and isinstance(getattr(db, "root", db), LocalStore),
            "Ward simulation unavailable.",
            404,
        )

    def gate(tx, plan):
        book = tx.get(dr.KEY)
        check(
            plan.get("wardPilot")
            and book
            and plan["items"].get(book["facility"], {}).get("active"),
            "Ward setup unavailable.",
            403,
        )
        return book

    @router.post("/wards/read")
    def read(request: Request, cmd: mutation):
        local_only()

        def invoke(tx, actor, plan, now):
            book = gate(tx, plan)
            if cmd.action in ("pharmacy", "stock-history"):
                result = care.pharmacy(tx, actor, book, cmd.action, cmd.data)
                audit(tx, actor, cmd.action, "", now, book["facility"])
                return result
            result = views.query(tx, book, actor, cmd.action, cmd.data, now)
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
        local_only()

        def check_access(tx, actor, plan, now):
            book = gate(tx, plan)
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
