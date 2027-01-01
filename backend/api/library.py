"""The clinic's diagnosis list and order sets."""

from fastapi import Request

from backend.clinical import library
from backend.clinical.service import audit


def mount(router, run, mutation):
    @router.post("/library/read")
    def lists(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            if cmd.action == "home":
                return library.home(tx, actor, plan, now)
            if cmd.action == "counts":
                return library.counts(tx, actor, plan, now, cmd.data)
            return library.read(tx, actor)

        return run(request, invoke)

    @router.post("/library")
    def change(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            result = library.change(tx, actor, now, cmd.action, cmd.data)
            audit(tx, actor, "library-" + cmd.action, "", now, result.get("id", ""))
            return result

        def recheck(tx, actor, plan, now):
            library.enter(actor)

        return run(request, invoke, cmd, recheck=recheck)
