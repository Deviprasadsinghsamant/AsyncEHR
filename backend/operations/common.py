"""Bounded direct-key projections shared by SQLite and Firestore."""

from backend.auth import jobs
from backend.auth.permissions import CLINICIANS, HOUSEKEEPING, require_access
from backend.clinical.records import as_date, check, integer, ref, require, string
from backend.scheduling.roster import roster

OPERATOR = {"Lab operator": "Laboratory", "Imaging operator": "Imaging"}
VERIFY = "Result verifier"
SUPERVISOR = "Finance supervisor"
FINANCE = ("Cashier", SUPERVISOR)
ROLES = (*OPERATOR, VERIFY, *FINANCE)
PAGE = 32


def publish(tx, key, obj, summary):
    # Each entity owns a stable slot. Updates never copy clinical bodies to indexes.
    if "page" not in obj:
        head = tx.get(key, {"size": 0})
        obj["page"] = head["size"] // PAGE
        head["size"] += 1
        tx.put(key, head)
    address = f"{key}-{obj['page']}"
    page = tx.get(address, {})
    summary["slot"] = page.get(obj["id"], {}).get("slot", len(page))
    page[obj["id"]] = summary
    tx.put(address, page)
    # Only record fully settled pages. Pre-upgrade pages remain discoverable.
    if len(page) == PAGE and key.startswith(("orders-", "accounts-", "shifts-")):
        from backend.actions.projections import finished

        head = tx.get(key)
        closed = head.setdefault("settled", {})
        number = str(obj["page"])
        done = all(finished(key, x) for x in page.values())
        if done != (number in closed):
            if done:
                closed[number] = True
            else:
                del closed[number]
            tx.put(key, head)


def listing(tx, key, page):
    last = max(0, (tx.get(key, {}).get("size", 0) - 1) // PAGE)
    if page == -1:
        page = last
    check(0 <= page <= last, "Refresh this list.")
    items = tx.get(f"{key}-{page}", {})
    return dict(
        page=page,
        last=last,
        items=sorted(items.values(), key=lambda x: x.get("slot", 0), reverse=True),
    )


def sites(tx, actor, plan, now):
    if "where" in actor:
        # Someone doing a second job, at the facilities where they hold it.
        keys = plan["items"] if "*" in actor["where"] else actor["where"]
    elif actor["role"] in CLINICIANS:
        keys = {
            l["facility"]
            for l in roster(tx, now.date(), actor).values()
            if l["state"] == "Active"
        }
    else:
        keys = {
            k
            for k, v in plan.get("operations", {}).items()
            if v.get("grants", {}).get(actor["id"], "") >= str(now.date())
        }
    return {
        k: r["name"]
        for k, r in plan["items"].items()
        if k in keys and r["kind"] == "facility" and r["active"]
    }


def clinicians(tx, facility, now):
    return {
        l["providerId"]: l["dentist"]
        for l in roster(tx, now.date(), {"role": "Reception"}).values()
        if l["facility"] == facility and l["state"] == "Active"
    }


def give(tx, plan, facility, actor, now, user, job, through):
    """Let someone do another job here until a date, or take it away."""
    from backend.auth.staff import staff_key

    team = tx.get("org-staff", {})
    phone = next((k for k, a in team.items() if a["id"] == user), None)
    member = tx.get(staff_key(phone)) if phone else None
    check(
        member and member["enabled"] and jobs.may_hold(member["role"], job),
        "Choose an active staff member and the work they will do.",
    )
    # Reception is one desk for every facility, so only a manager of all may give it.
    require_access(actor, "directory.manage", None if job == jobs.FRONT else facility)
    # Tests show results, which a manager without clinical duties may not read.
    check(
        not (user == actor["id"] and job in jobs.TESTS and not jobs.clinician(actor)),
        "Another manager or a doctor must give you this work.",
        403,
    )
    held = jobs.current(member.get("jobs"), str(now.date()))
    if through:
        expiry = as_date(through)
        check(expiry >= now.date(), "Choose a date from today.")
        held.setdefault(job, {})[facility] = str(expiry)
    else:
        check(held.get(job, {}).pop(facility, None), "This work was already removed.")
        if not held[job]:
            del held[job]
    member["jobs"] = team[phone]["jobs"] = held
    tx.put(staff_key(phone), member)
    tx.put("org-staff", team)


def setup(tx, plan, facility, actor, now, data=None):
    require_access(actor, "directory.manage", facility)
    check(
        plan["items"].get(facility, {}).get("kind") == "facility",
        "Facility unavailable.",
    )
    day = str(now.date())
    people = {
        a["id"]: dict(
            name=a["name"],
            role=a["role"],
            # Work that starts only after a manager names a last day.
            dated=a["role"] in (*ROLES, "Pharmacist"),
            jobs={
                job: rows[facility]
                for job, rows in jobs.current(a.get("jobs"), day).items()
                if facility in rows
            },
            choices=[
                job
                for job in jobs.GIVEN
                if jobs.may_hold(a["role"], job)
                and (job != jobs.FRONT or actor.get("directoryScope") == "*")
                and (
                    job not in jobs.TESTS
                    or a["id"] != actor["id"]
                    or jobs.clinician(actor)
                )
            ],
        )
        for a in tx.get("org-staff", {}).values()
        if a["enabled"] and a["role"] != HOUSEKEEPING
    }
    config = plan.setdefault("operations", {}).setdefault(facility, {"grants": {}})
    if data is None:
        return dict(
            people=people,
            grants=config["grants"],
            revision=plan["revision"],
            enabled=config.get("enabled", False),
        )
    check(
        plan["revision"] == data.get("revision") and not plan.get("paused"),
        "Refresh settings first.",
    )
    user = ref(data.get("user"))
    job = data.get("job")
    if job and job != people.get(user, {}).get("role"):
        give(tx, plan, facility, actor, now, user, job, data.get("through"))
        # Nothing in the directory changed, so other open screens stay valid.
        return dict(revision=plan["revision"])
    check(
        people.get(user, {}).get("dated") or user in config["grants"],
        "Choose an operations staff member.",
    )
    if data.get("through"):
        expiry = as_date(data["through"])
        check(
            user in people and expiry >= now.date(),
            "Choose an active staff member and valid coverage date.",
        )
        config["grants"][user] = str(expiry)
    else:
        config["grants"].pop(user, None)
    plan["revision"] += 1
    from backend.facilities.directory import DIRECTORY_KEY

    tx.put(DIRECTORY_KEY, plan)
    return dict(revision=plan["revision"])


def book(tx, facility):
    return tx.get("tariff-" + facility, {"version": 0, "items": {}})


def tariff(tx, facility, d, actor, now):
    catalog = book(tx, facility)
    check(catalog["version"] == d.get("version"), "Tariffs changed. Refresh first.")
    code = string(d.get("code"), 32).upper()
    require(
        all(c.isalnum() or c in "-_" for c in code), "Use letters, digits or hyphens."
    )
    previous = catalog["items"].get(code)
    category = d.get("category")
    require(
        category in ("Laboratory", "Imaging", "Consultation", "Package"),
        "Choose the service type.",
    )
    check(
        not previous or previous["category"] == category,
        "Do not reuse a code for a different service type.",
    )
    name = string(d.get("name"), 120)
    service = ""
    if category == "Consultation":
        from backend.facilities.directory import DIRECTORY_KEY

        service = ref(d.get("service"))
        target = tx.get(DIRECTORY_KEY)["items"].get(service, {})
        check(
            target.get("facility") == facility
            and target["kind"] == "service"
            and target["active"],
            "Choose a local consultation.",
        )
        check(
            not previous or previous["service"] == service,
            "Service code already linked.",
        )
        name = target["name"]
    check(
        not any(
            r["code"] != code
            and r["active"]
            and (
                r["name"].casefold() == name.casefold()
                or (service and r.get("service") == service)
            )
            for r in catalog["items"].values()
        ),
        "Use the existing service code.",
    )
    price = None if d.get("price") is None else integer(d["price"], minimum=0)
    version = catalog["version"] + 1
    item = dict(
        code=code,
        category=category,
        name=name,
        department=string(d.get("department"), 80),
        requirements=string(d.get("requirements", ""), 240, True),
        template=string(d.get("template", ""), 400, True),
        price=price,
        service=service,
        facility=facility,
        version=version,
        effective=now.isoformat(),
        by=actor["id"],
        active=d.get("retire") is not True,
    )
    check(previous or item["active"], "Select an existing tariff to retire.")
    from backend.billing import packages

    if category == packages.PACKAGE:
        item["includes"] = (
            packages.contents(catalog["items"], d, code)
            if item["active"]
            else previous["includes"]
        )
    elif not item["active"]:
        holder = packages.holding(catalog["items"], code)
        check(not holder, f"Take it out of the package {holder} first.")
    catalog["items"][code] = item
    check(len(catalog["items"]) <= 300, "Service book full.")
    catalog["version"] = version
    tx.put("tariff-" + facility, catalog)
    tx.put(f"tariff-version-{facility}-{version}", item)
    return {"version": version}
