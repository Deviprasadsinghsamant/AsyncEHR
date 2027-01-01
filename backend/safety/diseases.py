"""Diseases the health department wants to hear about.

The list follows the weekly forms of India's disease surveillance programme, plus
tuberculosis. States add their own. A clinic must confirm it with its district office.
"""

import re
from datetime import timedelta

from backend.clinical.records import require, string
from backend.safety import register

# Name, words that match a diagnosis, ICD-10 categories, and whether each patient is
# reported separately. The others only add to the weekly count.
RULES = [
    ["Tuberculosis", r"tubercul\w*|\b(?:mdr[- ]?|p)?tb\b", "A15 A16 A17 A18 A19", True],
    ["Dengue", r"dengue|\bdhf\b", "A90 A91 A97", True],
    ["Malaria", r"malaria\w*|plasmodium", "B50 B51 B52 B53 B54", True],
    ["Chikungunya", r"chikungunya", "A92.0", True],
    ["Cholera", r"cholera", "A00", True],
    ["Enteric fever", r"enteric fever|typhoid", "A01", True],
    ["Bacillary dysentery", r"bacillary dysentery|shigell\w*", "A03", True],
    [
        "Viral hepatitis",
        r"viral hepatitis|hepatitis [abce]\b",
        "B15 B16 B17 B18 B19",
        True,
    ],
    [
        "Acute encephalitis syndrome",
        r"encephalitis",
        "A83 A84 A85 A86 G04 G05",
        True,
    ],
    ["Meningitis", r"mening(?:itis|ococc\w*)", "A39 A87 G00 G01 G02 G03", True],
    ["Measles or rubella", r"measles|rubella", "B05 B06", True],
    ["Diphtheria", r"diphtheria", "A36", True],
    ["Pertussis", r"pertussis|whooping cough", "A37", True],
    [
        "Acute flaccid paralysis",
        r"flaccid paralysis|poliomyelitis|guillain",
        "A80 G61.0",
        True,
    ],
    ["Leptospirosis", r"leptospir\w*", "A27", True],
    ["Chickenpox", r"chicken ?pox|varicella", "B01", False],
    [
        "Acute diarrhoeal disease",
        r"diarrh\w*|gastroenteritis",
        "A09",
        False,
    ],
    ["Pneumonia", r"pneumonia", "J12 J13 J14 J15 J16 J17 J18", False],
    [
        "Acute respiratory infection",
        r"influenza|covid\w*|acute respiratory infection|upper respiratory",
        "J00 J06 J09 J10 J11 J22 U07",
        False,
    ],
    [
        "Fever of unknown origin",
        r"(?:fever|pyrexia) of unknown origin|\bpuo\b",
        "R50",
        False,
    ],
    ["Dog bite", r"dog bite", "W54", False],
    ["Snake bite", r"snake ?bite", "T63.0", False],
]
OTHER = ("Other disease listed by the state", "Unusual illness or cluster")
CONDITIONS = (*(r[0] for r in RULES), *OTHER)
SEPARATE = {r[0] for r in RULES if r[3]} | set(OTHER)
# Words that show the diagnosis is not a new illness.
PAST = (
    r"^old\b|\b(?:history of|h/o|past|previous|healed|sequelae|contact with"
    r"|exposure to|screening|vaccination|vaccine)\b"
)
AGAIN_DAYS = 30
WEEKS = 6


def matches(item):
    """Which listed diseases a diagnosis falls under."""
    name = item["name"]
    code = item["code"] if item["system"] == "ICD-10" else ""
    if re.search(PAST, name, re.IGNORECASE):
        return []
    return [
        title
        for title, words, codes, _ in RULES
        if re.search(words, name, re.IGNORECASE)
        or any(code == c or code.startswith(c + ".") for c in codes.split())
    ]


def monday(day):
    return day - timedelta(days=day.weekday())


def tally(tx, site, condition, now, **parts):
    key = f"disease-week-{site}-{monday(now.date())}"
    week = tx.get(key, {})
    line = week.setdefault(condition, dict(cases=0, confirmed=0))
    for k, v in parts.items():
        line[k] += v
    tx.put(key, week)


def record(tx, p, site, condition, certainty, now, actor, text):
    """Count a new case once, and open a report when one is needed per patient."""
    seen = p.setdefault("reportable", {})
    old = seen.get(condition)
    recent = old and old["at"] >= str(now.date() - timedelta(days=AGAIN_DAYS))
    confirmed = certainty == "Confirmed"
    if not recent:
        tally(tx, site, condition, now, cases=1, confirmed=confirmed)
        seen[condition] = dict(at=str(now.date()), confirmed=confirmed)
        if condition not in SEPARATE:
            return None
        c = register.blank(
            register.DISEASE,
            site,
            now,
            category=condition,
            certainty=certainty,
            status="To report",
            urgent=True,
            label=p["name"],
            patient=p["id"],
            due=str(now.date() + timedelta(days=1)),
            doctor=actor["id"],
            reportedBy=actor["name"],
            text=text,
        )
        seen[condition]["id"] = c["id"]
        register.save(tx, c, actor["name"], "Opened", now)
        return c
    if confirmed and not old["confirmed"]:
        old["confirmed"] = True
        tally(tx, site, condition, now, confirmed=1)
        c = tx.get("safety-" + old["id"]) if old.get("id") else None
        if c:
            c.update(
                certainty=certainty,
                status="To report",
                urgent=True,
                due=str(now.date() + timedelta(days=1)),
            )
            register.save(tx, c, actor["name"], "confirmed", now)
            return c
    return None


def signed(tx, p, items, site, actor, now):
    """Open reports for the diagnoses on a signed visit or discharge."""
    opened = []
    for x in items:
        for condition in matches(x):
            text = " · ".join(filter(None, [x["name"], x["code"]]))
            c = record(tx, p, site, condition, x["certainty"], now, actor, text)
            if c:
                opened.append(dict(id=c["id"], number=c["number"], name=condition))
    return opened


def start(tx, actor, site, now, d, p):
    """A report entered by hand, for example from a laboratory result."""
    condition, certainty = d.get("category"), d.get("certainty")
    require(
        condition in SEPARATE and certainty in ("Suspected", "Confirmed"),
        "Choose the disease, and suspected or confirmed.",
    )
    require(p, "Choose the chart.")
    text = string(d.get("text"), 500)
    c = record(tx, p, site, condition, certainty, now, actor, text)
    require(
        c,
        "This patient already has a report for this disease in the last "
        f"{AGAIN_DAYS} days.",
    )
    return c


def weeks(tx, site, now):
    """Counts for the weekly form, newest week first. Weeks start on Monday."""
    first = monday(now.date())
    days = [first - timedelta(days=7 * n) for n in range(WEEKS)]
    tx.prefetch([f"disease-week-{site}-{d}" for d in days])
    result = []
    for day in days:
        rows = tx.get(f"disease-week-{site}-{day}", {})
        if rows or day == first:
            result.append(
                dict(
                    start=str(day),
                    end=str(day + timedelta(days=6)),
                    rows=[
                        dict(name=name, **rows[name])
                        for name in CONDITIONS
                        if name in rows
                    ],
                )
            )
    return result


def hints():
    """The same list for the visit screen, so it can say what a report covers."""
    from backend.operations.alerts import DENIAL

    return dict(
        rules=[r[:3] for r in RULES],
        past=PAST,
        denial=DENIAL,
        separate=sorted(SEPARATE),
    )
