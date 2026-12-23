from datetime import date

from fastapi import APIRouter, Request

from backend.admin.subscription import policy
from backend.auth.staff import authenticate
from backend.clinical.records import Batch
from backend.infrastructure.tenants import cookie_name
from backend.notifications.reminders import notify
from backend.scheduling.queue import (
    Command,
    day_key,
    empty_day,
    empty_live,
    execute,
)


def schedule(store, staff_cookie, demo, clock):
    router = APIRouter()

    @router.get("/api/board")
    def board(request: Request, day: date | None = None, version: int = -1):
        now = clock()
        chosen = day or now.date()

        def read(get, put):
            staff = authenticate(
                get, request.cookies.get(cookie_name(staff_cookie), "")
            )
            live = get("live") or empty_live()
            if live["version"] == version:
                return {
                    "unchanged": True,
                    "today": str(now.date()),
                    "now": now.isoformat(),
                }
            data = get(day_key(chosen)) or empty_day()
            subscription = policy(live, now.date())
            return dict(
                data,
                active=live["active"] if chosen == now.date() else [],
                version=live["version"],
                staff=staff,
                day=str(chosen),
                today=str(now.date()),
                now=now.isoformat(),
                clinic=subscription["name"],
                plan=subscription["state"],
                reminders=live.get("reminders", [])
                if staff["role"] == "Dentist"
                else [],
                demo=demo(),
            )

        return store().run(read)

    @router.post("/api/command")
    def command(request: Request, data: Command):
        def commit(get, put):
            actor = authenticate(
                get, request.cookies.get(cookie_name(staff_cookie), "")
            )
            tx = Batch(get)
            now = clock()
            receipt = execute(tx.get, tx.put, data, actor, now)
            if tx.modified and (
                data.action == "escalate"
                or (data.urgent and data.action in ("walkin", "arrive"))
            ):
                notify(tx, "doctor", "incoming", now)
            if tx.modified and data.action in ("cancel", "move"):
                day = data.target if data.action == "move" and data.target else data.day
                appt = next(
                    a
                    for a in tx.get(day_key(day))["appointments"]
                    if a["id"] == data.id
                )
                if appt.get("patient"):
                    notify(tx, appt["patient"], "update", now)
            tx.flush(put)
            return receipt

        return store().run(commit)

    return router
