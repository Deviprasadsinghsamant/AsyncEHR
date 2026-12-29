"""Patient-specific active ticket lookup and neutral public queue projections."""

from datetime import datetime, timedelta
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from backend.facilities.directory import DIRECTORY_KEY
from backend.scheduling.queue import check
from backend.scheduling.roster import roster

Token = Annotated[str, StringConstraints(pattern=r"^[A-Z]{1,3}[0-9]{2,8}$")]
Alias = Annotated[str, StringConstraints(pattern=r"^(?:[A-Z]|[A-Z]?[0-9]{1,3})$")]


class RoomView(BaseModel):
    room: Alias
    revision: int
    current: Token | None
    waiting: list[Token] = Field(max_length=120)
    announcement: int


class BoardView(BaseModel):
    asOf: datetime
    expiresAt: datetime
    validUntil: datetime
    rooms: list[RoomView] = Field(max_length=4)
    preview: bool


def index_ticket(tx, item):
    key = "queue-member-" + item["patient"]
    refs = tx.get(key, {})
    if item["status"] in ("Left", "Completed"):
        refs.pop(item["id"], None)
    else:
        refs[item["id"]] = item["assignment"]
    tx.put(key, refs)


def activate(tx, plan):
    # One-time backfill for clinics with tickets predating the active index.
    keys = ["lane-" + uid for uid in plan["prefixes"] if plan["items"][uid]["active"]]
    check(
        len(keys) <= 100,
        "Review the directory before enabling the pilot on more than 100 duties.",
    )
    tx.prefetch(keys)
    tickets = [t for key in keys for t in tx.get(key, {}).get("active", [])]
    check(len(tickets) <= 300, "Enable queue status after the current rush.")
    tx.prefetch(list({"queue-member-" + t["patient"] for t in tickets}))
    for ticket in tickets:
        index_ticket(tx, ticket)
    plan["queueIndexed"] = True


def rank(projection, token):
    waiting = projection["waiting"]
    return waiting.index(token) + 1 if token in waiting else None


def personal(tx, actor, instant):
    check(actor.get("scope") == "Patient", "Patient access required.", 403)
    plan = tx.get(DIRECTORY_KEY, {})
    enabled = bool(
        plan.get("outpatientV2")
        and plan.get("queueVisibility")
        and not plan.get("pausedCare")
    )
    results = []
    if enabled:
        refs = tx.get("queue-member-" + actor["patient"], {})
        tx.prefetch(["lane-" + uid for uid in set(refs.values())])
        for tid, uid in refs.items():
            head = tx.get("lane-" + uid, {})
            match = next(
                (
                    t
                    for t in head.get("active", [])
                    if t["id"] == tid and t["patient"] == actor["patient"]
                ),
                None,
            )
            if not match:
                continue
            projection = head["projection"]
            position = (
                rank(projection, match["token"])
                if match["status"] == "Waiting"
                else None
            )
            results.append(
                {
                    "token": match["token"],
                    "room": match["roomName"],
                    "facility": match["facilityName"],
                    "status": match["status"],
                    "current": projection["serving"],
                    "position": position,
                    "ahead": position - 1 if position else None,
                    "revision": projection["revision"],
                }
            )
    return {
        "enabled": enabled,
        "asOf": instant.isoformat(),
        "tickets": results,
        "manual": bool(plan.get("economicalQueue")),
    }


def public_board(tx, device, now):
    plan = tx.get(DIRECTORY_KEY, {})
    check(
        plan.get("outpatientV2") and plan.get("queueVisibility"),
        "Pairing required.",
        401,
    )
    expiry = datetime.fromtimestamp(device["until"], now.tzinfo)
    cutoff = min(expiry, now + timedelta(seconds=60))
    active = {}
    # Empty screens can sleep until the next shift or a short configuration check.
    wake = min(expiry, now + timedelta(minutes=5))
    if not plan.get("pausedCare"):
        duties = roster(tx, now.date(), {"role": "Reception"})
        for uid, alias in device["rooms"].items():
            lane = duties.get(uid)
            if (
                not lane
                or lane["facility"] != device["facility"]
                or lane["state"] != "Active"
            ):
                continue
            if now.strftime("%H:%M") < lane["opens"]:
                hour, minute = map(int, lane["opens"].split(":"))
                wake = min(
                    wake, now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                )
            if lane["opens"] <= now.strftime("%H:%M") < lane["closes"]:
                hour, minute = map(int, lane["closes"].split(":"))
                cutoff = min(
                    cutoff,
                    now.replace(hour=hour, minute=minute, second=0, microsecond=0),
                )
                active[uid] = alias
    tx.prefetch(["lane-" + uid for uid in active])
    rooms = []
    for uid, alias in active.items():
        projection = tx.get("lane-" + uid, {}).get("projection", {})
        rooms.append(
            RoomView(
                room=alias,
                revision=projection.get("revision", 0),
                current=projection.get("serving"),
                waiting=projection.get("waiting", [])[
                    : 5 if device["preview"] else 120
                ],
                announcement=projection.get("announcement", 0),
            )
        )
    return BoardView(
        asOf=now,
        expiresAt=expiry,
        validUntil=cutoff if rooms else wake,
        rooms=sorted(rooms, key=lambda r: r.room),
        preview=device["preview"],
    )
