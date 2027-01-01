"""Cleaning, linen and medical waste for one facility."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.features import policy
from backend.housekeeping import linen, places, report, rounds, waste
from backend.safety.register import names

FEATURE = "facility.housekeeping"
# Recording finished work, corrections and hand-overs continue when the feature is off.
STARTS = (*places.ACTIONS, "ask", "extra", "task", "linen-item", "linen-place")
SETUP = tuple(places.ACTIONS)
LEADS = (
    "check",
    "task",
    "linen-item",
    "linen-place",
    "linen-buy",
    "linen-lost",
    "linen-discard",
    "linen-count",
    "waste-correct",
)
# These also need to know who asked or recorded.
OWN = {"cancel": rounds.cancel, "undo": rounds.undo}
WORK = {**rounds.ACTIONS, **linen.ACTIONS, **waste.ACTIONS, **OWN, "bed": None}


def home(tx, actor, plan, now):
    """Every staff member may open the page, because anyone may ask for cleaning."""
    sites = names(plan)

    def first(k):
        # Places where this person works come before the others.
        held = places.rights(actor, plan, k, now, tx.get("house-" + k))
        return "work" not in held, sites[k].casefold(), k

    return dict(staff=actor, sites={k: sites[k] for k in sorted(sites, key=first)})


def look(tx, actor, plan, site, now, held, action, d, wards):
    house = tx.get("house-" + site)
    if action == "desk":
        return dict(
            ready=bool(house),
            rights=sorted(held),
            enabled=policy.enabled(tx.get("live", {}), FEATURE, now, site),
            today=str(now.date()),
            kinds=rounds.KINDS,
            urgent=rounds.URGENT,
            risks=places.RISKS,
            areas=[
                {k: x[k] for k in ("id", "name")}
                for x in places.ordered((house or places.blank())["areas"])
            ],
            workers=[
                {k: x[k] for k in ("id", "name")}
                for x in places.ordered((house or places.blank())["workers"])
            ]
            if "work" in held
            else [],
        )
    if action == "settings":
        places.permit(held, "manage")
        return places.view(tx, house, now)
    house = places.opened(tx, site)
    if action == "today":
        # Isolation is marked on beds, so only people who clean them see the list.
        wards = wards and "work" in held
        return rounds.today(tx, actor, plan, site, house, now, d, wards)
    if action == "history":
        return rounds.history(tx, site, d)
    places.permit(held, "work")
    if action == "linen":
        return linen.view(tx, site, house, now)
    if action == "linen-history":
        return linen.history(tx, site, d)
    if action == "waste":
        return waste.view(tx, site, house, now, d)
    places.permit(held, "lead")
    if action == "month":
        return report.month(tx, site, house, now, d)
    check(action == "waste-year", "Unsupported action.", 422)
    return waste.year(tx, site, now, d)


def mount(router, run, mutation, wards):
    """The last argument tells whether ward care is open on this server."""

    @router.post("/housekeeping/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            d = cmd.data
            if cmd.action == "home":
                return home(tx, actor, plan, now)
            site = ref(d.get("facility"))
            house = tx.get("house-" + site)
            held = places.rights(actor, plan, site, now, house)
            return look(tx, actor, plan, site, now, held, cmd.action, d, wards())

        return run(request, invoke)

    @router.post("/housekeeping")
    def change(request: Request, cmd: mutation):
        def allowed(tx, actor, plan, now):
            check(cmd.action in SETUP or cmd.action in WORK, "Unsupported action.", 422)
            site = ref(cmd.data.get("facility"))
            held = places.rights(actor, plan, site, now, tx.get("house-" + site))
            if cmd.action in SETUP:
                places.permit(held, "manage")
            elif cmd.action in LEADS:
                places.permit(held, "lead")
            elif cmd.action not in ("ask", "cancel"):
                places.permit(held, "work")
            return site, held

        def invoke(tx, actor, plan, now):
            site, held = allowed(tx, actor, plan, now)
            d, action = cmd.data, cmd.action
            if action in SETUP:
                result = places.change(tx, actor, site, now, action, d)
            else:
                house = places.opened(tx, site)
                if action == "bed":
                    check(wards(), "Ward unavailable.", 404)
                    result = rounds.bed(tx, actor, plan, site, house, now, d)
                elif action in OWN:
                    result = OWN[action](tx, actor, site, house, now, d, held)
                else:
                    result = WORK[action](tx, actor, site, house, now, d) or {}
            audit(tx, actor, "housekeeping-" + action, "", now, site)
            return result

        def guard(tx, command, plan, now):
            if command.action in STARTS:
                site = ref(command.data.get("facility"))
                policy.ensure(tx.get("live", {}), FEATURE, now, site)

        return run(request, invoke, cmd, recheck=allowed, guard=guard)
