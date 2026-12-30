"""Versioned fictional consultation packs. Private notes stay out of PHR and AI history."""

from backend.clinical.records import check, find, issue, record_key, string
from backend.expansion.common import field, identify, option, require
from backend.notifications.reminders import notify

PACKS = {
    "Paediatrics": [
        "Guardian relationship and authority",
        "Age at encounter",
        "Growth measurements, units and dates",
        "Development and history",
    ],
    "Obstetrics and gynaecology": [
        "Episode and dates",
        "Observations with dates",
        "Private history",
        "Assessment and follow-up",
    ],
    "Orthopaedics": [
        "Body region",
        "Laterality",
        "Range of movement and units",
        "Imaging references",
    ],
    "Ophthalmology": [
        "Right eye findings",
        "Left eye findings",
        "Measurement method and units",
        "Correction context",
    ],
    "ENT": ["Ear and laterality", "Nose", "Throat", "Assessment and follow-up"],
    "Dermatology": [
        "Body site",
        "Lesion description",
        "Media consent and image reference",
        "Assessment and follow-up",
    ],
    "Cardiology": [
        "Symptom course",
        "Cardiovascular examination",
        "Investigations with dates and source",
        "Follow-up",
    ],
    "Mental health": ["Restricted history", "Assessment", "Care plan", "Follow-up"],
}


def apply(tx, c, a, d, u, now):
    if a == "create":
        pack = option(d, "specialty", PACKS)
        c.update(
            specialty=pack,
            fields=list(PACKS[pack]),
            template=1,
            owner=u["id"],
            status="Draft",
            title=pack,
            complaint=field(d, "complaint"),
        )
        return
    require(u["id"] == c["owner"])
    if a == "save":
        notes = d.get("notes")
        check(
            isinstance(notes, dict) and set(notes) <= set(c["fields"]),
            "Use this consultation’s fields.",
            422,
        )
        c.update(
            complaint=field(d, "complaint"),
            notes={k: string(v, 1200, True) for k, v in notes.items()},
            summary=field(d, "summary", 1500),
            status="Review",
        )
        if c["specialty"] == "Orthopaedics" and c["notes"].get("Laterality"):
            option(
                notes, "Laterality", ("Left", "Right", "Bilateral", "Not applicable")
            )
        return
    if a == "sign":
        identify(c, d)
        p = tx.get(record_key(c["patient"]))
        meta = issue(
            tx,
            p,
            "Specialty summary",
            dict(
                specialty=c["specialty"], summary=c["summary"], revision=c["template"]
            ),
            u,
            now,
        )
        meta.update(patientOnly=True, specialty=c["specialty"])
        if c["specialty"] == "Mental health":
            meta["authorOnly"] = u["id"]
        c.update(document=meta["id"], status="Signed")
    elif a in ("share", "withdraw"):
        identify(c, d)
        p = tx.get(record_key(c["patient"]))
        meta = find(p["timeline"], c["document"])
        meta["released"] = a == "share"
        c.update(
            status="Shared" if meta["released"] else "Signed",
            authority=field(d, "authority"),
        )
        notify(tx, p["id"], "update", now)
    else:
        c["status"] = "Cancelled"
        c["reason"] = field(d, "reason")
        return
    p["version"] += 1
    tx.put(record_key(p["id"]), p)
