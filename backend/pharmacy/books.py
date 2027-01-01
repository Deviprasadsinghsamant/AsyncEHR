"""Monthly pharmacy totals and the Schedule H1 register.

Totals grow with each posting, so a report reads one record instead of every bill.
"""

import re

from backend.clinical.records import integer, require
from backend.operations.common import listing, publish


def month_key(site, month):
    return f"shop-month-{site}-{month}"


def valid(value, now):
    require(
        isinstance(value, str)
        and re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", value)
        and value <= str(now.date())[:7],
        "Choose this month or an earlier one.",
    )
    return value


def totals(tx, site, month):
    return tx.get(
        month_key(site, month),
        dict(
            bills=0,
            sales=0,
            discount=0,
            rounding=0,
            cost=0,
            refunds=0,
            refunded=0,
            restored=0,
            deliveries=0,
            bought=0,
            paid=0,
            returned=0,
            lost=0,
            tax={},
            methods={},
            days={},
        ),
    )


def add(tx, site, now, **amounts):
    month = str(now.date())[:7]
    t = totals(tx, site, month)
    for k, v in amounts.items():
        t[k] += v
    tx.put(month_key(site, month), t)
    return t


def sold(tx, site, now, *, amount, method, taxes, sign=1, **amounts):
    """Post a bill, or a refund with sign -1."""
    t = add(tx, site, now, **amounts)
    day = t["days"].setdefault(str(now.day), dict(bills=0, sales=0, refunds=0))
    if sign > 0:
        day["bills"] += 1
        day["sales"] += amount
    else:
        day["refunds"] += amount
    if amount:
        t["methods"][method] = t["methods"].get(method, 0) + sign * amount
    for rate, x in taxes.items():
        row = t["tax"].setdefault(rate, dict(taxable=0, tax=0))
        row["taxable"] += sign * x["taxable"]
        row["tax"] += sign * x["tax"]


def h1_key(site, now):
    return f"shop-h1-{site}-{str(now.date())[:7]}"


def record_h1(tx, site, now, key, **row):
    publish(tx, h1_key(site, now), {"id": key}, dict(row, id=key, at=now.isoformat()))


def register(tx, site, now, d):
    """One page of the register. It is kept for good, longer than the law asks."""
    month = valid(d.get("month"), now)
    page = integer(d.get("page", -1), 100000, -1)
    return dict(listing(tx, f"shop-h1-{site}-{month}", page), month=month)
