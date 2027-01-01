from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.admin.subscription import notice, policy
from backend.admin.support import manages
from backend.auth import jobs
from backend.auth.permissions import workspace
from backend.auth.staff import authenticate, digest
from backend.clinical.records import Batch, check, fields
from backend.clinical.service import audit
from backend.facilities.directory import DIRECTORY_KEY
from backend.features import policy as features
from backend.infrastructure.tenants import cookie_name
from backend.notifications.reminders import notify
from backend.scheduling import calendar, encounters, lanes
from backend.scheduling.queue import (
    Command,
    day_key,
    empty_day,
    empty_live,
    execute,
    today,
)
from backend.scheduling.roster import roster


class Note(BaseModel):
    revision: int
    request_id: UUID
    data: dict[str, str] = Field(max_length=5)


def authorize(tx, request, cookie, treating=False):
    """Who is at the desk. A manager works it like reception. Notes need the doctor."""
    actor = authenticate(
        tx.get, request.cookies.get(cookie_name(cookie), ""), directory=True
    )
    live = tx.get("live", empty_live())
    # In a one-chair clinic the dentist already runs the desk, and a doctor first
    # has to finish setting up.
    if not treating and (
        live.get("outpatientV2")
        or actor["role"] != "Dentist"
        and actor["role"] != "Doctor"
        and tx.get(DIRECTORY_KEY)
    ):
        actor = jobs.front(actor, str(today().date()))
    if workspace(actor["role"]):
        raise HTTPException(
            403,
            "Open your assigned workspace.",
            headers={"X-Workspace": workspace(actor["role"])},
        )
    if actor["role"] == "Facility admin" or (
        actor["role"] == "Doctor" and not live.get("outpatientV2")
    ):
        raise HTTPException(
            403, "Open team settings.", headers={"X-Workspace": "directory"}
        )
    return actor, live


def schedule(store, staff_cookie, demo, clock):
    router = APIRouter()

    @router.get("/api/board")
    @router.get("/api/v2/desk/lanes")
    def board(
        request: Request, day: date | None = None, version: int = -1, lane: str = ""
    ):
        now = clock()
        chosen = day or now.date()

        def read(get, put):
            tx = Batch(get)
            staff, live = authorize(tx, request, staff_cookie)
            if live.get("outpatientV2"):
                return lanes.board(tx, staff, live, chosen, now, lane, demo())
            if live["version"] == version:
                return {
                    "unchanged": True,
                    "today": str(now.date()),
                    "now": now.isoformat(),
                }
            data = get(day_key(chosen)) or empty_day()
            data.pop("pilotTeam", None)
            subscription = policy(live, now.date())
            return dict(
                data,
                capabilities=features.caps(live, now),
                active=live["active"] if chosen == now.date() else [],
                version=live["version"],
                staff=staff,
                day=str(chosen),
                today=str(now.date()),
                now=now.isoformat(),
                clinic=subscription["name"],
                plan=subscription["state"],
                planNotice=notice(live, now.date()) if manages(staff) else None,
                reminders=live.get("reminders", [])
                if staff["role"] == "Dentist"
                else [],
                demo=demo(),
            )

        return store().run(read)

    @router.get("/api/v2/duties")
    def duties(request: Request, day: date, times: bool = False):
        def read(get, put):
            tx = Batch(get)
            actor, live = authorize(tx, request, staff_cookie)
            if not live.get("outpatientV2"):
                return {"multi": False}
            items = roster(tx, day, actor)
            if times:
                calendar.next_times(
                    tx.get(day_key(day), empty_day()), items, day, clock()
                )
            return dict(
                multi=True,
                lanes=[r for r in items.values() if r["state"] == "Active"],
                directoryRevision=tx.get(DIRECTORY_KEY)["revision"],
            )

        return store().run(read)

    @router.get("/api/v2/duties/{uid}/revision")
    def revision(request: Request, uid: str):
        def read(get, put):
            tx = Batch(get)
            actor, _ = authorize(tx, request, staff_cookie)
            check(uid in roster(tx, clock().date(), actor), "Unknown duty.", 403)
            return {"version": tx.get("lane-" + uid, empty_live())["version"]}

        return store().run(read)

    @router.get("/api/v2/encounters/{uid}")
    @router.post("/api/v2/encounters/{uid}")
    def encounter(request: Request, uid: str, note: Note | None = None):
        def run(get, put):
            tx = Batch(get)
            actor, live = authorize(tx, request, staff_cookie, treating=True)
            now = clock()
            row = encounters.owned(tx, actor, uid, now)
            if request.method == "GET":
                from backend.clinical import dictation, forms
                from backend.clinical.records import record_key
                from backend.clinical.service import patient_view

                kind = row.get("form", {}).get("kind")
                chart = None
                if (
                    kind in ("general", "generic") and actor["role"] == "Doctor"
                ) or row["dental"]:
                    forms.privileged(tx, row, actor, now)
                    p = tx.get(record_key(row["patient"]))
                    chart = patient_view(tx, p, actor)
                    forms.attach(tx, row, chart, actor, now)
                    chart["capabilities"] = features.caps(live, now, row["facility"])
                    if not chart["capabilities"]["opd.referrals"]:
                        chart["targets"] = []
                audit(tx, actor, "encounter-open", row["patient"], now, uid)
                tx.flush(put)
                return dict(
                    id=uid,
                    chart=chart,
                    staff=actor,
                    day=row["day"],
                    status=row["status"],
                    revision=row["revision"],
                    draft=row["draft"],
                    updated=row["updated"],
                    token=row["token"],
                    name=row["name"],
                    serviceName=row["serviceName"],
                    roomName=row["roomName"],
                    today=str(now.date()),
                    demo=demo(),
                    voice=features.enabled(live, "ai.dictation", now, row["facility"])
                    and dictation.enabled()
                    and (row.get("form") or {}).get("voice", False),
                    layout=live.get("consultationLayout", "steps"),
                )
            check(
                not row["dental"] and not row.get("signed"), "Visit unavailable.", 403
            )
            check(
                not row.get("draft", {}) or not row["draft"].get("id"),
                "Use the current editor for this draft.",
            )
            if request.method == "POST":
                check(
                    not live.get("pausedCare") and note, "Cannot update this encounter."
                )
                key = "note-event-" + note.request_id.hex
                sig = digest(uid + note.model_dump_json())
                previous = tx.get(key)
                if previous:
                    check(previous["signature"] == sig, "Request ID in use.")
                    return previous["response"]
                check(
                    row["revision"] == note.revision,
                    "Note changed on another screen. Reopen the visit.",
                )
                draft = fields(
                    note.data, "complaint history exam assessment plan", 3000, True
                )
                row.update(
                    draft=draft if any(draft.values()) else None,
                    revision=row["revision"] + 1,
                    updated=now.isoformat(),
                )
                encounters.store_note(tx, row)
            result = {
                k: row[k]
                for k in (
                    "id",
                    "day",
                    "name",
                    "token",
                    "serviceName",
                    "roomName",
                    "status",
                    "revision",
                    "draft",
                    "updated",
                )
            }
            if request.method == "POST":
                tx.put(
                    key,
                    dict(
                        signature=sig,
                        response={
                            "revision": row["revision"],
                            "updated": row["updated"],
                        },
                    ),
                )
            audit(
                tx,
                actor,
                "note-save" if request.method == "POST" else "note-open",
                row["patient"],
                now,
                uid,
            )
            tx.flush(put)
            return result

        return store().run(run)

    @router.post("/api/command")
    @router.post("/api/v2/desk/command")
    def command(request: Request, data: Command):
        def commit(get, put):
            tx = Batch(get)
            actor, live = authorize(tx, request, staff_cookie)
            now = clock()
            multi = live.get("outpatientV2")
            if data.action in ("walkin", "book"):
                features.check_intake(live, now)
            receipt = (
                lanes.execute(tx, data, actor, now, live)
                if multi
                else execute(tx.get, tx.put, data, actor, now)
            )
            if "outage" in data.registration and tx.modified:
                from backend.registration import recovery

                slip = data.registration["outage"]
                check(
                    data.action == "walkin" and isinstance(slip, dict),
                    "Invalid downtime slip.",
                    422,
                )
                recovery.save(
                    tx, slip, actor, now, receipt["patient"], receipt["record"]
                )
            if (
                not multi
                and tx.modified
                and (
                    data.action == "escalate"
                    or (data.urgent and data.action in ("walkin", "arrive"))
                )
            ):
                notify(tx, "doctor", "incoming", now)
            if tx.modified and data.action in ("cancel", "move"):
                day = data.target if data.action == "move" and data.target else data.day
                appt = next(
                    a
                    for a in tx.get(day_key(day))["appointments"]
                    if a["id"] == data.id
                )
                if multi and appt.get("providerId"):
                    notify(tx, "staff-" + appt["providerId"], "incoming", now)
                if appt.get("patient"):
                    notify(tx, appt["patient"], "update", now)
            tx.flush(put)
            return receipt

        return store().run(commit)

    return router
