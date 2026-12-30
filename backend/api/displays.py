"""Device pairing is tenant scoped. Only the issuing browser can consume approval."""

import secrets
from uuid import uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.auth.guard import Throttle
from backend.auth.permissions import require_access
from backend.auth.portal import portal_actor
from backend.auth.staff import authenticate, digest
from backend.clinical.records import Batch
from backend.facilities.directory import DIRECTORY_KEY
from backend.facilities.models import Key
from backend.features import policy as features
from backend.infrastructure.tenants import clinic, cookie_name
from backend.scheduling.queue import check
from backend.scheduling.visibility import (
    Alias,
    BoardView,
    activate,
    personal,
    public_board,
)

HUB = "display-devices-v1"
PAIR_TTL = 300
DEVICE_TTL = 30 * 86400


class Switch(BaseModel):
    revision: int
    enabled: bool
    economical: bool | None = None


class Pairing(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(pattern=r"^[0-9]{8}$")
    name: str = Field(min_length=1, max_length=48)
    facility: Key
    rooms: dict[Key, Alias] = Field(min_length=1, max_length=4)
    preview: bool = True
    revision: int


def path(suffix):
    return ("/c/" + clinic.get() if clinic.get() else "") + "/api/v2/" + suffix


def audit(tx, actor, now, action, target):
    tx.put(
        "display-audit-" + uuid4().hex,
        {
            "actor": actor["id"],
            "at": now.isoformat(),
            "action": action,
            "target": target,
        },
    )


def registry(tx, stamp):
    hub = tx.get(HUB, {"pending": {}, "devices": {}, "failures": []})
    for group in ("pending", "devices"):
        hub[group] = {
            key: value for key, value in hub[group].items() if value["until"] > stamp
        }
    hub["failures"] = [t for t in hub["failures"] if t > stamp - 300]
    return hub


def public_device(row):
    return {
        key: row[key] for key in ("id", "name", "facility", "rooms", "preview", "until")
    }


def displays(store, staff_cookie, portal_cookie, cloud, clock):
    router = APIRouter(prefix="/api/v2")
    starts = Throttle(12, 60)
    claims = Throttle(100, 60)

    def run(fn):
        def commit(get, put):
            tx = Batch(get)
            now = clock()
            result = fn(tx, now, int(now.timestamp()))
            tx.flush(put)
            return result

        return store().run(commit)

    def manager(tx, request, site=None):
        actor = authenticate(
            tx.get, request.cookies.get(cookie_name(staff_cookie), ""), directory=True
        )
        require_access(actor, "directory.manage", site)
        return actor

    @router.get("/me/queue")
    def queue(request: Request):
        def read(tx, now, stamp):
            actor = portal_actor(
                tx, request.cookies.get(cookie_name(portal_cookie), ""), now
            )
            return personal(tx, actor, now)

        return run(read)

    @router.post("/display-settings")
    def configure(request: Request, data: Switch):
        def update(tx, now, stamp):
            actor = manager(tx, request)
            plan = tx.get(DIRECTORY_KEY, {})
            check(
                plan.get("outpatientV2")
                and not plan.get("paused")
                and plan["revision"] == data.revision,
                "Refresh team settings.",
            )
            if data.enabled:
                features.ensure(tx.get("live", {}), "queue.display", now)
            if data.enabled and not plan.get("queueIndexed"):
                activate(tx, plan)
            if not data.enabled:
                tx.put(HUB, {"pending": {}, "devices": {}, "failures": []})
            if data.economical is not None:
                plan["economicalQueue"] = data.economical
            plan.update(queueVisibility=data.enabled, revision=plan["revision"] + 1)
            tx.put(DIRECTORY_KEY, plan)
            audit(
                tx,
                actor,
                now,
                "queue-visibility",
                f"{data.enabled}/economical={plan.get('economicalQueue', False)}",
            )
            return {"revision": plan["revision"]}

        return run(update)

    @router.post("/display/challenge")
    def challenge(response: Response):
        check(starts.permit(), "Too many pairing requests. Wait a minute.", 429)
        secret = secrets.token_urlsafe(32)
        code = f"{secrets.randbelow(100000000):08}"

        def issue(tx, now, stamp):
            features.ensure(tx.get("live", {}), "queue.display", now)
            plan = tx.get(DIRECTORY_KEY, {})
            check(
                plan.get("outpatientV2") and plan.get("queueVisibility"),
                "Ask an administrator to enable queue status first.",
                403,
            )
            hub = registry(tx, stamp)
            pending = hub["pending"]
            check(
                len(pending) < 24
                and all(x["code"] != digest(code) for x in pending.values()),
                "Please retry later.",
                429,
            )
            pending[digest(secret)] = {"code": digest(code), "until": stamp + PAIR_TTL}
            tx.put(HUB, hub)
            return {"code": code, "seconds": PAIR_TTL}

        result = run(issue)
        response.set_cookie(
            cookie_name("tv_challenge"),
            secret,
            max_age=PAIR_TTL,
            secure=cloud,
            httponly=True,
            samesite="strict",
            path=path("display-claims"),
        )
        return result

    @router.post("/display-pairings")
    def approve(request: Request, data: Pairing):
        def pair(tx, now, stamp):
            actor = manager(tx, request, data.facility)
            features.ensure(tx.get("live", {}), "queue.display", now, data.facility)
            plan = tx.get(DIRECTORY_KEY, {})
            check(
                plan.get("queueVisibility")
                and not plan.get("paused")
                and plan["revision"] == data.revision,
                "Refresh the selected facility.",
            )
            rows = plan["items"]
            check(
                len(set(data.rooms.values())) == len(data.rooms),
                "Use a different room alias for each queue.",
                422,
            )
            for uid in data.rooms:
                row = rows.get(uid, {})
                check(
                    row.get("kind") == "assignment"
                    and row["active"]
                    and row["facility"] == data.facility
                    and rows[data.facility]["active"],
                    "Choose active queues at this facility.",
                    403,
                )
            hub = registry(tx, stamp)
            check(
                len(hub["failures"]) < 8, "Too many attempts. Wait five minutes.", 429
            )
            pending = next(
                (
                    x
                    for x in hub["pending"].values()
                    if x["code"] == digest(data.code) and "device" not in x
                ),
                None,
            )
            if not pending:
                hub["failures"].append(stamp)
                tx.put(HUB, hub)
                return None
            check(
                len(hub["devices"])
                + sum("device" in x for x in hub["pending"].values())
                < 12,
                "Revoke an unused screen first.",
            )
            device = {
                "id": uuid4().hex,
                "name": data.name,
                "rooms": data.rooms,
                "facility": data.facility,
                "preview": data.preview,
                "until": stamp + DEVICE_TTL,
            }
            pending["device"] = device
            tx.put(HUB, hub)
            audit(tx, actor, now, "approve", device["id"])
            return public_device(device)

        result = run(pair)
        check(result, "Code expired, already used or incorrect.", 409)
        return result

    @router.post("/display-claims")
    def exchange(request: Request, response: Response):
        challenge = request.cookies.get(cookie_name("tv_challenge"))
        check(challenge and len(challenge) == 43, "Pairing expired.", 401)
        check(claims.permit(), "Retry shortly.", 429)
        credential = secrets.token_urlsafe(32)

        def consume(tx, now, stamp):
            hub = registry(tx, stamp)
            key = digest(challenge)
            row = hub["pending"].get(key)
            check(row, "Pairing expired.", 401)
            if "device" not in row:
                return False
            features.ensure(
                tx.get("live", {}), "queue.display", now, row["device"]["facility"]
            )
            hub["access"] = features.display_policy(tx.get("live", {}))
            hub["devices"][digest(credential)] = row["device"]
            del hub["pending"][key]
            tx.put(HUB, hub)
            return True

        paired = run(consume)
        if paired:
            response.delete_cookie(
                cookie_name("tv_challenge"),
                path=path("display-claims"),
                secure=cloud,
                httponly=True,
                samesite="strict",
            )
            response.set_cookie(
                cookie_name("tv_screen"),
                credential,
                max_age=DEVICE_TTL,
                path=path("display"),
                secure=cloud,
                httponly=True,
                samesite="strict",
            )
        return {"paired": paired}

    @router.get("/display-devices")
    def list_devices(request: Request, facility: Key):
        def read(tx, now, stamp):
            manager(tx, request, facility)
            hub = registry(tx, stamp)
            rows = list(hub["devices"].values())
            rows.extend(x["device"] for x in hub["pending"].values() if "device" in x)
            return {
                "devices": [
                    public_device(row) for row in rows if row["facility"] == facility
                ]
            }

        return run(read)

    @router.post("/display-devices/{uid}/revoke")
    def revoke(request: Request, uid: Key):
        def drop(tx, now, stamp):
            actor = authenticate(
                tx.get,
                request.cookies.get(cookie_name(staff_cookie), ""),
                directory=True,
            )
            hub = registry(tx, stamp)
            for group in ("devices", "pending"):
                for key, item in hub[group].items():
                    device = item.get("device", item)
                    if device.get("id") == uid:
                        require_access(actor, "directory.manage", device["facility"])
                        del hub[group][key]
                        tx.put(HUB, hub)
                        audit(tx, actor, now, "revoke", uid)
                        return {"revoked": True}
            check(False, "Screen already removed.", 404)

        return run(drop)

    @router.get("/display/board", response_model=BoardView)
    def board(request: Request):
        secret = request.cookies.get(cookie_name("tv_screen"))
        check(secret and len(secret) == 43, "Pairing required.", 401)

        def read(tx, now, stamp):
            hub = tx.get(HUB, {})
            device = hub.get("devices", {}).get(digest(secret))
            check(device and device["until"] > stamp, "Pairing required.", 401)
            features.ensure(
                hub["access"] if "access" in hub else tx.get("live", {}),
                "queue.display",
                now,
                device["facility"],
            )
            return public_board(tx, device, now)

        return run(read)

    return router
