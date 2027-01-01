"""Health packages: several tests for one price.

The package is charged once, when its first test is done here. Its tests are then
recorded as included, so the daily charge check still accounts for each of them.
"""

from backend.billing.accounts import capture
from backend.clinical.records import check, require, rows, string, uid

PACKAGE = "Package"
TESTS = ("Laboratory", "Imaging")


def contents(items, d, code):
    """Check the tests a manager puts in a package."""
    codes = d.get("includes")
    require(
        isinstance(codes, list)
        and 2 <= len(codes) <= 20
        and all(isinstance(x, str) for x in codes)
        and len(set(codes)) == len(codes),
        "Choose between 2 and 20 different tests.",
    )
    for x in codes:
        test = items.get(x, {})
        check(
            test.get("active") and test["category"] in TESTS and x != code,
            "Choose tests that this facility offers now.",
        )
    require(d.get("price") is not None, "Enter the package price.")
    return codes


def holding(items, code):
    """The active package that still needs this test, if any."""
    return next(
        (
            x["name"]
            for x in items.values()
            if x["active"] and code in x.get("includes", [])
        ),
        "",
    )


def offered(items):
    """What the visit screen shows."""
    result = []
    for x in items.values():
        if x["active"] and x["category"] == PACKAGE:
            tests = [items[c] for c in x["includes"] if items.get(c, {}).get("active")]
            result.append(
                dict(
                    code=x["code"],
                    name=x["name"],
                    price=x["price"],
                    requirements=x["requirements"],
                    tests=[{k: t[k] for k in ("name", "category")} for t in tests],
                    complete=len(tests) == len(x["includes"]),
                )
            )
    return sorted(result, key=lambda x: x["name"].casefold())


def chosen(items, raw, orders):
    """Link the ordered tests to the packages the doctor added."""
    result, used = [], set()
    for d in rows(raw, 5):
        x = items.get(string(d.get("code"), 32), {})
        check(
            x.get("active") and x["category"] == PACKAGE,
            "A package is no longer offered. Remove it.",
        )
        require(x["code"] not in {r["code"] for r in result}, "Add a package once.")
        found = [o for o in orders if o["code"] in x["includes"]]
        require(found, f"{x['name']} has no tests left in this visit. Remove it.")
        for o in found:
            require(
                o["code"] not in used,
                f"{o['name']} is in two of the packages. Keep one of them.",
            )
            require(
                o["destination"] == "In-house",
                f"{o['name']} is part of {x['name']} and is done here.",
            )
            used.add(o["code"])
            o["package"] = x["code"]
        result.append(dict(code=x["code"], name=x["name"]))
    return result


def book(tx, encounter, patient, items, draft, orders, now):
    """Fix the price on the day it is ordered."""
    for d in draft.get("packages", []):
        x = items[d["code"]]
        row = dict(
            id=uid(),
            patient=patient["id"],
            facility=encounter["facility"],
            encounter=encounter["id"],
            ordered=now.isoformat(),
            orders=[o["id"] for o in orders if o.get("package") == x["code"]],
            **{k: x[k] for k in ("code", "name", "price", "version", "department")},
        )
        for o in orders:
            if o["id"] in row["orders"]:
                o["package"] = {k: row[k] for k in ("id", "code", "name")}
        tx.put("package-" + row["id"], row)


def performed(tx, order, price, now):
    """Charge the package once and mark this test as included in it."""
    link = order.get("package")
    if not link:
        return price
    row = tx.get("package-" + link["id"])
    check(
        row
        and row["patient"] == order["patient"]
        and row["facility"] == order["facility"]
        and order["id"] in row["orders"],
        "Check the package linked to this test.",
    )
    source = {k: row[k] for k in ("id", "patient", "facility", "encounter")}
    capture(tx, dict(source, performed=now.isoformat()), PACKAGE, row, now)
    return dict(
        price,
        price=0,
        status="Included",
        package=row["id"],
        name=f"{price['name']} · in {row['name']}",
    )


def genuine(tx, line):
    """An included test is only free while its package is charged to the same person."""
    row = tx.get("package-" + line.get("package", "")) if line.get("package") else None
    source = tx.get(f"source-{PACKAGE}-{row['id']}") if row else None
    order = line["source"].rsplit("-", 1)[-1]
    return bool(
        source
        and order in row["orders"]
        and source["patient"] == row["patient"]
        and source["facility"] == row["facility"] == line["facility"]
        and line["total"] == 0
    )
