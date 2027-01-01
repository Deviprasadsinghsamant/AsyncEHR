"""Implant register: what was put in, for whom, and whom to call after a recall.

The chart keeps a short copy, so scan warnings and the patient's card need no
extra reads. The register keeps the full history of each entry.
"""

from backend.auth.permissions import CLINICIANS
from backend.auth.staff import digest
from backend.clinical.records import (
    as_date,
    check,
    integer,
    record_key,
    ref,
    require,
    string,
    uid,
)
from backend.operations.common import listing, publish
from backend.safety import register

# The first is the starting choice, so an unread packet still warns before an MRI.
MRI = ("Not known", "MR safe", "MR conditional", "MR unsafe")
SIDES = ("Not applicable", "Left", "Right", "Both sides")
IN, OUT, WRONG = "In place", "Removed", "Entered by mistake"
CARD = (
    "id",
    "product",
    "maker",
    "model",
    "lot",
    "serial",
    "expiry",
    "body",
    "side",
    "date",
    "surgeon",
    "place",
    "mri",
    "status",
    "removed",
)
# What a maker's recall notice may name.
RECALL = ("lot", "serial", "model", "product")
MAX_PER_CHART = 40


def enter(actor, plan, site, change=False):
    """Doctors, nurses and managers. A nurse records but does not search patients."""
    check(site in register.names(plan), "Facility unavailable.", 403)
    allowed = actor["role"] in CLINICIANS or (
        actor["role"] == "Nurse" if change else site in register.managed(actor, plan)
    )
    check(allowed, "You do not have access to this list.", 403)


def patient(tx, actor, site, now, d):
    if d.get("stay"):
        r = tx.get("admission-" + ref(d["stay"]))
        check(
            r
            and r["status"] == "Admitted"
            and actor["id"] in (r["doctor"], r["nurse"]),
            "Only the patient's ward doctor or nurse can add this.",
            403,
        )
        return tx.get(record_key(r["patient"]))
    p = register.chart(tx, actor, site, now, d)
    require(p, "Choose the chart.")
    return p


def fields(d, now):
    date, expiry = as_date(d.get("date")), d.get("expiry") or ""
    require(date <= now.date(), "Use the date it was put in.")
    if expiry:
        expiry = str(as_date(expiry))
        require(expiry >= str(date), "It had expired on that date. Check both dates.")
    require(
        d.get("mri") in MRI and d.get("side") in SIDES,
        "Choose the side and the MRI safety.",
    )
    row = dict(
        product=string(d.get("product"), 120),
        maker=string(d.get("maker"), 120),
        model=string(d.get("model", ""), 80, True),
        lot=string(d.get("lot", ""), 60, True),
        serial=string(d.get("serial", ""), 60, True),
        expiry=expiry,
        body=string(d.get("body"), 120),
        side=d["side"],
        date=str(date),
        surgeon=string(d.get("surgeon"), 120),
        mri=d["mri"],
        note=string(d.get("note", ""), 500, True),
    )
    require(row["lot"] or row["serial"], "Enter the lot or the serial number.")
    return row


def plain(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def address(site, maker, by, value):
    return f"implant-find-{site}-{digest(plain(maker) + '|' + by + '|' + plain(value))[:24]}"


def summary(c):
    return {
        k: c[k]
        for k in (
            "id",
            "number",
            "label",
            "suffix",
            "product",
            "maker",
            "lot",
            "serial",
            "date",
            "status",
            "told",
        )
    }


def save(tx, c, p, by, action, now, note=""):
    c["revision"] += 1
    c["updated"] = now.isoformat()
    c["events"].append(dict(action=action, by=by, at=c["updated"], note=note))
    check(len(c["events"]) <= 60, "This entry has too many changes.")
    publish(tx, "implants-" + c["facility"], c, summary(c))
    wanted = {
        address(c["facility"], c["maker"], k, c[k]) for k in RECALL if plain(c[k])
    }
    for key in {*c["find"], *wanted}:
        slot = c["find"].setdefault(key, {"id": c["id"]})
        # A corrected lot stays in the old list only as an empty line.
        row = summary(c) if key in wanted else dict(id=c["id"], status="Moved")
        publish(tx, key, slot, row)
    tx.put("implant-" + c["id"], c)
    known = p.setdefault("implants", {})
    if c["status"] == WRONG:
        known.pop(c["id"], None)
    else:
        known[c["id"]] = {k: c[k] for k in CARD}
    tx.put(record_key(p["id"]), p)


def add(tx, actor, plan, site, now, d):
    p = patient(tx, actor, site, now, d)
    row = fields(d, now)
    known = p.get("implants", {})
    check(len(known) < MAX_PER_CHART, "This chart has the most entries allowed.")
    check(
        not row["serial"]
        or not any(
            plain(x["serial"]) == plain(row["serial"])
            and plain(x["maker"]) == plain(row["maker"])
            for x in known.values()
        ),
        "This serial number is already on the chart.",
    )
    key = uid()
    c = dict(
        row,
        id=key,
        number="IM-" + key[:6].upper(),
        facility=site,
        place=register.names(plan)[site],
        patient=p["id"],
        label=p["name"],
        suffix=p["id"][-6:].upper(),
        status=IN,
        removed="",
        told="",
        at=now.isoformat(),
        by=actor["name"],
        revision=0,
        events=[],
        find={},
    )
    save(tx, c, p, actor["name"], "Added", now)
    return c


def available(c, actor):
    if c["status"] == WRONG:
        return []
    actions = ["told"]
    if actor["role"] in CLINICIANS:
        actions = ["correct", *(["removed"] if c["status"] == IN else []), "told"]
        actions.append("mistake")
    return actions


def opened(tx, site, key):
    c = tx.get("implant-" + ref(key))
    check(c and c["facility"] == site, "Entry unavailable.", 404)
    return c


def change(tx, actor, site, now, action, d):
    c = opened(tx, site, d.get("id"))
    check(c["revision"] == d.get("revision"), "This entry changed. Open it again.")
    check(action in available(c, actor), "This step is not available now.")
    p = tx.get(record_key(c["patient"]))
    if action == "correct":
        note = string(d.get("reason"), 300)
        row = fields(d, now)
        before = [k for k, v in row.items() if c[k] != v]
        require(before, "Nothing was changed.")
        check(
            not c["removed"] or row["date"] <= c["removed"],
            "It was removed before that date.",
        )
        # Keep the old wording. A recall may ask what the record said earlier.
        old = "; ".join(f"{k}: {c[k] or 'empty'}" for k in before)
        note = f"{note} · Earlier {old}"
        c.update(row)
    elif action == "removed":
        on = as_date(d.get("on"))
        require(
            c["date"] <= str(on) <= str(now.date()),
            "Check the date it was removed.",
        )
        c.update(status=OUT, removed=str(on))
        note = f"{on} · " + string(d.get("reason"), 300)
    elif action == "mistake":
        note = string(d.get("reason"), 300)
        c["status"] = WRONG
    else:
        note = string(d.get("reason"), 500)
        c["told"] = str(now.date())
    save(tx, c, p, actor["name"], action, now, note)
    return c


def read(tx, actor, site, action, d):
    if action == "detail":
        c = opened(tx, site, d.get("id"))
        return {k: v for k, v in c.items() if k not in ("page", "find")} | dict(
            actions=available(c, actor)
        )
    page = integer(d.get("page", -1), 100000, -1)
    if action == "list":
        return listing(tx, "implants-" + site, page)
    require(action == "recall" and d.get("by") in RECALL, "Unsupported action.")
    maker, value = string(d.get("maker"), 120), string(d.get("value"), 120)
    require(plain(maker) and plain(value), "Enter the maker and the number.")
    result = listing(tx, address(site, maker, d["by"], value), page)
    rows = [x for x in result["items"] if x["status"] in (IN, OUT)]
    # The phone number may have changed since, so take it from the chart.
    tx.prefetch(["implant-" + x["id"] for x in rows])
    charts = [record_key(tx.get("implant-" + x["id"])["patient"]) for x in rows]
    tx.prefetch(charts)
    rows = [dict(x, phone=tx.get(k).get("phone", "")) for x, k in zip(rows, charts)]
    return dict(result, items=rows)


def carried(p):
    """Implants on a chart, newest first."""
    return sorted(p.get("implants", {}).values(), key=lambda x: x["date"], reverse=True)


def caution(p):
    """The reason to check before an MRI, or nothing."""
    rows = [x for x in carried(p) if x["status"] == IN and x["mri"] != "MR safe"]
    names = [f"{x['product']} ({x['mri']})" for x in rows]
    more = f" and {len(names) - 3} more" if len(names) > 3 else ""
    return "On record: " + ", ".join(names[:3]) + more if names else ""


def brief(p):
    """One line for a letter to another hospital."""
    return "; ".join(
        ", ".join(
            filter(
                None,
                [
                    x["product"],
                    x["maker"],
                    x["body"],
                    x["side"] if x["side"] != SIDES[0] else "",
                    x["date"],
                    x["mri"],
                ],
            )
        )
        for x in carried(p)
        if x["status"] == IN
    )
