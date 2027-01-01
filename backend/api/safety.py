"""Police cases, incidents and patient feedback."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.safety import implants, register

KINDS = tuple(register.PREFIX)


def mount(router, run, mutation):
    @router.post("/safety/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            result = register.read(tx, actor, plan, now, cmd.action, cmd.data)
            if cmd.action != "home":
                # Only this view opens one entry, and it has already checked the id.
                key = cmd.data["id"] if cmd.action == "detail" else ""
                pid = tx.get("safety-" + key).get("patient", "") if key else ""
                audit(tx, actor, "safety-" + cmd.action, pid, now, key)
            return result

        return run(request, invoke)

    @router.post("/safety")
    def change(request: Request, cmd: mutation):
        def allowed(actor, plan):
            site = ref(cmd.data.get("facility"))
            if cmd.action == "report":
                check(cmd.data.get("kind") in KINDS, "Choose a list.", 422)
                register.enter(actor, plan, site, cmd.data["kind"], True)
            return site

        def invoke(tx, actor, plan, now):
            d = cmd.data
            site = allowed(actor, plan)
            if cmd.action == "report":
                c = register.report(tx, actor, site, now, d["kind"], d)
            else:
                c = register.change(tx, actor, plan, site, now, cmd.action, d)
            audit(tx, actor, "safety-" + cmd.action, c.get("patient", ""), now, c["id"])
            return dict(id=c["id"], number=c["number"], status=c["status"])

        def recheck(tx, actor, plan, now):
            allowed(actor, plan)

        return run(request, invoke, cmd, recheck=recheck)

    @router.post("/implants/read")
    def carried(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            site = ref(cmd.data.get("facility"))
            implants.enter(actor, plan, site)
            result = implants.read(tx, actor, site, cmd.action, cmd.data)
            pid = result.pop("patient", "")
            audit(tx, actor, "implant-" + cmd.action, pid, now, result.get("id", ""))
            return result

        return run(request, invoke)

    @router.post("/implants")
    def implant(request: Request, cmd: mutation):
        def allowed(actor, plan):
            site = ref(cmd.data.get("facility"))
            implants.enter(actor, plan, site, cmd.action == "add")
            return site

        def invoke(tx, actor, plan, now):
            site = allowed(actor, plan)
            if cmd.action == "add":
                c = implants.add(tx, actor, plan, site, now, cmd.data)
            else:
                c = implants.change(tx, actor, site, now, cmd.action, cmd.data)
            audit(tx, actor, "implant-" + cmd.action, c["patient"], now, c["id"])
            return dict(id=c["id"], number=c["number"], status=c["status"])

        def recheck(tx, actor, plan, now):
            allowed(actor, plan)

        return run(request, invoke, cmd, recheck=recheck)
