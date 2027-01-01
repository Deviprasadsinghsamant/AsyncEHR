"""The pharmacy counter, its stock and its buying."""

from fastapi import Request

from backend.clinical.records import catalogue, check, ref
from backend.clinical.service import audit
from backend.features import policy
from backend.operations.common import listing
from backend.pharmacy import books, buying, counter, shop, stock

FEATURE = "pharmacy.counter"
# New work stops with the feature. Finishing, refunding and disposal do not.
STARTS = ("settings", "add-items", "order", "receive", "sell")
RIGHT = {
    "settings": "settings",
    "decide": "approve",
    "approve-till": "approve",
    "pay": "pay",
}
CHANGES = {
    **counter.ACTIONS,
    **buying.ACTIONS,
    "approve-till": counter.approve_till,
}
# Actions that name a patient are written to that patient's access history.
PATIENT = ("prescriptions", "skip")


def desk(tx, actor, plan, site, now, held):
    """Everything the pharmacy page needs when it opens."""
    sh = tx.get("shop-" + site)
    result = dict(
        settings={k: v for k, v in (sh or {}).items() if k != "numbers"},
        ready=bool(sh),
        rights=sorted(held),
        enabled=policy.enabled(tx.get("live", {}), FEATURE, now, site),
        today=str(now.date()),
        till=None,
        waiting=[],
        differences=[],
    )
    if not sh:
        return result
    if "counter" in held:
        result["till"] = counter.till(tx, site, actor)
        result["waiting"] = counter.queue(tx, site, now, {})["items"]
    if "approve" in held:
        result["differences"] = counter.differences(tx, site)
    return result


def look(tx, actor, plan, site, now, held, action, d):
    if action == "desk":
        return desk(tx, actor, plan, site, now, held)
    sh = shop.opened(tx, site)
    if action == "shelves":
        return {"items": shop.shelves(tx, site, sh)}
    if action == "trace":
        return stock.trace(tx, site, sh, d)
    if action == "medicines":
        shop.permit(held, "counter")
        return {
            "items": [
                {
                    k: x.get(k, "")
                    for k in ("id", "name", "ingredient", "strength", "form")
                }
                for x in catalogue(tx)["medicines"]
                if x["active"]
            ]
        }
    if action in ("search", "prescriptions"):
        shop.permit(held, "counter")
        return (
            counter.search(tx, d)
            if action == "search"
            else counter.prescriptions(tx, site, now, d)
        )
    if action == "queue":
        return counter.queue(tx, site, now, d)
    if action == "sales":
        page = d.get("page", -1)
        check(type(page) is int, "Refresh this list.", 422)
        return listing(tx, "shop-sales-" + site, page)
    if action == "sale":
        return counter.sale(tx, site, d)
    if action == "month":
        month = books.valid(d.get("month"), now)
        return dict(books.totals(tx, site, month), month=month)
    if action == "h1":
        return books.register(tx, site, now, d)
    check(
        action in ("buying", "orders", "order", "receipts", "receipt", "supplier"),
        "Unsupported action.",
        422,
    )
    return buying.read(tx, actor, site, now, action, d)


def act(tx, actor, plan, site, now, action, d):
    if action == "settings":
        return shop.configure(tx, plan, site, now, d)
    sh = shop.opened(tx, site)
    if action in ("add-items", "amend"):
        if action == "add-items":
            shop.add(tx, site, sh, d.get("items"))
        else:
            shop.amend(tx, site, sh, d)
        return {}
    if action in stock.ACTIONS:
        stock.ACTIONS[action](tx, actor, site, sh, now, d)
        return {}
    return CHANGES[action](tx, actor, site, sh, now, d)


def mount(router, run, mutation):
    @router.post("/pharmacy/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            d = cmd.data
            if cmd.action == "home":
                places = shop.places(tx, actor, plan, now)
                # A pharmacist may still have ward orders to work on.
                check(
                    places or actor["role"] == shop.PHARMACIST,
                    "Pharmacy access required.",
                    403,
                )
                return dict(staff=actor, sites=places)
            site = ref(d.get("facility"))
            held = shop.rights(tx, actor, plan, site, now)
            result = look(tx, actor, plan, site, now, held, cmd.action, d)
            pid = ""
            if cmd.action in PATIENT:
                pid = d["patient"]
            elif cmd.action == "sale":
                pid = result["patient"]
            if cmd.action not in ("desk", "shelves", "medicines"):
                audit(
                    tx,
                    actor,
                    "pharmacy-" + cmd.action,
                    pid,
                    now,
                    result.get("id", site) if cmd.action == "sale" else site,
                )
            return result

        return run(request, invoke)

    @router.post("/pharmacy")
    def change(request: Request, cmd: mutation):
        def allowed(tx, actor, plan, now):
            known = ("settings", "add-items", "amend", *stock.ACTIONS, *CHANGES)
            check(cmd.action in known, "Unsupported action.", 422)
            site = ref(cmd.data.get("facility"))
            held = shop.rights(tx, actor, plan, site, now)
            if cmd.action in ("supplier", "close-order"):
                check(held & {"counter", "approve"}, "Pharmacy access required.", 403)
            else:
                shop.permit(held, RIGHT.get(cmd.action, "counter"))
            return site

        def invoke(tx, actor, plan, now):
            site = allowed(tx, actor, plan, now)
            result = act(tx, actor, plan, site, now, cmd.action, cmd.data)
            result["items"] = list(getattr(tx, "shelved", {}).values())
            pid = result.pop("patient", "")
            if cmd.action in PATIENT:
                pid = cmd.data["patient"]
            audit(tx, actor, "pharmacy-" + cmd.action, pid, now, result.get("id", site))
            return result

        def guard(tx, command, plan, now):
            if command.action in STARTS:
                site = ref(command.data.get("facility"))
                policy.ensure(tx.get("live", {}), FEATURE, now, site)

        return run(request, invoke, cmd, recheck=allowed, guard=guard)
