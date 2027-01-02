"""Duties, leave and attendance around today, for the local demo only."""

from datetime import date, timedelta

from backend.clinical.records import Batch
from backend.demo_outpatient import CODE
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import scope
from backend.rota import attendance, board, leave, rules, setup, weeks
from backend.scheduling.queue import today

NURSES = ("Joseph Example", "Rekha Example", "Sunita Example")
CLEANERS = ("Asha Example", "Imran Example", "Lata Example")


def plan_roster(get, put, now=None):
    """This week is published. Next week is ready for the lead to look at."""
    tx = Batch(get)
    plan = tx.get(DIRECTORY_KEY)
    site = plan["primary"] if plan else ""
    staff = [x for x in tx.get("org-staff", {}).values() if x["enabled"]]
    manager = next((x for x in staff if x.get("directoryScope") == "*"), None)
    if not (site and manager) or tx.get(setup.book_key(site)):
        return
    now = now or today()
    first = rules.monday(now.date())
    monday = now.replace(
        year=first.year, month=first.month, day=first.day, hour=0, minute=5
    )
    actor = {k: manager[k] for k in ("id", "name", "role")}
    held = {"see", "lead", "manage"}

    def change(action, **d):
        book = tx.get(setup.book_key(site)) or setup.blank()
        d["version"] = book["version"]
        setup.change(tx, actor, plan, site, monday, action, d)
        return tx.get(setup.book_key(site))

    change("start", starter="Three shifts", everyone=True)
    change(
        "shift", name="Day", code="D", starts="09:00", ends="18:00", rest=60, call=False
    )
    book = change(
        "shift",
        name="On call at night",
        code="C",
        starts="20:00",
        ends="08:00",
        rest=0,
        call=True,
    )
    shift = {x["name"]: x["id"] for x in book["shifts"].values()}
    team = {x["name"]: x["id"] for x in book["teams"].values()}
    kind = {x["name"]: x["id"] for x in book["kinds"].values()}
    for name, days in (("Casual leave", 12), ("Sick leave", 12)):
        change("kind", id=kind[name], name=name, days=days, paid=True)
    year = first.year
    for when, name in (
        (date(year, 1, 26), "Republic Day"),
        (date(year, 8, 15), "Independence Day"),
        (date(year, 10, 2), "Gandhi Jayanti"),
    ):
        if abs((when - first).days) <= 300:
            change("holiday", date=str(when), name=name)
    if "Nursing" in team:
        change("add", team=team["Nursing"], names=list(NURSES), post="Nurse")
        need = {shift[x]: 1 for x in ("Morning", "Evening", "Night")}
        change("team", id=team["Nursing"], name="Nursing", need=need, needOff=need)
    if "Housekeeping" in team:
        names, post = list(CLEANERS), "Cleaning staff"
        change("add", team=team["Housekeeping"], names=names, post=post)
    book = tx.get(setup.book_key(site))
    for i, x in enumerate(setup.people(tx, book)):
        if x["team"] == team.get("Nursing"):
            continue
        early = x["team"] == team.get("Housekeeping")
        usual = ("Morning", "Evening")[i % 2] if early else "Day"
        change(
            "person",
            **{k: x[k] for k in ("id", "name", "team", "post", "code", "phone")},
            usual=shift[usual],
            off=[i % 6] if early else [6],
        )
    nurses = [
        x
        for x in setup.people(tx, tx.get(setup.book_key(site)), team.get("Nursing"))
        if x["login"]
    ]
    if nurses:
        through = str(now.date() + timedelta(days=3650))
        change("lead", member=nurses[0]["id"], through=through, teams=[team["Nursing"]])
    book = tx.get(setup.book_key(site))

    plan_weeks(tx, actor, plan, site, book, monday)
    # One colleague is away today, and another asks for a day next week.
    other = [x for x in setup.people(tx, book) if not x["login"]]
    if other:
        row = {
            "person": other[0]["id"],
            "leave": kind["Sick leave"],
            "from": str(now.date()),
            "through": str(now.date()),
        }
        leave.ask(tx, actor, plan, site, book, now, None, held, row)
    if len(nurses) > 1:
        me = {k: nurses[1][k] for k in ("id", "name")} | dict(role="Nurse")
        when = str(first + timedelta(days=9))
        row = {
            "leave": kind["Casual leave"],
            "from": when,
            "through": when,
            "note": "Family function",
        }
        leave.ask(tx, me, plan, site, book, now, set(), {"see"}, row)
    for n in range((now.date() - first).days):
        day = str(first + timedelta(days=n))
        for group in team.values():
            duties, _ = attendance.planned(tx, site, [day])
            if any(
                x["team"] == group and rules.parts(x["cell"])
                for x in duties[day].values()
            ):
                try:
                    attendance.mark_all(
                        tx,
                        actor,
                        plan,
                        site,
                        book,
                        now,
                        None,
                        held,
                        dict(date=day, team=group),
                    )
                except Exception as error:  # A night shift may still be running.
                    if getattr(error, "status_code", 0) != 409:
                        raise
    board.save(tx, site, weeks.asks(tx, site), now)
    tx.flush(put)


def plan_weeks(tx, actor, plan, site, book, now):
    """Publish this week where nothing is published, and prepare the next one."""
    first = rules.monday(now.date())
    done = 0

    def week(action, day, group, **d):
        record = weeks.load(tx, site, str(day))
        d.update(week=str(day), team=group, version=record["version"])
        weeks.ACTIONS[action](tx, actor, plan, site, book, now, None, d)

    for day in (first, first + timedelta(days=7)):
        for group in book["teams"].values():
            people = setup.people(tx, book, group["id"])
            record = weeks.load(tx, site, str(day))
            live = weeks.published(record)
            usual = any(x["usual"] or x["off"] for x in people)
            if not group["active"] or group["id"] in record["live"]:
                continue
            if not any(any(weeks.working(record, live, x["id"])) for x in people):
                if not (usual or group["need"] or group["needOff"]):
                    continue
                week("fill", day, group["id"], mode="usual" if usual else "needed")
            if day == first:
                week("publish", day, group["id"])
                done += 1
    return done


def renew_roster(tx, now):
    """For a sample clinic that is shown again weeks later."""
    plan = tx.get(DIRECTORY_KEY)
    site = plan["primary"] if plan else ""
    book = tx.get(setup.book_key(site)) if site else None
    staff = tx.get("org-staff", {}).values()
    manager = next(
        (x for x in staff if x["enabled"] and x.get("directoryScope") == "*"), None
    )
    if not (book and manager):
        return 0
    actor = {k: manager[k] for k in ("id", "name", "role")}
    return plan_weeks(tx, actor, plan, site, book, now)


def seed_roster(root):
    if not isinstance(root, LocalStore):
        raise RuntimeError("The demo roster is for the local demo only.")
    scope(root, CODE).run(plan_roster)
