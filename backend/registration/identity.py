"""Registration stores no credentials. A card is only a pointer for authorised staff."""

import re
import secrets
from difflib import SequenceMatcher
from uuid import uuid4

from backend.auth.staff import digest
from backend.clinical.records import (
    as_date,
    check,
    find,
    phone_index,
    record_key,
    ref,
    register,
    require,
    string,
)
from backend.scheduling.queue import phone_number

CONFIG = "registration-config"
RELATIONS = ("Parent", "Child", "Guardian", "Dependent", "Sibling", "Spouse", "Other")
INVERSE = dict(
    zip(
        RELATIONS,
        ("Child", "Parent", "Dependent", "Guardian", "Sibling", "Spouse", "Other"),
    )
)


def config(tx):
    return tx.get(CONFIG, {"revision": 0, "fields": [], "steps": []})


def update_config(tx, d, now, actor):
    old = config(tx)
    check(old["revision"] == d.get("revision"), "Setup changed. Refresh first.")
    fields = d.get("fields", [])
    require(
        isinstance(fields, list) and len(fields) <= 8,
        "Choose up to eight extra fields.",
    )
    schema = []
    seen = set()
    for f in fields:
        require(isinstance(f, dict), "Invalid field.")
        label = string(f.get("label"), 45)
        kind = f.get("kind")
        require(
            kind in ("text", "date", "choice") and label.casefold() not in seen,
            "Choose unique field labels and valid types.",
        )
        require(
            label.casefold()
            not in {
                "phone",
                "name",
                "dob",
                "age",
                "source",
                "external_id",
                "summary",
                "visit_date",
                "__proto__",
                "constructor",
                "__parsed_extra",
            },
            "This label is reserved.",
        )
        require(
            label.isprintable() and label[0] not in "=+-@", "Use a plain field label."
        )
        seen.add(label.casefold())
        choices = []
        if kind == "choice":
            options = f.get("choices")
            require(
                isinstance(options, list) and 2 <= len(options) <= 15,
                "Provide 2–15 choices.",
            )
            choices = [string(x, 50) for x in options]
            require(len(set(choices)) == len(choices), "Remove duplicate choices.")
        schema.append(
            {
                "label": label,
                "kind": kind,
                "required": f.get("required") is True,
                "choices": choices,
            }
        )
    steps = d.get("steps", [])
    require(
        isinstance(steps, list)
        and len(steps) <= 6
        and all(
            x in ("team", "fields", "migration", "rehearsal", "downtime", "restore")
            for x in steps
        ),
        "Invalid checklist.",
    )
    require(len(steps) == len(set(steps)), "Repeated checklist step.")
    result = {
        "revision": old["revision"] + 1,
        "startedAt": old.get("startedAt", old.get("at", now.isoformat())),
        "fields": schema,
        "steps": steps,
        "by": actor["id"],
        "at": now.isoformat(),
    }
    if "restore" in steps:
        previous = old.get("restore")
        if d.get("restore"):
            from backend.clinical.records import integer

            evidence = d["restore"]
            require(
                isinstance(evidence, dict) and evidence.get("matched") is True,
                "Compare the restored control totals first.",
            )
            result["restore"] = {
                "recoveryMs": integer(evidence.get("recoveryMs"), 10**10),
                "records": integer(evidence.get("records"), 10000),
                "at": now.isoformat(),
                "by": actor["id"],
                "matched": True,
            }
        else:
            check(previous, "Record the restore drill first.")
            result["restore"] = previous
    if len(steps) == 6:
        result["completedAt"] = old.get("completedAt", now.isoformat())
    tx.put(CONFIG, result)
    tx.put("registration-config-" + str(result["revision"]), result)
    return result


def answers(tx, d):
    settings = config(tx)
    fields = settings["fields"]
    values = d.get("fields", [])
    require(
        isinstance(values, list) and len(values) <= 8, "Invalid registration fields."
    )
    if fields or values:
        check(
            d.get("revision") == settings["revision"],
            "Registration fields changed. Reopen the form.",
        )
    require(len(values) == len(fields), "Complete registration details.")
    result = []
    for f, raw in zip(fields, values):
        value = string(raw, 160, not f["required"])
        if not value:
            continue
        if f["kind"] == "date":
            value = str(as_date(value))
        if f["kind"] == "choice":
            require(value in f["choices"], "Choose a listed value.")
        result.append({"label": f["label"], "value": value})
    return result


def person(tx, pid):
    p = tx.get(record_key(ref(pid)))
    check(p, "Chart unavailable.", 404)
    return p


def summary(p):
    return {
        k: p[k]
        for k in (
            "id",
            "name",
            "phone",
            "age",
            "ageAt",
            "dob",
            "version",
            "duplicateOf",
        )
        if k in p
    }


def chart(tx, pid):
    p = person(tx, pid)
    family = p.get("relations", {})
    tx.prefetch([record_key(k) for k in family])
    return dict(
        **summary(p),
        card=p.get("card", ""),
        fields=p.get("registrationFields", []),
        family=[dict(**summary(person(tx, k)), relation=v) for k, v in family.items()],
        review=p.get("identityReview"),
        source=p.get("importSource"),
    )


def apply(tx, p, d):
    values = answers(tx, d)
    if values:
        p["registrationFields"] = values
        tx.put(record_key(p["id"]), p)


def similar(a, b):
    def norm(s):
        return "".join(sorted(re.findall(r"\w+", s.casefold())))

    a, b = norm(a), norm(b)
    return a == b or (
        min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.8
    )


def card_key(raw):
    value = string(raw, 48).upper().replace("-", "").replace(" ", "")
    require(
        re.fullmatch(r"AE[A-F0-9]{16}", value), "Enter the complete patient card code."
    )
    return "reg-card-" + digest(value)


def rotate(tx, p, revoke):
    if p.get("card"):
        tx.put(card_key(p.pop("card")), {"revoked": True})
    if not revoke:
        code = "AE-" + secrets.token_hex(8).upper()
        key = card_key(code)
        check(not tx.get(key), "Try issuing the card again.")
        tx.put(key, {"patient": p["id"]})
        p["card"] = code


def by_card(tx, value):
    key = card_key(value)
    item = tx.get(key, {})
    check(item.get("patient"), "Card unavailable at this clinic.", 404)
    p = person(tx, item["patient"])
    check(
        p.get("card") and card_key(p["card"]) == key and not p.get("duplicateOf"),
        "Card no longer active.",
    )
    return summary(p)


def lookup(tx, d):
    if d.get("card"):
        return [by_card(tx, d["card"])]
    matches = [
        summary(p)
        for p in tx.get(phone_index(string(d.get("phone"), 24)), {}).get("people", [])
    ]
    known = {x["id"] for x in matches}
    missing = {
        x["duplicateOf"]
        for x in matches
        if x.get("duplicateOf") and x["duplicateOf"] not in known
    }
    tx.prefetch([record_key(pid) for pid in missing])
    return matches + [
        dict(summary(person(tx, pid)), preferred=True) for pid in sorted(missing)
    ]


def ensure_inactive(tx, pid):
    from backend.facilities.directory import DIRECTORY_KEY

    live = tx.get("live", {})
    keys = [
        prefix + pid
        for prefix in (
            "admission-claim-",
            "occupant-patient-",
            "unit-lock-theatre-patient-",
            "queue-member-",
        )
    ]
    tx.prefetch(keys)
    check(
        not any(tx.get(key) for key in keys),
        "Reconcile active care before retiring this chart.",
    )
    heads = [live]
    if live.get("outpatientV2"):
        plan = tx.get(DIRECTORY_KEY, {})
        if not plan.get("queueIndexed"):
            lanes = ["lane-" + key for key in plan.get("prefixes", {})]
            check(
                len(lanes) <= 100,
                "Enable the queue index before checking a large directory.",
            )
            tx.prefetch(lanes)
            heads.extend(tx.get(key, {}) for key in lanes)
    check(
        not any(t.get("patient") == pid for h in heads for t in h.get("active", [])),
        "Reconcile active visits before retiring this chart.",
    )


def change(tx, d, action, actor, now):
    p = person(tx, d.get("patient"))
    check(p["version"] == d.get("version"), "Chart changed. Search again.")
    check(
        not p.get("duplicateOf") or action == "undo",
        "Use the preferred chart or undo this decision.",
    )
    twin = None
    if action in ("issue", "revoke"):
        rotate(tx, p, action == "revoke")
    elif action == "details":
        p["registrationFields"] = answers(tx, d)
    elif action in ("relate", "unlink", "duplicate", "distinct", "undo"):
        twin = person(tx, d.get("other"))
        check(
            twin["id"] != p["id"] and twin["version"] == d.get("otherVersion"),
            "Choose another current chart.",
        )
        if action in ("relate", "unlink"):
            check(not twin.get("duplicateOf"), "Use the preferred chart.")
            for a, b in [(p, twin), (twin, p)]:
                links = a.setdefault("relations", {})
                if action == "unlink":
                    check(b["id"] in links, "Family link changed.")
                    del links[b["id"]]
                else:
                    rel = d.get("relation")
                    require(rel in RELATIONS, "Select a relationship.")
                    check(
                        len(links) < 20 and b["id"] not in links,
                        "This relationship already exists or the family limit was reached.",
                    )
                    links[b["id"]] = rel if a is p else INVERSE[rel]
        else:
            reason = string(d.get("reason"), 300)
            if action == "undo":
                check(
                    p.get("duplicateOf") == twin["id"], "The preferred chart changed."
                )
            else:
                check(not twin.get("duplicateOf"), "Choose a current chart.")
            if action == "duplicate":
                check(
                    not p.get("aliases")
                    and not p.get("relations")
                    and not p.get("draft"),
                    "Review dependent links, preferred charts and drafts first.",
                )
                check(
                    not any(
                        a.get("status") in ("Scheduled", "Checked in")
                        for a in p.get("appointments", {}).values()
                    ),
                    "Reconcile current bookings first.",
                )
                ensure_inactive(tx, p["id"])
                p["duplicateOf"] = twin["id"]
                twin.setdefault("aliases", []).append(p["id"])
                rotate(tx, p, True)
            elif action == "undo":
                p.pop("duplicateOf")
                twin["aliases"].remove(p["id"])
            index = tx.get(phone_index(p["phone"]))
            entry = find(index["people"], p["id"])
            if action == "duplicate":
                entry["duplicateOf"] = twin["id"]
            else:
                entry.pop("duplicateOf", None)
            tx.put(phone_index(p["phone"]), index)
            p["identityReview"] = {
                "decision": action,
                "other": twin["id"],
                "at": now.isoformat(),
            }
            tx.put(
                "identity-review-" + uuid4().hex,
                dict(
                    p["identityReview"], patient=p["id"], by=actor["id"], reason=reason
                ),
            )
        twin["version"] += 1
        tx.put(record_key(twin["id"]), twin)
    else:
        require(False, "Unknown registration change.")
    p["version"] += 1
    tx.put(record_key(p["id"]), p)
    return {"patient": p["id"]}


def create(tx, d, actor, now):
    require(
        any(c.isalpha() for c in string(d.get("name"), 80)), "Enter a patient name."
    )
    require(not d.get("dob") or d.get("age") is None, "Enter age or birth date.")
    phone = phone_number(string(d.get("phone"), 24))
    candidates = tx.get(phone_index(phone), {}).get("people", [])
    if any(similar(r["name"], d["name"]) for r in candidates):
        check(
            d.get("distinct") is True,
            "Review similar charts and confirm a different patient.",
        )
    p = register(tx, d, actor, now, distinct=d.get("distinct") is True)
    apply(tx, p, d)
    if d.get("relative"):
        change(
            tx,
            {
                "patient": p["id"],
                "version": p["version"],
                "other": d["relative"],
                "otherVersion": d.get("relativeVersion"),
                "relation": d.get("relation"),
            },
            "relate",
            actor,
            now,
        )
    return {"patient": p["id"]}
