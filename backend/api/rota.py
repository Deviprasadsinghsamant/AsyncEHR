"""Duty rosters, leave, swaps and attendance for one facility."""

from fastapi import Request

from backend.clinical.records import check, ref
from backend.clinical.service import audit
from backend.features import policy
from backend.rota import attendance, board, leave, report, setup, weeks
from backend.safety.register import names

FEATURE = "facility.roster"
ASKS = {**leave.ACTIONS, **board.ACTIONS, **attendance.ACTIONS}
# Answers, corrections and sign-outs continue when the feature is off.
STARTS = (
    *setup.ACTIONS,
    *weeks.ACTIONS,
    "leave-ask",
    "leave-credit",
    "swap-ask",
    "cover-open",
    "cover-offer",
    "sign-in",
)
LED = (
    *weeks.ACTIONS,
    "leave-decide",
    "leave-credit",
    "swap-decide",
    "cover-open",
    "cover-give",
    "cover-close",
    "mark",
    "mark-all",
)


def home(tx, actor, plan, now):
    """Facilities where this person works or leads come first."""
    sites = names(plan)
    tx.prefetch([setup.book_key(k) for k in sites])

    def first(k):
        book = tx.get(setup.book_key(k)) or setup.blank()
        held, _ = setup.rights(actor, plan, k, now, book)
        listed = book["people"].get(actor["id"], {}).get("active", False)
        return not listed, "lead" not in held, sites[k].casefold(), k

    return dict(staff=actor, sites={k: sites[k] for k in sorted(sites, key=first)})


def look(tx, actor, plan, site, now, held, mine, action, d):
    book = tx.get(setup.book_key(site))
    if action == "desk":
        me = (book or setup.blank())["people"].get(actor["id"], {})
        return dict(
            ready=bool(book),
            rights=sorted(held),
            enabled=policy.enabled(tx.get("live", {}), FEATURE, now, site),
            today=str(now.date()),
            listed=me.get("active", False),
            waiting=sum(
                "lead" in held
                and setup.leads(mine, x["team"])
                and (x["kind"] != "swap" or x["accepted"])
                and (x["kind"] == "leave" or x["date"] >= str(now.date()))
                for x in weeks.asks(tx, site)["open"].values()
            )
            if book
            else 0,
        )
    if action == "settings":
        setup.permit(held, "manage")
        return setup.view(tx, book, plan, site, now)
    book = setup.opened(tx, site)
    if action == "week":
        return weeks.view(tx, actor, plan, site, book, now, held, mine, d)
    if action == "now":
        return weeks.on_now(tx, plan, site, book, now)
    if action == "mine":
        return report.mine(tx, actor, plan, site, book, now, d)
    if action == "leave":
        return leave.view(tx, actor, site, book, now, mine, held, d)
    setup.permit(held, "lead")
    if action == "requests":
        return report.requests(tx, site, book, now, mine)
    if action == "weigh":
        return board.weigh(tx, actor, plan, site, book, now, mine, held, d)
    if action == "day":
        return attendance.view(tx, actor, site, book, now, mine, held, d)
    check(action == "month", "Unsupported action.", 422)
    return report.month(tx, site, book, now, mine, d)


def mount(router, run, mutation):
    @router.post("/roster/read")
    def query(request: Request, cmd: mutation):
        def invoke(tx, actor, plan, now):
            if cmd.action == "home":
                return home(tx, actor, plan, now)
            site = ref(cmd.data.get("facility"))
            held, mine = setup.rights(
                actor, plan, site, now, tx.get(setup.book_key(site))
            )
            return look(tx, actor, plan, site, now, held, mine, cmd.action, cmd.data)

        return run(request, invoke)

    @router.post("/roster")
    def change(request: Request, cmd: mutation):
        action, d = cmd.action, cmd.data

        def allowed(tx, actor, plan, now):
            check(
                action in setup.ACTIONS or action in weeks.ACTIONS or action in ASKS,
                "Unsupported action.",
                422,
            )
            site = ref(d.get("facility"))
            held, mine = setup.rights(
                actor, plan, site, now, tx.get(setup.book_key(site))
            )
            if action in setup.ACTIONS:
                setup.permit(held, "manage")
            elif action in LED:
                setup.permit(held, "lead")
            return site, held, mine

        def invoke(tx, actor, plan, now):
            site, held, mine = allowed(tx, actor, plan, now)
            if action in setup.ACTIONS:
                result = setup.change(tx, actor, plan, site, now, action, d)
            else:
                book = setup.opened(tx, site)
                if action in weeks.ACTIONS:
                    fn = weeks.ACTIONS[action]
                    result = fn(tx, actor, plan, site, book, now, mine, d)
                else:
                    fn = ASKS[action]
                    result = fn(tx, actor, plan, site, book, now, mine, held, d)
            audit(tx, actor, "roster-" + action, "", now, site)
            return result or {}

        def guard(tx, command, plan, now):
            if action in STARTS:
                policy.ensure(tx.get("live", {}), FEATURE, now, ref(d.get("facility")))

        return run(request, invoke, cmd, recheck=allowed, guard=guard)
