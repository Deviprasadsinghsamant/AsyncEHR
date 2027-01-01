"""The clinic's own diagnosis list and order sets, stored with its catalogue.

No code list ships with the app. Each clinic adds or imports the codes it may use.
"""

import re

from fastapi import HTTPException

from backend.auth.permissions import CLINICIANS, allow
from backend.auth.staff import digest
from backend.clinical.records import (
    catalogue,
    check,
    find,
    ref,
    require,
    rows,
    store_catalogue,
    string,
    uid,
)
from backend.operations.common import sites

ICD10, ICD11, LOCAL = "ICD-10", "ICD-11", "Clinic code"
SYSTEMS = (ICD10, ICD11, LOCAL)
STEM = r"[0-9A-Z][A-Z][0-9A-Z]{2}(\.[0-9A-Z]{1,2})?"
CODES = {
    ICD10: r"[A-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?",
    ICD11: STEM + "([&/]" + STEM + ")*",
    LOCAL: r"[0-9A-Z][0-9A-Z./-]{0,19}",
}
# WHO asks software to keep the link that identifies each ICD-11 entry.
LINK = r"https?://id\.who\.int/icd/[\w./-]{1,100}"
CERTAINTY = ("Confirmed", "Suspected")
MAX_ENTRIES = 6000
MAX_IMPORT = 1000
MAX_SETS = 200
REMEMBERED = 40


def enter(actor):
    check(actor["role"] in CLINICIANS, "Clinician required.", 403)


def places(tx, actor, plan, now):
    """Facilities whose diagnosis counts this person may see."""
    managed = {
        k: r["name"]
        for k, r in plan.get("items", {}).items()
        if r["kind"] == "facility"
        and r["active"]
        and allow(actor, "directory.manage", k)
    }
    if actor["role"] in CLINICIANS:
        return {**sites(tx, actor, plan, now), **managed}
    return managed


def home(tx, actor, plan, now):
    names = places(tx, actor, plan, now)
    check(names or actor["role"] in CLINICIANS, "Clinician required.", 403)
    return dict(
        staff=actor,
        sites=names,
        editor=actor["role"] in CLINICIANS,
        month=str(now.date())[:7],
    )


def counts(tx, actor, plan, now, d):
    """How often each diagnosis was signed in one month. No patient details."""
    site = ref(d.get("facility"))
    check(site in places(tx, actor, plan, now), "Facility unavailable.", 403)
    month = string(d.get("month"), 7)
    require(re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month), "Choose a month.")
    rows_ = tx.get(f"diagnosis-count-{site}-{month}", {}).values()
    return dict(items=sorted(rows_, key=lambda r: (-r["total"], r["name"]))[:200])


def entry(raw):
    system = raw.get("system")
    require(system in SYSTEMS, "Choose the code type.")
    name = " ".join(string(raw.get("name"), 200).split())
    code = string(raw.get("code"), 40).upper().replace(" ", "")
    if system == ICD10 and len(code) > 3 and "." not in code:
        code = code[:3] + "." + code[3:]
    require(re.fullmatch(CODES[system], code), f"Check the {system} code {code}.")
    item = dict(name=name, code=code, system=system)
    if raw.get("link"):
        link = string(raw["link"], 160)
        require(
            system == ICD11 and re.fullmatch(LINK, link),
            f"Check the WHO link of {code}.",
        )
        item["link"] = link
    return item


def add(catalog, items, actor):
    """Add new codes and correct the name of codes already listed."""
    known = {
        (x["system"], x["code"]): x
        for x in catalog.setdefault("diagnoses", [])
        if x["active"]
    }
    seen = set()
    added = changed = 0
    for item in items:
        key = (item["system"], item["code"])
        require(key not in seen, f"{item['code']} is in the list twice.")
        seen.add(key)
        old = known.get(key)
        if not old:
            catalog["diagnoses"].append(
                dict(item, id=uid(), active=True, author=actor["id"])
            )
            added += 1
        elif any(old.get(k) != v for k, v in item.items()):
            old.update(item)
            changed += 1
    check(
        sum(x["active"] for x in catalog["diagnoses"]) <= MAX_ENTRIES,
        f"Keep up to {MAX_ENTRIES} diagnoses.",
    )
    return dict(added=added, changed=changed)


def order_set(catalog, d, actor, now):
    """Tests, medicines and advice usually needed together. Each one is still reviewed."""
    require(d.get("verified") is True, "Confirm that you reviewed this set.")
    tests = []
    for r in rows(d.get("tests", []), 20):
        require(
            r.get("category") in ("Laboratory", "Imaging"), "Choose each test's type."
        )
        tests.append(dict(name=string(r.get("name"), 120), category=r["category"]))
    require(
        len({x["name"].casefold() for x in tests}) == len(tests),
        "Remove the repeated test.",
    )
    medicines = d.get("medicines", [])
    require(
        isinstance(medicines, list)
        and len(medicines) <= 20
        and len(set(map(str, medicines))) == len(medicines),
        "Choose up to 20 different medicines.",
    )
    for key in medicines:
        check(
            find(catalog["medicines"], ref(key))["active"],
            "Choose active medicines only.",
        )
    advice = string(d.get("advice", ""), 1000, True)
    require(tests or medicines or advice, "Add a test, a medicine or advice.")
    sets = catalog.setdefault("sets", [])
    key = ref(d["id"]) if d.get("id") else uid()
    old = find(sets, key) if d.get("id") else None
    name = " ".join(string(d.get("name"), 80).split())
    check(
        not any(
            x["active"] and x["id"] != key and x["name"].casefold() == name.casefold()
            for x in sets
        ),
        "Another set has this name.",
    )
    item = dict(
        id=key,
        active=True,
        name=name,
        use=string(d.get("use", ""), 200, True),
        tests=tests,
        medicines=medicines,
        advice=advice,
        basis=string(d.get("basis"), 240),
        author=actor["name"],
        at=now.isoformat(),
    )
    if old:
        old.clear()
        old.update(item)
    else:
        sets.append(item)
    check(sum(x["active"] for x in sets) <= MAX_SETS, "Remove a set first.")
    return item


def read(tx, actor):
    enter(actor)
    catalog = catalogue(tx)
    return dict(
        revision=catalog["version"],
        systems=list(SYSTEMS),
        diagnoses=[x for x in catalog.get("diagnoses", []) if x["active"]],
        sets=[x for x in catalog.get("sets", []) if x["active"]],
        tests=[
            {k: x[k] for k in ("name", "category")}
            for x in catalog.get("tests", [])
            if x["active"]
        ],
        medicines=[
            {k: x.get(k, "") for k in ("id", "name", "strength", "form")}
            for x in catalog["medicines"]
            if x["active"]
        ],
        limits=dict(entries=MAX_ENTRIES, rows=MAX_IMPORT),
    )


def change(tx, actor, now, action, d):
    enter(actor)
    catalog = catalogue(tx)
    check(
        catalog["version"] == d.get("revision"),
        "The lists changed on another screen. Refresh first.",
    )
    result = {}
    if action == "add":
        result = add(catalog, [entry(d)], actor)
        check(any(result.values()), "This code is already in the list.")
    elif action == "import":
        items = []
        lines = rows(d.get("rows"), MAX_IMPORT)
        require(lines, "Paste at least one line.")
        for n, line in enumerate(lines, 1):
            try:
                items.append(entry(dict(line, system=d.get("system"))))
            except HTTPException as e:
                require(False, f"Line {n}: {e.detail}")
        result = add(catalog, items, actor)
    elif action in ("remove", "remove-set"):
        kind = "sets" if action == "remove-set" else "diagnoses"
        find(catalog.get(kind, []), ref(d.get("id")))["active"] = False
        if kind == "sets":
            # Nothing points at a removed set, so it need not stay in the catalogue.
            catalog["sets"] = [x for x in catalog["sets"] if x["active"]]
    else:
        require(action == "set", "Unsupported action.")
        result = dict(id=order_set(catalog, d, actor, now)["id"])
    catalog["version"] += 1
    store_catalogue(tx, catalog)
    return dict(result, revision=catalog["version"])


def chosen(tx, raw):
    """Diagnoses picked during a visit or stay. Codes always come from the list."""
    result, seen = [], set()
    for r in rows(raw, 12):
        certainty = r.get("certainty", "Confirmed")
        require(certainty in CERTAINTY, "Choose confirmed or suspected.")
        if r.get("id"):
            source = find(catalogue(tx).get("diagnoses", []), ref(r["id"]))
            check(source["active"], "A diagnosis was removed from the list. Review it.")
            item = {k: source[k] for k in ("id", "name", "code", "system")}
            if source.get("link"):
                item["link"] = source["link"]
        else:
            name = " ".join(string(r.get("name"), 200).split())
            item = dict(name=name, code="", system="")
        key = identity(item)
        require(key not in seen, f"{item['name']} is listed twice.")
        seen.add(key)
        result.append(dict(item, certainty=certainty, main=r.get("main") is True))
    require(sum(x["main"] for x in result) <= 1, "Choose one main diagnosis.")
    return result


def identity(item):
    source = item["system"] + item["code"] if item["code"] else item["name"].casefold()
    return digest(source)[:24]


def signed(tx, p, items, site, actor, now):
    """After signing: remember them on the chart, count them and prepare any report."""
    if not items:
        return []
    today = str(now.date())
    known = p.setdefault("coded", {})
    month = f"diagnosis-count-{site}-{today[:7]}"
    count = tx.get(month, {})
    for x in items:
        key = identity(x)
        fields = {k: x[k] for k in ("name", "code", "system", "certainty")}
        first = known.get(key, {}).get("first", today)
        known[key] = dict(fields, first=first, last=today, by=actor["name"])
        if x.get("id"):
            known[key]["id"] = x["id"]
        if site and (key in count or len(count) < 1500):
            line = count.setdefault(
                key, dict(name=x["name"], code=x["code"], total=0, suspected=0)
            )
            line["total"] += 1
            line["suspected"] += x["certainty"] == "Suspected"
    if len(known) > REMEMBERED:
        recent = sorted(known.items(), key=lambda r: r[1]["last"], reverse=True)
        p["coded"] = dict(recent[:REMEMBERED])
    if not site:
        return []
    tx.put(month, count)
    from backend.safety import diseases

    return diseases.signed(tx, p, items, site, actor, now)


def earlier(p):
    """Diagnoses from earlier visits, newest first."""
    return sorted(p.get("coded", {}).values(), key=lambda r: r["last"], reverse=True)
