"""Small, bounded configuration per tenant. No reads of patient or booking data."""

import json
from uuid import uuid4

from backend.auth.jobs import front, reception
from backend.auth.permissions import allow, require_access
from backend.auth.staff import digest
from backend.facilities.bootstrap import people, propose
from backend.facilities.validation import dependencies, duty_state, validate
from backend.scheduling.queue import check

DIRECTORY_KEY = "facility-directory-v1"
MAX_ITEMS = 600


def fingerprint(obj):
    return digest(json.dumps(obj, sort_keys=True, ensure_ascii=False))


def on_leave(plan, account, duty, day):
    """Leave approved on the duty roster of the same facility."""
    return any(
        x["site"] == duty["facility"] and x["from"] <= day <= x["through"]
        for x in plan.get("away", {}).get(account, ())
    )


def joined(plan, practitioners, day):
    rows = dict(plan["items"])
    for uid, p in practitioners.items():
        info = rows.get(
            uid, {"kind": "practitioner", "id": uid, "account": p["id"], "active": True}
        )
        rows[uid] = dict(info, name=p["name"], role=p["role"], enabled=p["enabled"])
    for row in plan["items"].values():
        if row["kind"] == "assignment" and row["practitioner"] not in rows:
            uid = row["practitioner"]
            rows[uid] = {
                "id": uid,
                "kind": "practitioner",
                "account": "",
                "active": False,
            }
    for uid, row in list(rows.items()):
        if row["kind"] == "practitioner" and uid not in practitioners:
            rows[uid] = dict(row, name="Former clinician", role="Former", enabled=False)
        elif row["kind"] == "assignment":
            person = rows[row["practitioner"]]
            state = duty_state(
                row,
                day,
                person.get("enabled")
                and person["active"]
                and row["practitioner"] in practitioners,
            )
            if state == "Active" and on_leave(plan, person["account"], row, day):
                state = "On leave"
            rows[uid] = dict(row, state=state)
    return rows


def visible(plan, rows, actor):
    full = allow(actor, "directory.manage")
    if full:
        return list(rows.values())
    site = actor.get("directoryScope")
    reception = not site and actor["role"] == "Reception"
    if reception:
        site = plan["primary"]
    own = {
        k
        for k, r in rows.items()
        if r["kind"] == "practitioner" and r["account"] == actor["id"]
    }
    permitted = set()
    if site:
        permitted = {
            i
            for i, r in rows.items()
            if (i == site or r.get("facility") == site or r["kind"] == "specialty")
            and (
                not reception or (r["active"] and r.get("state", "Active") == "Active")
            )
        }
    else:
        permitted.update(own)
        permitted.update(
            i
            for i, r in rows.items()
            if r["kind"] == "assignment" and r["practitioner"] in own
        )
    for _ in range(2):
        permitted.update(k for i in list(permitted) for k in dependencies(rows[i]))
    result = []
    for uid, r in rows.items():
        if r["kind"] == "practitioner":
            if uid in permitted or (
                actor.get("directoryScope") and r["enabled"] and r["active"]
            ):
                result.append(
                    {
                        k: r[k]
                        for k in ("id", "kind", "active", "enabled", "name", "role")
                    }
                )
        elif uid in permitted:
            if reception:
                r = {
                    k: v for k, v in r.items() if k not in ("leaveFrom", "leaveThrough")
                }
            result.append(r)
    return result


def snapshot(tx, tenant, actor, day, name):
    require_access(actor, "directory.read")
    roster = tx.get("org-staff", {})
    plan = tx.get(DIRECTORY_KEY)
    if not plan:
        plan = propose(tenant, name, roster, day)
    clinicians = people(tenant, roster)
    rows = joined(plan, clinicians, day)
    return plan, rows


def page(plan, rows, actor, day, offset, limit, token):
    full = allow(actor, "directory.manage")
    scope = actor.get("directoryScope", "")
    if scope and not full:
        check(
            rows.get(scope, {}).get("kind") == "facility" and rows[scope]["active"],
            "This facility is inactive.",
            403,
        )
    items = sorted(
        visible(plan, rows, actor),
        key=lambda r: (
            r["id"] != plan["primary"],
            r.get("name", "").casefold(),
            r["id"],
        ),
    )
    from backend.wards.rollout import enabled as hospital_enabled

    stamp = fingerprint([actor["id"], scope, plan["revision"], day, items])
    check(not offset or stamp == token, "Directory changed. Refresh and try again.")
    return {
        "revision": plan["revision"],
        "primary": plan["primary"]
        if any(r["id"] == plan["primary"] for r in items)
        else None,
        "today": day,
        "staff": {
            k: actor[k]
            for k in ("name", "role", "directoryScope", "jobs")
            if actor.get(k)
        },
        "manage": bool(scope),
        "hospitalSetup": bool(scope) and hospital_enabled(False),
        "allSites": full,
        "outpatientV2": bool(plan.get("outpatientV2")),
        "queueVisibility": bool(plan.get("queueVisibility")),
        "economicalQueue": bool(plan.get("economicalQueue")),
        "pausedCare": bool(plan.get("pausedCare")),
        "desk": allow(actor, "legacy")
        or (actor["role"] == "Doctor" and bool(plan.get("outpatientV2")))
        or (bool(plan["revision"]) and reception(front(actor, day))),
        "items": items[offset : offset + limit],
        "token": stamp,
        "nextOffset": offset + limit if len(items) > offset + limit else None,
        "preview": fingerprint(plan) if full and not plan["revision"] else "",
    }


def commit(tx, tenant, actor, command, instant, name):
    day = str(instant.date())
    item = command.item.model_dump(mode="json") if command.item else None
    site = item.get("facility") if item else None
    require_access(actor, "directory.manage", site)
    if actor.get("directoryScope") != "*":
        current = tx.get(DIRECTORY_KEY, {}).get("items", {}).get(site)
        check(
            current and current["kind"] == "facility" and current["active"],
            "This facility is inactive.",
            403,
        )
    key = "facility-command-" + actor["id"] + "-" + command.request_id.hex
    signature = digest(command.model_dump_json())
    receipt = tx.get(key)
    if receipt:
        check(signature == receipt["fingerprint"], "That request ID is already in use.")
        return receipt["response"]
    plan, rows = snapshot(tx, tenant, actor, day, name)
    check(
        plan["revision"] == command.revision,
        "Directory changed. Refresh before saving.",
    )
    before = None
    if not item:
        check(
            not plan["revision"] and command.preview == fingerprint(plan),
            "Setup has changed. Refresh your preview.",
        )
        if not command.solo:
            plan = propose(tenant, name, {}, day, solo=False)
        target = plan["primary"]
    else:
        check(plan["revision"], "Initialise the directory first.")
        if item["id"]:
            check(
                item["id"] in rows
                and rows[item["id"]]["kind"] == item["kind"]
                and rows[item["id"]].get("facility") == site,
                "Unknown directory entry.",
                404,
            )
            before = plan["items"].get(item["id"])
            if not item["active"]:
                # Retirement can only change the flag. Keep all scoped references intact.
                prior = before or rows[item["id"]]
                for field in item:
                    if field != "active":
                        item[field] = prior.get(field, item[field])
        else:
            check(item["active"], "New entries must start active.", 422)
            item["id"] = uuid4().hex
        if item["kind"] == "practitioner":
            check(
                item["id"] in people(tenant, tx.get("org-staff", {})),
                "Select an existing clinician.",
                422,
            )
        validate(item, rows, plan["primary"], day)
        target = item["id"]
        if plan.get("outpatientV2") and target in rows and before != item:
            if item["kind"] == "assignment":
                check(
                    all(
                        item[k] == before[k]
                        for k in ("service", "room", "practitioner")
                    ),
                    "For a different doctor, room or service, retire this duty and add another.",
                )
            # Existing bookings must be reviewed before breaking resource bindings.
            for uid, row in rows.items():
                if row["kind"] != "assignment":
                    continue
                if target in (
                    uid,
                    row["practitioner"],
                    row["service"],
                    row["room"],
                    row["facility"],
                ) and (
                    item["kind"] == "assignment"
                    or not item["active"]
                    or (
                        item["kind"] == "service"
                        and any(
                            before.get(f, default) != item[f]
                            for f, default in (
                                ("duration", 30),
                                ("setup", 0),
                                ("cleanup", 0),
                                ("equipment", []),
                            )
                        )
                    )
                ):
                    check(
                        not tx.get("lane-" + uid, {}).get("active"),
                        "Finish or transfer active tickets before editing this duty.",
                    )
                    dates = sorted(set(tx.get("commitments-" + uid, {}).values()))
                    check(
                        not dates,
                        "Move or cancel bookings first on " + ", ".join(dates[:5]),
                    )
        plan["items"][target] = item
        if plan.get("outpatientV2"):
            from backend.scheduling.roster import allocate

            allocate(plan)
    check(
        len(plan["items"]) <= MAX_ITEMS and len(json.dumps(plan).encode()) < 500000,
        "Directory pilot limit reached. Contact support.",
        409,
    )
    plan["revision"] += 1
    response = {"revision": plan["revision"], "id": target}
    tx.put(DIRECTORY_KEY, plan)
    tx.put(
        key,
        {
            "actor": actor["id"],
            "action": command.action,
            "at": instant.isoformat(),
            "fingerprint": signature,
            "before": before,
            "after": item or {"solo": command.solo, "primary": target},
            "response": response,
        },
    )
    return response
