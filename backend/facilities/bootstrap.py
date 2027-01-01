"""Build a deterministic proposal. The CLI only reads sanitised JSON fixtures."""

import argparse
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from backend.auth.permissions import CLINICIANS

SPECIALTIES = (
    "Dentistry",
    "General medicine",
    "Paediatrics",
    "Obstetrics and gynaecology",
    "Orthopaedics",
    "Ophthalmology",
    "ENT",
    "Dermatology",
    "Cardiology",
    "Mental health",
)


def stable(tenant, tag):
    return uuid5(NAMESPACE_URL, f"asyncehr/{tenant}/directory/{tag}").hex


def practitioner_id(tenant, account):
    return stable(tenant, "practitioner/" + account)


def people(tenant, roster):
    return {
        practitioner_id(tenant, person["id"]): person
        for person in roster.values()
        if person["role"] in CLINICIANS
    }


def propose(tenant, name, roster, day, *, solo=True):
    items = {}

    def add(kind, tag, **data):
        uid = stable(tenant, tag)
        items[uid] = dict(kind=kind, id=uid, active=True, **data)
        return uid

    facility = add(
        "facility", "primary", name=name, timezone="Asia/Kolkata", currency="INR"
    )
    for s in SPECIALTIES:
        add("specialty", "specialty/" + s, name=s)
    if solo:
        team = {k: p["role"] for k, p in people(tenant, roster).items() if p["enabled"]}
        dentists = [k for k, role in team.items() if role == "Dentist"]
        general = bool(team) and not dentists
        if general:
            dept = add(
                "department", "general", name="Outpatient care", facility=facility
            )
            room = add(
                "room", "room", name="Room 1", facility=facility, resource="Room"
            )
        else:
            dept = add("department", "dental", name="Dental care", facility=facility)
            room = add(
                "room", "chair", name="Chair 1", facility=facility, resource="Chair"
            )
        service = add(
            "service",
            "general-consult" if general else "dental-consult",
            name="Consultation" if general else "Dental consultation",
            facility=facility,
            department=dept,
            specialty=stable(
                tenant,
                "specialty/" + ("General medicine" if general else "Dentistry"),
            ),
            duration=15 if general else 30,
            intake=False,
            fee=None,
        )
        alone = list(team) if general else dentists
        if len(alone) == 1:
            add(
                "assignment",
                "solo",
                practitioner=alone[0],
                facility=facility,
                room=room,
                service=service,
                start=str(day),
                end=None,
                weekdays=[0, 1, 2, 3, 4, 5],
                opens="09:00",
                closes="17:00",
                leaveFrom=None,
                leaveThrough=None,
            )
    return {"schemaVersion": 1, "revision": 0, "primary": facility, "items": items}


def dry_run(data):
    from datetime import date

    from backend.facilities.models import Assignment

    tenant = data["tenant"]
    roster = {p["id"]: p for p in data["staff"]}
    if len(roster) != len(data["staff"]):
        raise ValueError("Duplicate account reference in fixture.")
    plan = propose(tenant, "Primary", roster, date.fromisoformat(data["day"]))
    clinicians = people(tenant, roster)
    mapping = {}
    unresolved = []
    for i, label in enumerate(data.get("labels", [])):
        candidates = [
            uid
            for uid, p in clinicians.items()
            if p["enabled"] and label.strip().casefold() == p["name"].strip().casefold()
        ]
        if len(candidates) == 1:
            mapping[str(i)] = candidates[0]
        else:
            unresolved.append(i)
    for row in plan["items"].values():
        if row["kind"] == "assignment":
            Assignment.model_validate(row)
    return {
        "staffCount": len(roster),
        "practitioners": list(clinicians),
        "uniqueLabelMatches": mapping,
        "unresolvedLabelIndexes": unresolved,
        "needsManualReview": bool(unresolved),
        "defaults": {uid: r["kind"] for uid, r in plan["items"].items()},
        "pendingDraftCount": data.get("pendingDraftCount", 0),
        "signedDocumentCount": data.get("signedDocumentCount", 0),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    print(
        json.dumps(
            dry_run(json.loads(parser.parse_args().fixture.read_text(encoding="utf8"))),
            indent=2,
        )
    )
