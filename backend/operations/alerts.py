"""Warn before a test is repeated too soon or may be unsafe for this patient.

A warning never blocks care. The clinician records why the test should still go ahead.
"""

import re
from datetime import date, datetime, timedelta

from backend.clinical.records import require
from backend.operations.slots import QUESTIONS
from backend.safety import implants

REPEAT_DAYS = 7
KEEP_DAYS = 30
REPEATS = (
    "Planned follow-up test",
    "Condition changed",
    "Earlier result unclear",
    "Earlier sample unusable",
    "Earlier result not available",
)
LABELS = {
    "pregnancy": "Possible pregnancy",
    "implant": "Pacemaker, implant or metal",
    "contrast": "Kidney disease or contrast reaction",
}
# Kept to syntax that browsers also understand. The screen uses the same list.
RULES = [
    [r"\b(mri|mra|mrcp|mrv|magnetic resonance)\b", ["implant", "pregnancy"]],
    [
        r"\b(ct|cect|hrct|ncct|pet|x-?ray|radiograph|mammogra\w*|fluoroscop\w*"
        r"|barium|dexa|nuclear|bone scan|angiogra\w*|urogra\w*|ivp|hsg|opg)\b",
        ["pregnancy"],
    ],
    [r"\b(contrast|cect|angiogra\w*|urogra\w*|ivp|gadolinium)\b", ["contrast"]],
]
HINTS = {
    "pregnancy": r"pregnan\w*|antenatal|gravida",
    "implant": r"pacemaker|\bicd\b|cochlear|aneurysm clip|metal(?:lic)? (?:implant|foreign body)",
    "contrast": r"\bckd\b|kidney disease|kidney failure|renal (?:failure|disease|impairment)"
    r"|dialysis|contrast|iodinated|gadolinium",
}
DENIAL = r"\b(?:no|not|denies|denied|without|nil|negative for)\b[^.;,\n]*$"
NOTES = ("history", "current", "allergies", "complaint", "assessment")
PREGNANCY_DAYS = 280


def concerns(name, category):
    """Which safety points apply to this kind of scan, judged from its name."""
    if category != "Imaging":
        return []
    found = []
    for pattern, keys in RULES:
        if re.search(pattern, name, re.IGNORECASE):
            found += [k for k in keys if k not in found]
    return found


def mentioned(text, pattern):
    return any(
        not re.search(DENIAL, text[: m.start()], re.IGNORECASE)
        for m in re.finditer(pattern, text, re.IGNORECASE)
    )


def written(notes):
    return "\n".join(str((notes or {}).get(k) or "") for k in NOTES)


def risks(patient, now, draft=None):
    """What is known: safety answers first, then the history, then today's notes."""
    result = {}
    if carried := implants.caution(patient):
        result["implant"] = carried
    for key, row in patient.get("risks", {}).items():
        if key in result:
            continue
        if not row.get("until") or row["until"] >= str(now.date()):
            result[key] = f"Answered yes on {short(row['at'])}"
    for text, source in (
        (written(patient.get("profile")), "Mentioned in the patient's history"),
        (written(draft), "Mentioned in today's notes"),
    ):
        for key, pattern in HINTS.items():
            if key not in result and mentioned(text, pattern):
                result[key] = source
    return result


def short(value):
    day = date.fromisoformat(value[:10])
    return f"{day.day} {day:%b %Y}"


def remember(patient, answers, actor, now):
    """Carry safety answers from the scan desk to the next order."""
    current = patient.setdefault("risks", {})
    for key, value in answers.items():
        if value == "Yes" and key in QUESTIONS:
            current[key] = dict(at=now.isoformat(), by=actor["name"])
            if key == "pregnancy":
                current[key]["until"] = str(now.date() + timedelta(days=PREGNANCY_DAYS))
        elif value == "No":
            current.pop(key, None)


def recent(tx, pid, now, days=REPEAT_DAYS):
    since = (now - timedelta(days=days)).isoformat()
    rows = tx.get("recent-tests-" + pid, {})
    return {
        k: r
        for k, r in rows.items()
        if datetime.fromisoformat(r["at"]).isoformat() > since
    }


def context(tx, patient, now):
    """Everything the ordering screen needs to show the same warnings while typing."""
    return dict(
        recent=[
            dict(name=r["name"], on=short(r["at"]), by=r["by"])
            for r in sorted(
                recent(tx, patient["id"], now).values(),
                key=lambda r: r["at"],
                reverse=True,
            )
        ],
        risks={k: [LABELS[k], v] for k, v in risks(patient, now).items()},
        rules=RULES,
        labels=LABELS,
        hints=HINTS,
        denial=DENIAL,
        notes=NOTES,
        reasons=list(REPEATS),
    )


def review(tx, patient, items, now, draft=None):
    """Refuse to sign while a warning has no recorded answer."""
    earlier = {r["name"].casefold(): r for r in recent(tx, patient["id"], now).values()}
    known = risks(patient, now, draft)
    for item in items:
        name = item["name"]
        match = earlier.get(name.casefold())
        require(
            not match or item.get("repeat") in REPEATS,
            f"{name} was already ordered on {short(match['at']) if match else ''}. "
            "Choose why it is needed again, or remove it.",
        )
        unsafe = [k for k in concerns(name, item["category"]) if k in known]
        require(
            not unsafe or item.get("precaution"),
            f"Check {name}: {', '.join(LABELS[k].lower() for k in unsafe)}. "
            "Write why it should go ahead, or remove it.",
        )
        # Keep only answers to a warning that was really shown.
        if not match:
            item.pop("repeat", None)
        if not unsafe:
            item.pop("precaution", None)


def note(tx, rows, now):
    """Remember these orders for the repeat check."""
    if not rows:
        return
    pid = rows[0]["patient"]
    kept = recent(tx, pid, now, KEEP_DAYS)
    for row in rows:
        kept[row["id"]] = dict(
            name=row["name"], at=row["ordered"], by=row["requestedBy"]
        )
    tx.put("recent-tests-" + pid, kept)


def forget(tx, row):
    """A cancelled order must not make the next one look like a repeat."""
    key = "recent-tests-" + row["patient"]
    rows = tx.get(key, {})
    if rows.pop(row["id"], None):
        tx.put(key, rows)
