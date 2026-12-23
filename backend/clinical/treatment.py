"""Versioned clinic templates and independent, dentist-edited patient estimates."""

from datetime import timedelta

from backend.clinical.records import (
    FDI,
    as_date,
    catalogue,
    check,
    clinical_draft,
    find,
    integer,
    issue,
    ref,
    require,
    rows,
    string,
    uid,
)


def structure(tx, data):
    require(isinstance(data, dict), "Invalid treatment plan.")
    sessions = []
    costs = []
    for index, s in enumerate(rows(data.get("sessions"), 30)):
        gap = integer(s.get("gap"), 365, 0)
        require(index > 0 or gap == 0, "First sitting must start on the plan date.")
        sessions.append(dict(label=string(s.get("label"), 60), gap=gap))
    require(sessions, "Add at least one sitting.")
    for line in rows(data.get("lines")):
        code = line.get("id", "")
        if code:
            item = find(catalogue(tx)["procedures"], ref(code))
            check(item["active"], "Procedure retired. Remove or replace it.")
            name = item["name"]
        else:
            name = string(line.get("name"), 100)
        price = integer(line.get("price"), 100000000, 0)
        qty = integer(line.get("qty", 1), 100)
        discount = integer(line.get("discount", 0), price * qty, 0)
        site = integer(line.get("site", 0), 48, 0)
        require(site in FDI or site == 0, "Choose a valid tooth.")
        included = line.get("included", True)
        require(type(included) is bool, "Choose which procedures to include.")
        costs.append(
            dict(
                id=code or "",
                name=name,
                price=price,
                qty=qty,
                site=site,
                discount=discount,
                sitting=integer(line.get("sitting", 1), len(sessions)),
                included=included,
                note=string(line.get("note", ""), 240, True),
                total=price * qty - discount,
            )
        )
    return dict(
        sessions=sessions,
        lines=costs,
        notes=string(data.get("notes", ""), 1200, True),
        terms=string(data.get("terms", ""), 500, True),
    )


def template(tx, catalog, data, actor):
    plans = catalog.setdefault("plans", [])
    if data.get("retire"):
        old = find(plans, ref(data["retire"]))
        check(old["active"], "Already archived.")
        old["active"] = False
        return
    if data.get("replace"):
        previous = find(plans, ref(data["replace"]))
        check(previous["active"], "This template is no longer current.")
        previous["active"] = False
    name = string(data.get("name"), 100)
    check(
        not any(
            row["active"] and row["name"].casefold() == name.casefold() for row in plans
        ),
        "Use a unique template name.",
    )
    # The normal prescription validator resolves catalogue entries and all six directions.
    defaults = clinical_draft(
        tx, {"draft": None}, {"tests": data.get("tests", []), "rx": data.get("rx", [])}
    )
    require(
        len({x["medicine"]["id"] for x in defaults["rx"]}) == len(defaults["rx"]),
        "Remove duplicate medicines.",
    )
    plans.append(
        dict(
            **structure(tx, data),
            name=name,
            id=uid(),
            author=actor["id"],
            active=True,
            revision=catalog["version"] + 1,
            tests=defaults["tests"],
            rx=defaults["rx"],
        )
    )


def patient_copy(tx, p, data):
    require(isinstance(data, dict), "Invalid treatment selection.")
    source = find(catalogue(tx).get("plans", []), ref(data.get("id")))
    prior = (p.get("draft") or {}).get("treatment", {})
    check(
        source["active"] or prior.get("id") == source["id"],
        "Template changed. Refresh before applying it.",
    )
    result = structure(tx, data)
    start = as_date(data.get("start"))
    require(1900 <= start.year < 9900, "Check start date.")
    current = start
    for session in result["sessions"]:
        current += timedelta(days=session["gap"])
        session["target"] = str(current)
    added = data.get("insertedTests", [])
    require(
        isinstance(added, list)
        and len(added) <= 20
        and all(x in source["tests"] for x in added),
        "Check plan investigations.",
    )
    result["insertedTests"] = added
    result.update(
        id=source["id"],
        name=source["name"],
        revision=source["revision"],
        start=str(start),
        total=sum(line["total"] for line in result["lines"] if line["included"]),
    )
    if prior.get("id") == source["id"] and prior.get("course"):
        course = prior["course"]
        existing = next((c for c in p.get("courses", []) if c["id"] == course), None)
        if existing:
            check(
                result["sessions"] == prior["sessions"],
                "Sittings are already tracked. Start a new plan to change their schedule.",
            )
            if existing.get("quote"):
                check(
                    result["lines"] == prior["lines"],
                    "A quote has already been issued. Start a new plan for revised work.",
                )
            else:
                existing["estimate"] = result["total"]
        result["course"] = course
    else:
        result["course"] = uid()
    return result


def quote(tx, p, d, actor, now):
    treatment = (p.get("draft") or {}).get("treatment") or p.get("lastTreatment")
    check(treatment, "Save a treatment plan before issuing a quotation.")
    expires = as_date(d.get("expires"))
    require(expires >= now.date(), "Check the quote expiry.")
    lines = []
    for row in treatment["lines"]:
        if not row["included"]:
            continue
        if row["id"]:
            check(
                find(catalogue(tx)["procedures"], row["id"])["active"],
                "Procedure retired. Update the plan.",
            )
        lines.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "name",
                        "site",
                        "qty",
                        "price",
                        "discount",
                        "total",
                        "sitting",
                        "note",
                    )
                },
                "procedure": row["id"],
            }
        )
    require(lines, "Select at least one procedure.")
    content = dict(
        treatment=treatment["name"],
        sessions=treatment["sessions"],
        lines=lines,
        total=sum(r["total"] for r in lines),
        terms=treatment["terms"],
        expires=str(expires),
    )
    from backend.clinical.progress import ensure

    course = ensure(p, treatment)
    if course.get("quote"):
        previous = find(p["timeline"], course["quote"])
        check(
            not previous["billed"] and p.get("lastPlanQuote") != content,
            "This quotation has already been issued.",
        )
        previous["status"] = "Superseded"
    meta = issue(tx, p, "Quote", content, actor, now)
    meta.update(accepted=[], billed=[], course=course["id"])
    course["quote"] = meta["id"]
    p["lastPlanQuote"] = content
