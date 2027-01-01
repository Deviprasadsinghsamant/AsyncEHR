"""One generic reminder per recipient/day. The live worklist remains authoritative."""

from backend.actions.routing import Routing, tasks
from backend.auth.jobs import places
from backend.facilities.directory import DIRECTORY_KEY
from backend.operations.common import VERIFY


def recipients(tx, instant):
    plan = tx.get(DIRECTORY_KEY, {})
    if not plan.get("outpatientV2"):
        return set()
    router = Routing(tx, plan, instant)
    result = set()
    for row in tasks(tx):
        site, _, active, owner, offer = router.status(row)
        if offer:
            result.add(offer["to"])
        if row["due"] > router.day:
            continue
        if not owner:
            result.update(active)
        else:
            result.add(owner)
        if row["due"] < router.day or not active:
            result.update(
                k
                for k, x in router.people.items()
                if x["role"] == "Reception"
                or x.get("directoryScope") in ("*", site)
                or places(x, "Reception", router.day)
            )
    # Rotate due pages instead of reading every clinic order or every site every tick.
    sites = sorted(
        s
        for s, c in plan.get("operations", {}).items()
        if c.get("enabled") and s in router.sites
    )
    if not sites:
        return result
    tick = int(instant.timestamp()) // 300
    site = sites[tick % len(sites)]
    key = "orders-" + site
    pages = sorted(
        (d, n)
        for n, d in tx.get(key, {}).get("deadlines", {}).items()
        if d and d <= instant.isoformat()
    )
    if not pages:
        return result
    _, page = pages[(tick // len(sites)) % len(pages)]
    team = router.team(site, "Refill")
    grants = plan["operations"][site].get("grants", {})
    verifiers = {
        uid
        for uid, p in router.people.items()
        if (p["role"] == VERIFY and grants.get(uid, "") >= router.day)
        or {"*", site} & places(p, VERIFY, router.day)
    }
    for row in tx.get(key + "-" + page, {}).values():
        review = row["review"] in ("Pending", "Acknowledged", "Awaiting verification")
        if (
            (
                review
                and (row.get("reviewDue") or row.get("updated", ""))
                <= instant.isoformat()
            )
            or (row.get("uploadDue") and row["uploadDue"] <= instant.isoformat())
            or (row.get("partnerDue") and row["partnerDue"] < router.day)
            or (row.get("chase") and row["chase"] < router.day)
            or (row["urgent"] and not row.get("contact"))
        ):
            result.update(verifiers)
            owner = (
                row["cover"]
                if row.get("cover") in team and row.get("through", "") >= router.day
                else row["requester"]
            )
            if owner in team:
                result.add(owner)
    return result
