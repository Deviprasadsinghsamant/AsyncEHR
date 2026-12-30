"""Owner-only configuration. Everything below runs inside the authenticated transaction."""

import json
from datetime import datetime
from uuid import UUID

from backend.auth.staff import digest
from backend.clinical.records import require, string
from backend.facilities.directory import DIRECTORY_KEY
from backend.features.policy import (
    CLINICAL,
    LIMITS,
    PACKAGES,
    REGISTRY,
    ROLES,
    current,
    decide,
    empty,
    iso,
    restricted,
)
from backend.infrastructure.tenants import DIRECTORY, default_id, key
from backend.operations.common import PAGE
from backend.scheduling.queue import check, empty_live


def timestamp(raw, now):
    if not raw:
        return ""
    require(isinstance(raw, str) and len(raw) <= 36, "Invalid effective date.")
    try:
        instant = datetime.fromisoformat(raw)
    except ValueError:
        require(False, "Invalid effective date.")
    require(
        instant.tzinfo and instant > now and instant.year <= 2100,
        "Choose a future date with a timezone.",
    )
    return iso(instant)


def validate(raw, sites, now):
    require(
        isinstance(raw, dict)
        and isinstance(raw.get("plan"), str)
        and raw["plan"] in PACKAGES,
        "Unknown package.",
    )
    cfg = empty(raw["plan"])
    require(
        set(raw) <= set(cfg) and isinstance(raw.get("freeze", False), bool),
        "Invalid policy fields.",
    )
    cfg["freeze"] = raw.get("freeze", False)
    for field in ("overrides", "facilities", "limits"):
        require(isinstance(raw.get(field, {}), dict), "Invalid " + field)
    for k, v in raw.get("overrides", {}).items():
        require(
            k in REGISTRY
            and isinstance(v, dict)
            and set(v) <= {"mode", "until"}
            and v.get("mode") in ("allow", "deny"),
            "Unknown feature or override.",
        )
        cfg["overrides"][k] = dict(mode=v["mode"], until=timestamp(v.get("until"), now))
    for sid, denied in raw.get("facilities", {}).items():
        require(
            sid in sites
            and isinstance(denied, list)
            and all(
                isinstance(k, str) and k in REGISTRY and REGISTRY[k]["site"]
                for k in denied
            ),
            "Invalid facility exclusion.",
        )
        if denied:
            cfg["facilities"][sid] = sorted(set(denied))
    for k, n in raw.get("limits", {}).items():
        require(
            k in LIMITS and type(n) is int and 0 <= n <= 1000000,
            "Limits must be whole numbers from 0 to 1,000,000.",
        )
        cfg["limits"][k] = n
    return cfg


def signature(obj):
    return digest(json.dumps(obj, sort_keys=True, separators=(",", ":")))


def initial():
    return dict(revision=0, current=empty("clinic@1"))


def usage_key(now):
    return "feature-ai-" + now.strftime("%Y-%m")


def impact(read, directory, live):
    # One bounded sample. Never send patient, appointment or staff details to owners.
    lanes = [
        x["id"]
        for x in directory.get("items", {}).values()
        if x["kind"] == "assignment"
    ]
    wards = list(read("ward-directory", {}).get("wards", {}))
    facilities = [
        x["id"] for x in directory.get("items", {}).values() if x["kind"] == "facility"
    ]
    totals = {
        "Queue entries": len(live.get("active", [])),
        "Ward cases": 0,
        "Diagnostic reviews": 0,
        "Unsettled accounts": 0,
    }
    for label, keys, prefix, field in [
        ("Queue entries", lanes, "lane-", "active"),
        ("Ward cases", wards, "ward-", "queue"),
    ]:
        if len(keys) > 8:
            totals[label] = None
        else:
            for uid in keys:
                totals[label] += len(read(prefix + uid, {}).get(field, []))
    from backend.actions.projections import finished

    for label, prefix in [
        ("Diagnostic reviews", "orders-"),
        ("Unsettled accounts", "accounts-"),
    ]:
        if len(facilities) > 4:
            totals[label] = None
            continue
        for sid in facilities:
            name = prefix + sid
            head = read(name, {})
            pages = (head.get("size", 0) + PAGE - 1) // PAGE
            if pages > 16:
                totals[label] = None
                break
            opened = [i for i in range(pages) if str(i) not in head.get("settled", {})]
            if len(opened) > 2:
                totals[label] = None
                break
            for i in opened:
                rows = read(name + "-" + str(i))
                if not rows:
                    totals[label] = None
                    break
                totals[label] += sum(not finished(name, r) for r in rows.values())
            if totals[label] is None:
                break
    return totals


def control(tx, actor, data, now, fresh):
    code = data.get("clinic")
    require(
        isinstance(code, str)
        and code
        and (code == default_id() or code in tx.get(DIRECTORY, {"codes": []})["codes"]),
        "Unknown clinic.",
    )

    def read(k, default=None):
        return tx.get(key(code, k), default)

    def write(k, v):
        tx.put(key(code, k), v)

    live = read("live", empty_live())
    doc = live.get("entitlements", {})
    rev = doc.get("revision", 0)
    cfg = current(live, now)
    pending = doc.get("starts", "") > iso(now)
    action = data["action"]
    if action == "features-history":
        n = data.get("before", rev + 1)
        require(type(n) is int and 0 < n <= rev + 1, "Invalid history cursor.")
        entries = [
            read("feature-event-" + str(i)) for i in range(n - 1, max(n - 6, 0), -1)
        ]
        return dict(
            entries=[e for e in entries if e], before=max(0, n - 5) if n > 6 else 0
        )
    directory = read(DIRECTORY_KEY, {})
    sites = {
        s["id"]: s["name"]
        for s in directory.get("items", {}).values()
        if s["kind"] == "facility"
    }
    if action == "features":
        roster = read("org-staff", {})
        proposal = read("feature-review", {})
        return dict(
            clinic=code,
            revision=rev,
            config=cfg,
            managed=bool(live.get("managedFeatures")),
            allowLegacy=cfg["plan"] == "legacy@1"
            or read("feature-event-1", {}).get("before", {}).get("plan") == "legacy@1",
            parallel=bool(live.get("outpatientV2")),
            sites=sites,
            scheduled=dict(config=doc["future"], starts=doc["starts"])
            if pending
            else None,
            changed=doc.get("at"),
            changedBy=doc.get("by"),
            roles=ROLES,
            registry=list(REGISTRY.values()),
            plans={k: sorted(v) for k, v in PACKAGES.items()},
            now=iso(now),
            fresh=fresh,
            owner=actor["id"],
            reasons={
                k: decide(cfg, k, now, restricted=restricted(live, now))
                for k in REGISTRY
            },
            usage=dict(
                doctors=sum(
                    bool(r["enabled"]) and r["role"] in CLINICAL
                    for r in roster.values()
                ),
                facilities=sum(
                    s["kind"] == "facility" and s["active"]
                    for s in directory.get("items", {}).values()
                ),
                aiMonthly=read(usage_key(now), {}).get("count", 0),
            ),
            review=dict(proposal, own=proposal["actor"] == actor["id"])
            if proposal.get("revision") == rev
            and proposal.get("expires", "") > iso(now)
            else None,
        )
    require(
        action in ("features-preview", "features-apply"), "Unknown feature command."
    )
    mutation = action == "features-apply"
    if mutation:
        try:
            rid = UUID(str(data.get("request_id"))).hex
        except ValueError:
            require(False, "Request ID is required.")
        receipt = "feature-receipt-" + rid
        fingerprint = signature(dict(data, owner=actor["id"]))
        prior = read(receipt)
        if prior:
            check(prior["hash"] == fingerprint, "Request ID already used.")
            return prior["result"]
    check(
        data.get("revision") == rev,
        "Policy changed. Reload this clinic before applying.",
    )
    starts = timestamp(data.get("starts"), now)
    at = datetime.fromisoformat(starts).astimezone(now.tzinfo) if starts else now
    after = validate(data.get("config"), sites, at)
    if after["plan"] == "legacy@1":
        original = read("feature-event-1", {}).get("before", {})
        check(
            cfg["plan"] == "legacy@1" or original.get("plan") == "legacy@1",
            "Legacy access cannot be assigned as a new package.",
        )
    role = data.get("role", "")
    site = data.get("site", "")
    require(
        (role == "" or role in ROLES)
        and (site == "" or isinstance(site, str) and site in sites),
        "Invalid preview scope.",
    )
    rows = []
    errors = []
    for k, r in REGISTRY.items():
        before = decide(cfg, k, at, site, role=role, restricted=restricted(live, at))
        reason = decide(after, k, at, site, role=role, restricted=restricted(live, at))
        if after["overrides"].get(k, {}).get("mode") == "allow" and decide(
            dict(after, freeze=False), k, at
        ).startswith("Requires"):
            errors.append(r["title"] + " · " + decide(dict(after, freeze=False), k, at))
        rows.append(dict(key=k, before=before, reason=reason))
    counts = impact(read, directory, live)
    token = signature(
        [
            code,
            rev,
            live.get("subscription", {}),
            directory.get("revision", 0),
            cfg,
            after,
            starts,
            rows,
            counts,
            site,
            role,
        ]
    )
    if not mutation:
        return dict(
            fresh=fresh,
            rows=rows,
            errors=errors,
            counts=counts,
            preview=token,
            approval=after["freeze"] and not cfg["freeze"],
            replaces=pending,
        )
    check(
        fresh,
        "Sign in again as owner before applying changes. Your login must be less than five minutes old.",
        403,
    )
    check(not errors, "Resolve feature dependencies first.")
    check(
        token == data.get("preview") and data.get("confirm") == code,
        "Preview changed or wrong clinic. Review again.",
    )
    reason = string(data.get("reason"), 300)
    reference = string(data.get("reference"), 80)
    check(
        after != cfg or pending or not live.get("managedFeatures"),
        "No changes to apply.",
    )
    author = actor["id"]
    reviewer = None
    if after["freeze"] and not cfg["freeze"]:
        from datetime import timedelta

        proposal = read("feature-review", {})
        if data.get("approve"):
            check(
                proposal.get("revision") == rev
                and proposal["expires"] > iso(now)
                and proposal["config"] == after
                and proposal["starts"] == starts
                and proposal["reference"] == reference
                and proposal["reason"] == reason,
                "Review expired or changed.",
            )
            check(
                proposal["actor"] != author,
                "A different owner must approve this pause.",
                403,
            )
            reviewer = author
            author = proposal["actor"]
        else:
            write(
                "feature-review",
                dict(
                    actor=author,
                    revision=rev,
                    expires=iso(now + timedelta(hours=24)),
                    config=after,
                    starts=starts,
                    reason=reason,
                    reference=reference,
                ),
            )
            result = dict(awaiting=True, revision=rev)
            write(receipt, dict(hash=fingerprint, result=result))
            write(
                "feature-proposal-" + rid,
                dict(
                    actor=author,
                    at=iso(now),
                    revision=rev,
                    reference=reference,
                    reason=reason,
                    config=after,
                    starts=starts,
                ),
            )
            return result
    version = rev + 1
    event = dict(
        revision=version,
        before=cfg,
        after=after,
        actor=author,
        reviewer=reviewer,
        reason=reason,
        reference=reference,
        at=iso(now),
        starts=starts,
        replaced=doc.get("starts") if pending else None,
    )
    new = dict(
        revision=version, current=cfg if starts else after, at=iso(now), by=actor["id"]
    )
    if starts:
        new.update(starts=starts, future=after)
    live.update(entitlements=new, managedFeatures=True, version=live["version"] + 1)
    write("live", live)
    write("feature-event-" + str(version), event)
    if not starts and decide(after, "push.reminders", now):
        write("push-outbox", {})
    hub = read("display-devices-v1")
    if hub:
        from backend.features.policy import display_policy

        hub["access"] = display_policy(live)
        write("display-devices-v1", hub)
    if not starts and after["facilities"]:
        if hub:
            for part in ("pending", "devices"):
                hub[part] = {
                    k: v
                    for k, v in hub[part].items()
                    if not decide(
                        after,
                        "queue.display",
                        now,
                        v.get("device", v).get("facility", ""),
                    )
                }
            write("display-devices-v1", hub)
    if not starts and decide(after, "queue.display", now):
        write("display-devices-v1", dict(pending={}, devices={}, failures=[]))
    result = dict(revision=version)
    write(receipt, dict(hash=fingerprint, result=result))
    return result
