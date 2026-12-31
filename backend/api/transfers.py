"""Transfer register routes. The other clinic is reached only through an agreed link."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.transfers import cases, links

MANAGE = ("link-offer", "link-join", "link-end")


def mount(router, run, mutation):
    @router.post("/transfers/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            result = cases.read(tx, actor, plan, now, cmd.action, cmd.data)
            if cmd.action in ("detail", "letter", "prefill", "list", "history"):
                # Only these views open one case, and they have already checked the id.
                key = cmd.data["id"] if cmd.action in ("detail", "letter") else ""
                found = tx.get("transfer-" + key) if key else result
                pid = found.get("patient", "")
                audit(tx, actor, "transfers-" + cmd.action, pid, now, key)
            return result

        return run(request, invoke)

    @router.post("/transfers")
    def change(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            d = cmd.data
            site = ref(d.get("facility"))
            cases.enter(tx, actor, plan, now, site, cmd.action in MANAGE)
            pid = ""
            if cmd.action == "link-offer":
                result = links.offer(tx, site, actor, now)
            elif cmd.action == "link-join":
                result = links.join(tx, site, actor, now, d.get("code"))
            elif cmd.action == "link-end":
                result = links.end(tx, site, actor, now, d.get("code"))
            else:
                check(isinstance(cmd.action, str), "Unsupported action.", 422)
                if cmd.action == "log":
                    c = cases.log(tx, actor, site, now, d)
                elif cmd.action == "send":
                    c = cases.send(tx, actor, site, plan, now, d)
                else:
                    c = cases.change(tx, actor, site, plan, now, cmd.action, d)
                pid = c.get("patient", "")
                result = dict(
                    id=c["id"],
                    revision=c["revision"],
                    status=c["status"],
                    number=c["number"],
                )
            audit(tx, actor, "transfer-" + cmd.action, pid, now, result["id"])
            return result

        def recheck(tx, actor, plan, now):
            site = ref(cmd.data.get("facility"))
            cases.enter(tx, actor, plan, now, site, cmd.action in MANAGE)

        return run(request, invoke, cmd, recheck=recheck)
