"""One month of cleaning, requests and linen, and what needs attention today."""

from calendar import monthrange

from backend.auth.permissions import HOUSEKEEPING
from backend.facilities import crew
from backend.housekeeping import linen, places, rounds, waste
from backend.safety.register import names


def month(tx, site, house, now, d):
    chosen = waste.month_of(d.get("month"), now)
    today = str(now.date())
    last = (
        now.day
        if chosen == today[:7]
        else monthrange(int(chosen[:4]), int(chosen[5:]))[1]
    )
    days = [f"{chosen}-{n:02}" for n in range(1, last + 1)]
    tx.prefetch([rounds.day_key(site, x) for x in days])
    rows, regular = [], []
    for area in places.ordered(house["areas"], True):
        row = dict(
            id=area["id"],
            name=area["name"],
            risk=area["risk"],
            planned=0,
            done=0,
            late=0,
            checked=0,
            again=0,
        )
        for day in days:
            book = tx.get(rounds.day_key(site, day), {})
            done = book.get("rounds", {}).get(area["id"], {})
            for slot in places.planned(area, day):
                entry = done.get(slot)
                # A round that can still be done on time is not missed.
                if not entry and rounds.passed(day, slot, now) <= rounds.LATE:
                    continue
                row["planned"] += 1
                if entry:
                    row["done"] += 1
                    row["late"] += entry["late"]
                    row["checked"] += bool(entry.get("check"))
                    row["again"] += (
                        bool(entry.get("check")) and not entry["check"]["ok"]
                    )
        if row["planned"]:
            rows.append(row)
    for day in days:
        for x in tx.get(rounds.day_key(site, day), {}).get("tasks", {}).values():
            regular.append(dict(x, day=day))
    book = tx.get(f"house-tally-{site}-{chosen}")
    return dict(
        month=chosen,
        rows=rows,
        regular=sorted(regular, key=lambda x: (x["at"], x["name"])),
        requests={k: book[k] for k in ("done", "within", "minutes", "extra")}
        if book
        else None,
        linen=linen.changes(tx, site, book) if book else None,
    )


def pending(tx, actor, plan, now, add, locate):
    """Short entries for the list of pending actions. Nothing here names a patient."""
    if actor["role"] not in places.HELPERS and not actor.get("directoryScope"):
        return
    today = str(now.date())
    for site, name in names(plan).items():
        house = tx.get("house-" + site)
        if not house:
            continue
        held = crew.rights(actor, plan, site, now, house)
        if "work" not in held:
            continue
        locate(site, name)
        tx.prefetch(
            [
                rounds.day_key(site, today),
                "house-open-" + site,
                rounds.tasks_key(site),
                waste.open_key(site),
            ]
        )
        book = tx.get(rounds.day_key(site, today), {})
        late = [
            area["name"]
            for area in rounds.day_rows(house, book, today, now, actor)
            for slot in area["slots"]
            if slot["state"] == "Overdue"
        ]
        if late:
            add(
                "housekeeping",
                site,
                "Cleaning rounds are overdue",
                ", ".join(list(dict.fromkeys(late))[:3]),
                HOUSEKEEPING,
                today,
                detail=f"{len(late)} overdue",
                suffix="rounds",
                tab="rounds",
            )
        for x in rounds.jobs(tx, site):
            # Managers step in only when a request has waited too long.
            over = x["due"] < now.isoformat()
            if over or actor["role"] in places.HELPERS[:3]:
                add(
                    "housekeeping",
                    site,
                    "Cleaning request",
                    x["place"],
                    HOUSEKEEPING,
                    x["due"],
                    x["urgent"],
                    x["kind"] + " · " + x["number"],
                    suffix=x["id"],
                    escalated=over,
                    tab="requests",
                )
        for x in tx.get(rounds.tasks_key(site), {}).values():
            if x["active"] and x["next"] <= today:
                add(
                    "housekeeping",
                    site,
                    "Regular job is due",
                    x["name"],
                    HOUSEKEEPING,
                    x["next"],
                    suffix=x["id"],
                )
        bags = [x for x in waste.stored(tx, site, now) if x["soon"]]
        if bags:
            add(
                "housekeeping",
                site,
                "Hand over medical waste",
                f"{sum(x['bags'] for x in bags)} yellow bags",
                HOUSEKEEPING,
                today,
                any(x["late"] for x in bags),
                f"Oldest has been here {bags[0]['hours']} hours",
                suffix="waste",
                tab="waste",
            )
