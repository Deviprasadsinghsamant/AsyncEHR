"""Help requests between a clinic's team and the organisation. No chart data or alerts."""

import re
from uuid import UUID, uuid4

from backend.admin.subscription import notice
from backend.clinical.records import ref, require, string
from backend.infrastructure.tenants import DIRECTORY, default_id, key
from backend.scheduling.queue import check, empty_live

CATEGORIES = (
    "Something is not working",
    "Sign-in or access",
    "Plan or billing",
    "Training",
    "Privacy concern",
    "Idea",
    "Other",
)
DOCUMENT = "support-v1"
OPEN, CLOSED, MESSAGES = 10, 20, 12
TEXT = 600


def manages(actor):
    """The people who look after the clinic's setup and plan."""
    return actor["role"] == "Dentist" or actor.get("directoryScope") == "*"


def message(value):
    text = string(value, TEXT)
    # Support staff must never need a patient's identity.
    require(
        not re.search(r"\d(?:[\s-]?\d){9}", text),
        "Leave out phone numbers, ID numbers and patient details.",
    )
    return text


def identifier(value):
    try:
        return UUID(str(value)).hex
    except ValueError:
        require(False, "Invalid request identifier.")


def seen(state, uid):
    return any(
        m["id"] == uid
        for item in [*state["open"].values(), *state["closed"]]
        for m in item["messages"]
    )


def close(state, item, now, by):
    state["open"].pop(item["id"])
    item.update(closedAt=now.isoformat(), closedBy=by)
    state["closed"] = [item, *state["closed"]][:CLOSED]


def save(tx, code, state):
    waiting = [i for i in state["open"].values() if not i["messages"][-1]["support"]]
    tx.put(key(code, DOCUMENT), state)
    live = tx.get(key(code, "live"), empty_live())
    live["support"] = dict(
        waiting=len(waiting), urgent=any(i["urgent"] for i in waiting)
    )
    tx.put(key(code, "live"), live)


def load(tx, code):
    return tx.get(key(code, DOCUMENT), {"open": {}, "closed": []})


def desk(tx, actor, payload, now):
    """A clinic's own requests. Managers see all of them, others see their own."""
    state = load(tx, "")
    action = (payload or {}).get("action")
    if action:
        uid = identifier(payload.get("request_id"))
        if not seen(state, uid):
            change(state, actor, action, payload, uid, now)
            save(tx, "", state)

    def mine(items):
        return [i for i in items if manages(actor) or i["by"] == actor["id"]]

    return dict(
        open=mine(sorted(state["open"].values(), key=lambda i: i["at"], reverse=True)),
        closed=mine(state["closed"]),
        categories=CATEGORIES,
        limit=TEXT,
        plan=notice(tx.get("live", {}), now.date(), always=True)
        if manages(actor)
        else None,
    )


def change(state, actor, action, payload, uid, now):
    def line():
        return dict(
            id=uid,
            name=actor["name"],
            text=message(payload.get("text")),
            at=now.isoformat(),
            support=False,
        )

    if action == "ask":
        category = payload.get("category")
        require(category in CATEGORIES, "Choose what this is about.")
        require(type(payload.get("urgent", False)) is bool, "Check the urgent box.")
        check(
            len(state["open"]) < OPEN,
            "Close an answered request before sending another.",
        )
        state["open"][uid] = dict(
            id=uid,
            by=actor["id"],
            name=actor["name"],
            role=actor["role"],
            category=category,
            urgent=payload.get("urgent", False),
            at=now.isoformat(),
            messages=[line()],
        )
        return
    item = state["open"].get(ref(payload.get("id")))
    check(item, "This request is already closed.")
    check(manages(actor) or item["by"] == actor["id"], "Request unavailable.", 404)
    if action == "reply":
        check(len(item["messages"]) < MESSAGES, "Send a new request to continue.")
        item["messages"].append(line())
    elif action == "close":
        close(state, item, now, actor["name"])
    else:
        require(False, "Choose a support action.")


def control(tx, actor, payload, now):
    """Read, answer or close one clinic's requests from the owner console."""
    code = payload.get("clinic")
    check(
        code in [default_id(), *tx.get(DIRECTORY, {}).get("codes", [])],
        "Clinic unavailable.",
        404,
    )
    state = load(tx, code)
    action = payload["action"]
    if action != "support-read":
        uid = identifier(payload.get("request_id"))
        require(
            action in ("support-answer", "support-close"), "Choose a support action."
        )
        if not seen(state, uid):
            item = state["open"].get(ref(payload.get("id")))
            check(item, "This request is already closed.")
            if action == "support-answer":
                item["messages"].append(
                    dict(
                        id=uid,
                        name="AsyncEHR support",
                        text=message(payload.get("text")),
                        at=now.isoformat(),
                        support=True,
                    )
                )
            else:
                close(state, item, now, "AsyncEHR support")
            save(tx, code, state)
            tx.put(
                "org-audit-" + uuid4().hex,
                dict(
                    actor=actor["id"],
                    action=action,
                    clinic=code,
                    target=item["id"],
                    coverage="",
                    scope="",
                    at=now.isoformat(),
                ),
            )
    return dict(
        open=sorted(state["open"].values(), key=lambda i: (not i["urgent"], i["at"])),
        closed=state["closed"],
        limit=TEXT,
    )
