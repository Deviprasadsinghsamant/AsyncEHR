"""Private notes: a separate record that only its author, or someone they allow, can read.

The signed visit, patient copy, prescription, assistant context and patient export never
contain these notes. A clinician who needs them urgently can open them with a reason. That
lasts for the day, is written to the audit log and is shown to the author for review.
"""

from datetime import timedelta

from backend.auth.permissions import CLINICIANS
from backend.clinical.records import as_date, check, find, issue, ref, string
from backend.notifications.reminders import notify
from backend.scheduling.queue import today

KIND = "Private notes"
ACTIONS = ("private-open", "private-share", "private-stop")
SHARE_DAYS = 90
RECENT = 20


def readable(item, actor):
    """Whether staff may read a restricted entry. The caller has checked `authorOnly`."""
    if item["authorOnly"] == actor["id"]:
        return True
    grant = item.get("allowed", {}).get(actor["id"])
    return bool(grant and grant["through"] >= str(today().date()))


def present(item, actor):
    """Hide who else has access from everyone except the author."""
    item = {k: v for k, v in item.items() if k != "actor"}
    if not item.get("authorOnly") or item["authorOnly"] == actor["id"]:
        return item
    return {k: v for k, v in item.items() if k not in ("allowed", "opened")}


def locked(item, actor):
    """What another clinician sees: that notes exist and whom to ask."""
    if item["kind"] != KIND or actor["role"] not in CLINICIANS:
        return None
    return {k: item[k] for k in ("id", "kind", "at", "author", "status")} | {
        "locked": True,
        "released": False,
    }


def timeline(items, actor, visible):
    result = []
    for item in items:
        row = present(item, actor) if visible(item, actor) else locked(item, actor)
        if row:
            result.append(row)
    return result


def split(draft):
    """Take private answers out of a draft before anything is issued from it."""
    form = draft.get("signedForm") or {}
    keys = form.get("private") or []
    answers = draft.get("specialtyFields") or {}
    notes = {form["fields"][k]: answers[k] for k in keys if answers.get(k)}
    if keys:
        draft["specialtyFields"] = {k: v for k, v in answers.items() if k not in keys}
        # A later form version must not label these as missing answers.
        draft["signedForm"] = dict(
            form, order=[k for k in form.get("order", []) if k not in keys]
        )
    return notes


def store(tx, p, notes, visit, actor, now):
    meta = issue(
        tx, p, KIND, dict(visit=visit, notes=notes, author=actor["name"]), actor, now
    )
    meta["authorOnly"] = actor["id"]
    return meta


def alerts(tx, author):
    return tx.get("private-alerts-" + author, {})


def change(tx, p, actor, action, d, now):
    check(actor["role"] in CLINICIANS, "Clinician required.", 403)
    item = find(p["timeline"], ref(d.get("id")))
    check(item["kind"] == KIND, "Choose private notes.", 422)
    update(tx, p, item, actor, action, d, now)
    if item.get("correction"):
        # A correction can repeat private details, so its access always matches.
        find(p["timeline"], item["correction"])["allowed"] = dict(item["allowed"])
    return {"id": item["id"]}


def update(tx, p, item, actor, action, d, now):
    author = item["authorOnly"]
    allowed = item.setdefault("allowed", {})
    if action == "private-open":
        check(not readable(item, actor), "You can already open these notes.")
        reason = string(d.get("reason"), 300)
        check(len(reason) >= 10, "Explain why you need these notes now.", 422)
        allowed[actor["id"]] = dict(
            name=actor["name"], through=str(now.date()), emergency=True
        )
        event = dict(
            by=actor["id"], name=actor["name"], at=now.isoformat(), reason=reason
        )
        item["opened"] = [event, *item.get("opened", [])][:RECENT]
        waiting = alerts(tx, author)
        waiting[item["id"] + "-" + actor["id"]] = dict(
            event, id=item["id"], patient=p["id"], label=p["name"]
        )
        newest = sorted(waiting, key=lambda k: waiting[k]["at"], reverse=True)[:50]
        tx.put("private-alerts-" + author, {k: waiting[k] for k in newest})
        notify(tx, "staff-" + author, "incoming", now)
        return
    check(author == actor["id"], "Only the author can change access.", 403)
    colleague = ref(d.get("to"))
    if action == "private-stop":
        check(colleague in allowed, "Access already ended.")
        allowed.pop(colleague)
        return
    check(action == "private-share", "Unsupported action.", 422)
    person = next(
        (m for m in tx.get("org-staff", {}).values() if m["id"] == colleague), None
    )
    check(
        person
        and person["enabled"]
        and person["role"] in CLINICIANS
        and colleague != actor["id"],
        "Choose another active clinician.",
        422,
    )
    through = as_date(d.get("through"))
    check(
        now.date() <= through <= now.date() + timedelta(days=SHARE_DAYS),
        "Choose a date in the next 90 days.",
        422,
    )
    check(len(allowed) < 10, "End someone else’s access first.")
    allowed[colleague] = dict(name=person["name"], through=str(through))
    notify(tx, "staff-" + colleague, "incoming", now)


def colleagues(tx, actor):
    return [
        dict(value=m["id"], label=m["name"] + " · " + m["role"])
        for m in tx.get("org-staff", {}).values()
        if m["enabled"] and m["role"] in CLINICIANS and m["id"] != actor["id"]
    ]


def reviewed(tx, actor, key):
    waiting = alerts(tx, actor["id"])
    check(isinstance(key, str) and key in waiting, "Already reviewed.")
    waiting.pop(key)
    tx.put("private-alerts-" + actor["id"], waiting)
    return {}
