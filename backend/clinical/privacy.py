"""Operations scoped to the patient's own grant, including a bounded records export."""

import time
from datetime import date

from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

from backend.auth.portal import portal_actor
from backend.auth.staff import digest, hasher
from backend.clinical.records import (
    Batch,
    check,
    document,
    find,
    phone_index,
    phone_number,
    record_key,
    ref,
    require,
    string,
)
from backend.scheduling.queue import day_key, empty_live, today

PAGE_SIZE = 10


def grants(p, now):
    return [
        {k: g[k] for k in ("id", "name", "scope", "expires")}
        for g in p["grants"]
        if g["enabled"] and g["scope"] != "Patient" and g["expires"] > str(now.date())
    ]


def revoke(tx, p, grant):
    check(grant["enabled"], "Already revoked.")
    grant["enabled"] = False
    key = "portal-" + digest(grant["account"])
    user = tx.get(key)
    if user:
        check(
            user["patient"] == p["id"] and user["id"] == grant["id"],
            "Review portal linkage.",
        )
        user.update(enabled=False, session="")
        user.pop("invite", None)
        tx.put(key, user)
    devices = tx.get("push-devices", {})
    kept = {k: v for k, v in devices.items() if v["owner"] != grant["id"]}
    if kept != devices:
        tx.put("push-devices", kept)


def change_contact(tx, p, data, actor, now):
    require(
        not p.get("duplicateOf"),
        "Resolve this duplicate before changing contact details.",
    )
    require(
        data.get("verified") is True, "Confirm identity and contact ownership first."
    )
    reason = string(data.get("reason"), 250)
    new = phone_number(string(data.get("phone"), 24))
    old = p["phone"]
    require(old != new, "This is already the recorded mobile.")
    old_key = phone_index(old)
    old_index = tx.get(old_key)
    linked = find(old_index["people"], p["id"])
    new_key = phone_index(new)
    index = tx.get(new_key, {"people": []})
    check(
        not any(
            row["name"].casefold() == p["name"].casefold() and row["dob"] == p["dob"]
            for row in index["people"]
        ),
        "Matching identity found. Review both charts before changing the contact.",
    )
    old_index["people"].remove(linked)
    index["people"].append(dict(linked, phone=new))
    tx.put(old_key, old_index)
    tx.put(new_key, index)
    live = tx.get("live", empty_live())
    for entry in live["active"]:
        if entry.get("patient") == p["id"]:
            entry["phone"] = new
    for booking in p["appointments"].values():
        if booking["status"] not in ("Scheduled", "Checked in"):
            continue
        key = day_key(date.fromisoformat(booking["day"]))
        day = tx.get(key)
        item = find(day["appointments"], booking["id"])
        check(item.get("patient") == p["id"], "Review appointment linkage first.")
        item["phone"] = new
        tx.put(key, day)
    live["version"] += 1
    tx.put("live", live)
    for g in p["grants"]:
        if g["enabled"]:
            revoke(tx, p, g)
            if g["scope"] == "Patient":
                g["needsVerification"] = True
    p["phone"] = new
    tx.put(
        "contact-" + p["id"] + "-" + str(p["version"]),
        dict(at=now.isoformat(), by=actor["id"], before=old, after=new, reason=reason),
    )


def reinvite(tx, p, d, now):
    item = find(p["grants"], ref(d.get("id")))
    check(
        item.get("needsVerification")
        and not item["enabled"]
        and item["scope"] == "Patient",
        "This login cannot be restored.",
        403,
    )
    require(d.get("verified") is True, "Confirm account holder identity.")
    require(
        item["expires"] > str(now.date()), "Access expired. Issue a new invitation."
    )
    item.update(enabled=True, evidence=string(d.get("evidence"), 300))
    item.pop("needsVerification")
    key = "portal-" + digest(item["account"])
    user = tx.get(key)
    check(
        user["patient"] == p["id"] and user["id"] == item["id"],
        "Review this patient's linkage.",
    )
    user.pop("password", None)
    user.update(
        enabled=True,
        invite=digest(ref(d.get("secret"))),
        until=int(now.timestamp()) + 900,
        failures=[],
        session="",
    )
    tx.put(key, user)
    return {"account": item["account"]}


def verify_password(store, cookie, password):
    def read(get, put):
        tx = Batch(get)
        actor = portal_actor(tx, cookie, today())
        check(actor["scope"] == "Patient", "Patient access required.", 403)
        key = "portal-" + digest(actor["account"])
        user = tx.get(key)
        check(
            sum(t > time.time() - 900 for t in user["failures"]) < 5,
            "Too many attempts. Wait 15 minutes.",
            429,
        )
        return key, user["password"]

    key, encoded = store.run(read)
    try:
        hasher.verify(encoded, string(password, 128))
    except VerifyMismatchError:

        def fail(get, put):
            user = get(key)
            if user and user.get("password") == encoded:
                user["failures"] = (user["failures"] + [int(time.time())])[-5:]
                put(key, user)

        store.run(fail)
        raise HTTPException(403, "Confirm your password.")
    return key, encoded


def portable(tx, p, actor, now, data):
    from backend.clinical.service import patient_view, visible

    view = patient_view(tx, p, actor)
    view.pop("delegates", None)
    entries = view.pop("timeline")
    page = data.get("page", 1)
    pages = max(1, (len(entries) + PAGE_SIZE - 1) // PAGE_SIZE)
    require(type(page) is int and 1 <= page <= pages, "Choose a valid document volume.")
    include = data.get("personal") is True
    if not include:
        view.pop("personal", None)
    start = (page - 1) * PAGE_SIZE
    docs = []
    for meta in entries[start : start + PAGE_SIZE]:
        item = document(tx, p, meta["id"])
        check(visible(item, actor), "Release changed. Start again.", 403)
        docs.append(
            {
                k: item[k]
                for k in ("id", "at", "kind", "status", "author", "clinic", "content")
            }
        )
    return {
        "format": "AsyncClinic PHR 1",
        "generated": now.isoformat(),
        "volume": page,
        "volumes": pages,
        "total_documents": len(entries),
        "includes_private_notes": include,
        "record": view,
        "documents": docs,
    }


def privacy(store, cookie, data):
    from backend.clinical.service import audit

    action = data.get("action")
    require(
        action in ("export", "withdraw", "change-password"), "Unknown account action."
    )
    key, password = verify_password(store, cookie, data.get("password"))
    replacement = None
    if action == "change-password":
        new = string(data.get("replacement"), 128)
        require(
            len(new) >= 15 and new != data.get("password"),
            "Choose a different passphrase of at least 15 characters.",
        )
        replacement = hasher.hash(new)

    def commit(get, put):
        now = today()
        tx = Batch(get)
        actor = portal_actor(tx, cookie, now)
        user = tx.get(key)
        check(
            user["password"] == password
            and actor["scope"] == "Patient"
            and digest(actor["account"]) == key[7:],
            "Access changed. Sign in again.",
            403,
        )
        p = tx.get(record_key(actor["patient"]))
        check(p, "Patient unavailable.", 404)
        result = {"ok": True}
        target = actor["id"]
        if action != "change-password":
            check(
                data.get("version") == p["version"],
                "The record changed. Refresh before continuing.",
            )
        if action == "export":
            result = portable(tx, p, actor, now, data)
            target = "volume-" + str(result["volume"])
        elif action == "withdraw":
            target = ref(data.get("id"))
            g = find(p["grants"], target)
            check(
                g["scope"] in ("Family", "Scheduling", "Billing"),
                "Delegate required.",
                403,
            )
            revoke(tx, p, g)
            p["version"] += 1
            tx.put(record_key(p["id"]), p)
        else:
            user.update(password=replacement, session="", failures=[])
            tx.put(key, user)
        audit(tx, actor, action, p["id"], now, target)
        tx.flush(put)
        return result

    return store.run(commit)
