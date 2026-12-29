"""Separate simulated specialist episodes linked to existing stays."""

from backend.clinical.records import as_date, check, uid
from backend.expansion.acute import future
from backend.expansion.common import (
    field,
    guard,
    identify,
    lock,
    option,
    require,
    stay,
    unique,
)


def inpatient(tx, c, a, d, u, now):
    r = stay(tx, c, u, now)
    kind = c["module"]
    if a == "create":
        guard(tx, r, c)
        lock(tx, kind + "-" + r["stay"], c)
        c.update(
            title=field(d, "reason", 120),
            status="Monitoring",
            plan=field(d, "plan"),
            due=future(d, now),
            ward=r["ward"],
        )
        if kind == "icu":
            c["station"] = option(d, "station", ("ICU 1", "ICU 2"))
            lock(tx, c["station"], c)
        else:
            c["episode"] = field(d, "episode")
    elif a == "review":
        c.update(
            review=field(d, "review"), due=future(d, now), reviewed=now.isoformat()
        )
    elif a == "delivery":
        identify(c, d)
        c.update(
            status="Postnatal",
            delivery=field(d, "delivery"),
            delivered=now.isoformat(),
            newborns=[],
        )
    elif a == "newborn":
        identify(c, d)
        band = field(d, "band", 40)
        unique(tx, "band", band, c["id"])
        check(len(c["newborns"]) < 10, "Reconcile existing identifiers.")
        c["newborns"].append(
            dict(id=uid(), band=band, record=field(d, "record"), at=now.isoformat())
        )
    elif a == "step-down":
        identify(c, d)
        c.update(status="Handover", handoff=field(d, "handoff"))
    else:
        c.update(status="Closed", received=field(d, "received"))
        lock(tx, kind + "-" + r["stay"], c, True)
        if kind == "icu":
            lock(tx, c["station"], c, True)
        guard(tx, r, c, True)


def blood(tx, c, a, d, u, now):
    if a == "create":
        unit = field(d, "unit", 60)
        unique(tx, "blood", unit, c["id"])
        expiry = as_date(d.get("expiry"))
        check(expiry >= now.date(), "Expired unit.")
        c.update(
            title=unit,
            component=field(d, "component", 60),
            expiry=str(expiry),
            status="Quarantine",
            collector=u["id"],
        )
        return
    if a == "discard":
        c.update(status="Discarded", reason=field(d, "reason"))
        return
    if a == "cancel":
        guard(tx, stay(tx, c, u, now), c, True)
        c.update(status="Quarantine", reason=field(d, "reason"))
        for k in (
            "patient",
            "label",
            "stay",
            "ward",
            "order",
            "issued",
            "issuedBy",
            "requestedBy",
            "compatibility",
            "checkedBy",
        ):
            c.pop(k, None)
        return
    if a != "complete":
        check(c["expiry"] >= str(now.date()), "Expired unit. Quarantine and discard.")
    if a == "clear":
        require(u["id"] != c["collector"])
        c.update(
            status="Available", screening=field(d, "screening"), verifiedBy=u["id"]
        )
    elif a == "reserve":
        from backend.expansion.common import patient

        p = patient(tx, d)
        c.update(
            patient=p["id"],
            label=p["name"],
            requestedBy=u["id"],
            order=field(d, "order"),
        )
        r = stay(tx, c, u, now)
        guard(tx, r, c)
        c.update(status="Reserved", ward=r["ward"])
    elif a == "match":
        identify(c, d)
        require(u["id"] != c["requestedBy"])
        c.update(
            status="Matched", compatibility=field(d, "compatibility"), checkedBy=u["id"]
        )
    elif a == "issue":
        identify(c, d)
        require(u["id"] != c["checkedBy"])
        check(field(d, "unit", 60) == c["title"], "Check the unit identifier.")
        c.update(status="Issued", issued=now.isoformat(), issuedBy=u["id"])
    elif a == "receive":
        identify(c, d)
        stay(tx, c, u, now)
        check(field(d, "unit", 60) == c["title"], "Check the unit identifier.")
        c.update(status="At bedside", verification=field(d, "verification"))
    else:
        identify(c, d)
        guard(tx, stay(tx, c, u, now), c, True)
        c.update(
            status="Closed",
            trace=field(d, "trace"),
            outcome=option(
                d,
                "outcome",
                (
                    "Completed",
                    "Returned to quarantine",
                    "Discarded",
                    "Reaction reported",
                ),
            ),
        )
