"""One facility boundary for diagnostic and cash desk reads and commands."""

from backend.auth import jobs
from backend.auth.permissions import CLINICIANS
from backend.billing import accounts, reconciliation
from backend.clinical.records import (
    check,
    document,
    find,
    integer,
    phone_index,
    record_key,
    ref,
)
from backend.clinical.service import audit
from backend.documents import reports
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications.reminders import notify
from backend.operations import diagnostics as dx
from backend.operations.common import (
    FINANCE,
    OPERATOR,
    SUPERVISOR,
    VERIFY,
    book,
    listing,
    setup,
    sites,
    tariff,
)


def tests(actor, day):
    """The jobs this person can switch between in Tests, their own first."""
    own = actor.get("post", actor["role"])
    found = [] if own not in (*CLINICIANS, *OPERATOR, VERIFY) else [("", own)]
    for name in ("laboratory", "imaging", "results"):
        (job,) = jobs.DESKS[name]
        if job != own and jobs.places(actor, job, day):
            found.append((name, job))
    return [
        dict(desk=name, job=job, active=job == actor["role"]) for name, job in found
    ]


def read(tx, actor, plan, now, action, d):
    choices = sites(tx, actor, plan, now)
    diagnostic = actor["role"] in (*CLINICIANS, *OPERATOR, VERIFY)
    check(diagnostic or actor["role"] in FINANCE, "Operations access required.", 403)
    if action == "home":
        return dict(
            staff=actor,
            sites=choices,
            hospital=bool(plan.get("wardPilot"))
            and actor["role"]
            in (
                "Lab operator",
                "Result verifier",
                "Finance supervisor",
                "Doctor",
                "Dentist",
            ),
            desk="diagnostics" if diagnostic else "billing",
            desks=tests(actor, str(now.date())) if diagnostic else [],
            off=[
                k
                for k in choices
                if not plan.get("operations", {}).get(k, {}).get("enabled")
            ],
            today=str(now.date()),
        )
    site = ref(d.get("facility"))
    check(site in choices, "No current coverage at this facility.", 403)
    enabled = plan.get("operations", {}).get(site, {}).get("enabled", False)
    if action == "settings":
        check(actor["role"] == SUPERVISOR, "Finance supervisor required.", 403)
        return {
            "enabled": enabled,
            "paused": plan.get("operations", {}).get(site, {}).get("paused", False),
            "version": plan["revision"],
            "catalog": book(tx, site),
            "services": [
                dict(value=k, label=v["name"])
                for k, v in plan["items"].items()
                if v["kind"] == "service" and v["active"] and v["facility"] == site
            ],
        }
    check(
        enabled,
        "Billing and tests are not switched on here yet. A manager or finance supervisor does this in Billing, under Tariffs.",
    )
    page = integer(d.get("page", -1), 10000000, -1)
    check(
        diagnostic == (action in ("order", "orders", "upload")),
        "Workspace access required.",
        403,
    )
    if diagnostic:
        if action == "orders":
            result = listing(tx, "orders-" + site, page)

            def permitted(r):
                return dx.assigned(r, actor, now, tx)

            result["items"] = [r for r in result["items"] if permitted(r)]
            result["critical"] = [
                r for r in tx.get("critical-" + site, {}).values() if permitted(r)
            ]
            if actor["role"] == VERIFY:
                team = dx.clinicians(tx, site, now)
                for row in result["items"] + result["critical"]:
                    row["needsCover"] = dx.needs_cover(row, team, now)
            return result
        row = dx.get_order(tx, site, actor, d.get("id"), now)
        audit(tx, actor, action, row["patient"], now, row["id"])
        if action == "upload":
            check(actor["role"] in CLINICIANS, "Clinician required.", 403)
            p = tx.get(record_key(row["patient"]))
            item = find(p["reports"], ref(d.get("upload")))
            check(
                item.get("order") == row["id"] and item.get("document"),
                "Upload unavailable.",
                403,
            )
            doc = document(tx, p, item["document"])
            return dict(doc, pages=reports.pages(tx, doc))
        check(action == "order", "Unsupported view.", 403)
        return dx.drill(tx, row, actor, now)
    if action == "order-coverage":
        return reconciliation.coverage(tx, site, page, now)
    if action == "charge-history":
        return reconciliation.history(tx, site, d, now)
    if action == "reconciliation":
        return reconciliation.details(tx, site, d, now)
    if action in ("accounts", "shifts"):
        result = listing(tx, action + "-" + site, page)
        if action == "shifts" and actor["role"] != SUPERVISOR:
            result["items"] = [
                s for s in result["items"] if s["operator"] == actor["id"]
            ]
        return result
    if action == "till":
        s = accounts.shift(tx, site, d.get("id"))
        check(
            s["operator"] == actor["id"] or actor["role"] == SUPERVISOR,
            "Select your own till.",
            403,
        )
        return dict(
            shift=s,
            mayApprove=accounts.approver(tx, s, actor, str(now.date())),
            **listing(tx, "postings-" + s["id"], page),
        )
    if action == "search":
        return dict(
            items=[
                {k: v for k, v in x.items() if k in ("name", "id", "dob", "age")}
                for x in tx.get(phone_index(d.get("phone", "")), {}).get("people", [])
            ]
        )
    pid = ref(d.get("patient"))
    p = tx.get(record_key(pid))
    check(p, "Unknown patient.", 404)
    audit(tx, actor, action, pid, now, site)
    docs = [x for x in p["timeline"] if x.get("accountSite") == site]
    if action == "document":
        doc = document(tx, p, d.get("id"))
        check(doc.get("accountSite") == site, "Account document unavailable.", 403)
        return doc
    check(action == "account", "Invalid view.", 403)
    a = accounts.account(tx, site, pid)
    return dict(
        a,
        name=p["name"],
        ending=p["phone"][-4:],
        documents=docs,
        totals=accounts.totals(a),
    )


def execute(tx, actor, plan, now, action, d):
    site = ref(d.get("facility"))
    if action == "grant":
        return setup(tx, plan, site, actor, now, d)
    check(site in sites(tx, actor, plan, now), "No active coverage.", 403)
    # A manager may be the first to work here, before anyone was given access.
    config = plan.setdefault("operations", {}).setdefault(site, {"grants": {}})
    if action in ("activate", "tariff", "rollout"):
        check(
            actor["role"] == SUPERVISOR and not plan.get("paused"),
            "Finance supervisor required.",
            403,
        )
        if action == "rollout":
            check(
                config.get("enabled")
                and type(d.get("paused")) is bool
                and plan["revision"] == d.get("version"),
                "Refresh before changing rollout.",
            )
            config["paused"] = d["paused"]
            plan["revision"] += 1
            tx.put(DIRECTORY_KEY, plan)
            return {"paused": config["paused"]}
        if action == "tariff":
            return tariff(tx, site, d, actor, now)
        check(
            not config.get("enabled")
            and plan["revision"] == d.get("version")
            and d.get("approved") is True,
            "Review facility charge rules first.",
        )
        config.update(enabled=True, approvedBy=actor["id"], approvedAt=now.isoformat())
        plan["revision"] += 1
        tx.put(DIRECTORY_KEY, plan)
        return {"enabled": True}
    check(config.get("enabled"), "Operations disabled.", 403)
    if action == "review-charges":
        return reconciliation.review(tx, site, d, actor, now)
    if actor["role"] not in FINANCE:
        return dx.change(tx, site, actor, now, action, d)
    if action in ("open", "close", "approve"):
        return accounts.manage_shift(tx, site, actor, action, d, now)
    if action == "share":
        p = tx.get(record_key(d.get("patient")))
        check(p, "Patient unavailable.", 404)
        meta = find(p["timeline"], ref(d.get("id")))
        check(
            meta.get("accountSite") == site and meta["kind"] != "Pricing",
            "Document unavailable.",
            403,
        )
        check(
            d.get("release") is not meta["released"] and type(d.get("release")) is bool,
            "Refresh this document.",
        )
        meta["released"] = d["release"]
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
        notify(tx, p["id"], "update", now)
        return {"id": meta["id"]}
    return accounts.posting(tx, site, actor, action, d, now)


def mount(router, run, mutation):
    from fastapi import Request

    @router.post("/operations/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            if cmd.action == "grants":
                return setup(tx, plan, ref(cmd.data.get("facility")), actor, now)
            result = read(tx, actor, plan, now, cmd.action, cmd.data)
            if cmd.action not in (
                "order",
                "account",
                "upload",
                "document",
                "home",
                "settings",
            ):
                audit(
                    tx,
                    actor,
                    "operations-" + cmd.action,
                    "",
                    now,
                    cmd.data.get("facility", ""),
                )
            return result

        return run(request, invoke)

    @router.post("/operations")
    def change(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            result = execute(tx, actor, plan, now, cmd.action, cmd.data)
            target = result.get("id") or cmd.data.get("user") or cmd.data["facility"]
            pid = (
                cmd.data.get("patient", "")
                if actor["role"] in FINANCE
                and cmd.action not in ("open", "close", "approve", "activate", "tariff")
                else ""
            )
            if actor["role"] not in FINANCE and cmd.action != "grant":
                pid = tx.get("order-" + result["id"])["patient"]
            audit(
                tx,
                actor,
                "operations-" + cmd.action,
                ref(pid) if pid else "",
                now,
                target,
            )
            return result

        def recheck(tx, actor, plan, now):
            site = ref(cmd.data.get("facility"))
            if cmd.action == "grant":
                from backend.auth.permissions import require_access

                require_access(actor, "directory.manage", site)
            else:
                check(site in sites(tx, actor, plan, now), "Access expired.", 403)
                if cmd.action == "review-charges":
                    check(
                        actor["role"] == SUPERVISOR, "Finance supervisor required.", 403
                    )
                if actor["role"] not in FINANCE:
                    dx.get_order(tx, site, actor, cmd.data.get("id"), now)

        from backend.features.guards import operation

        return run(request, invoke, cmd, recheck=recheck, guard=operation)
