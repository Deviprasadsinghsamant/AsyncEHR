"""Clinic-scoped medical records. Reads precede writes even across module boundaries."""

import base64
import io
import json
import os
import re
import zlib
from datetime import date
from uuid import UUID, uuid4

from fastapi import HTTPException
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from backend.auth.staff import digest
from backend.scheduling.queue import check, day_key, empty_live, find, phone_number

DENTIST = "Dentist"
FINANCIAL = {"Quote", "Invoice", "Receipt", "Credit", "Refund"}
FDI = {10 * q + n for q in range(1, 5) for n in range(1, 9)}


def uid():
    return uuid4().hex


def require(value, message):
    check(value, message, 422)


def string(value, limit=200, optional=False):
    require(
        isinstance(value, str) and len(value) <= limit and (optional or value.strip()),
        f"Enter valid text up to {limit} characters.",
    )
    return value.strip()


def integer(value, max_value=100000000, minimum=1):
    require(
        type(value) is int and minimum <= value <= max_value,
        "Invalid amount or quantity.",
    )
    return value


def ref(value):
    require(
        isinstance(value, str) and re.fullmatch("[0-9a-f]{32}", value),
        "Invalid reference.",
    )
    return value


def rows(items, maximum=40):
    require(
        isinstance(items, list)
        and len(items) <= maximum
        and all(isinstance(x, dict) for x in items),
        "Invalid list or too many entries.",
    )
    return items


def fields(data, names, limit=200, optional=False):
    return {name: string(data.get(name, ""), limit, optional) for name in names.split()}


def as_date(value):
    try:
        return date.fromisoformat(string(value, 10))
    except ValueError:
        raise HTTPException(422, "Check the date.")


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(max_length=40)
    request_id: UUID
    patient: str = ""
    version: int = -1
    data: dict = Field(default_factory=dict)


class Batch:
    def __init__(self, get):
        self.read = get
        self.cache = {}
        self.modified = set()

    def get(self, key, default=None):
        if key not in self.cache:
            self.cache[key] = self.read(key)
        return self.cache[key] if self.cache[key] is not None else default

    def put(self, key, value):
        self.cache[key] = value
        self.modified.add(key)

    def prefetch(self, keys):
        missing = [key for key in keys if key not in self.cache]
        if missing and hasattr(self.read, "many"):
            values = self.read.many(missing)
            self.cache.update({key: values.get(key) for key in missing})

    def flush(self, put):
        for key in self.modified:
            value = self.cache[key]
            check(
                len(json.dumps(value, ensure_ascii=False).encode()) < 810000,
                "Storage limit reached. Contact the administrator.",
                413,
            )
            put(key, value)


def record_key(pid):
    return "patient-" + ref(pid)


def check_revision(record, version):
    check(
        record["version"] == version,
        "Record updated on another screen. Reload before retrying.",
    )


def phone_index(phone):
    return "lookup-" + digest(phone_number(phone))


def register(tx, data, actor, now):
    name = " ".join(string(data.get("name"), 80).split())
    mobile = phone_number(string(data.get("phone"), 24))
    dob = as_date(data.get("dob"))
    require(
        dob <= now.date() and dob.year >= 1900 and data.get("verified") is True,
        "Confirm identity and date of birth.",
    )
    key = phone_index(mobile)
    matches = tx.get(key, {"people": []})
    check(
        not any(
            p["name"].casefold() == name.casefold() and p["dob"] == str(dob)
            for p in matches["people"]
        ),
        "Matching chart already exists. Select it from search.",
    )
    info = dict(id=uid(), name=name, phone=mobile, dob=str(dob))
    matches["people"].append(info)
    tx.put(key, matches)
    patient = dict(
        **info,
        version=0,
        profile={},
        timeline=[],
        appointments={},
        grants=[],
        findings=[],
        draft=None,
        created=now.isoformat(),
        created_by=actor["id"],
    )
    tx.put(record_key(info["id"]), patient)
    return patient


def link_visit(tx, patient, entry):
    live = tx.get("live", empty_live())
    visit = find(live["active"], ref(entry))
    check(
        visit["status"] == "In consultation" and visit["phone"] == patient["phone"],
        "Verify the active visit and contact number.",
    )
    check(
        not visit.get("patient") or visit["patient"] == patient["id"],
        "Visit already linked.",
    )
    visit["patient"] = patient["id"]
    if visit["appointment"]:
        k = day_key(date.fromisoformat(visit["day"]))
        day = tx.get(k)
        appt = find(day["appointments"], visit["appointment"])
        check(
            appt.get("patient", patient["id"]) == patient["id"],
            "Booking belongs to a different patient.",
        )
        appt["patient"] = patient["id"]
        sync_booking(tx.get, tx.put, appt, visit["day"])
        tx.put(k, day)
    live["version"] += 1
    tx.put("live", live)


def sync_booking(get, put, appointment, day):
    pid = appointment.get("patient")
    if not pid:
        return
    patient = get(record_key(pid))
    if not patient:
        raise HTTPException(409, "Missing linked chart.")
    patient["appointments"][appointment["id"]] = dict(
        day=str(day),
        **{k: appointment[k] for k in ("id", "time", "duration", "status", "visit")},
    )
    if appointment.get("dentist"):
        patient["appointments"][appointment["id"]]["dentist"] = appointment["dentist"]
    patient["version"] += 1
    put(record_key(pid), patient)


def catalogue(tx):
    if hasattr(tx, "references"):
        return tx.references
    header = tx.get("catalogue", {"version": 0, "medicines": [], "procedures": []})
    if "pages" in header:
        packed = "".join(
            tx.get("catalogue-" + str(i))["body"] for i in range(header["pages"])
        )
        tx.references = json.loads(zlib.decompress(base64.b64decode(packed)))
    else:
        tx.references = header
    return tx.references


def store_catalogue(tx, catalog):
    # Compact the reference data only. Patient notes and searches never enter this cache.
    raw = json.dumps(catalog, separators=(",", ":"), ensure_ascii=False).encode()
    packed = base64.b64encode(zlib.compress(raw)).decode()
    pages = [packed[i : i + 700000] for i in range(0, len(packed), 700000)]
    check(len(pages) <= 10, "Catalogue storage limit reached.", 413)
    for i, chunk in enumerate(pages):
        tx.put("catalogue-" + str(i), {"body": chunk})
    tx.put("catalogue", {"pages": len(pages), "version": catalog["version"]})


def change_catalogue(tx, data, actor):
    catalog = catalogue(tx)
    check_revision(catalog, data.get("revision"))
    kind = data.get("kind")
    if kind == "plans":
        from backend.clinical.treatment import template

        template(tx, catalog, data, actor)
        catalog["version"] += 1
        store_catalogue(tx, catalog)
        return
    require(kind in ("medicines", "procedures", "protocols"), "Choose a catalogue.")
    if kind == "protocols":
        rules = catalog.setdefault("protocols", [])
        if data.get("retire"):
            find(rules, ref(data["retire"]))["active"] = False
        else:
            phrase = string(data.get("phrase"), 120)
            require(
                len(phrase) >= 3 and data.get("verified") is True,
                "Review the assessment phrase and rule.",
            )
            med = data.get("medicine", "")
            test = string(data.get("test", ""), 100, True)
            category = data.get("category", "Investigation")
            require(
                category in ("Investigation", "Laboratory", "Imaging"),
                "Select an investigation type.",
            )
            require(test or med, "Select a medicine or investigation.")
            if med:
                check(
                    find(catalog["medicines"], ref(med))["active"],
                    "Select an active medicine.",
                )
            else:
                med = ""
            rules.append(
                dict(
                    id=uid(),
                    active=True,
                    phrase=phrase,
                    medicine=med,
                    test=test,
                    category=category,
                    basis=string(data.get("basis"), 240),
                    author=actor["id"],
                )
            )
        catalog["version"] += 1
        store_catalogue(tx, catalog)
        return
    if data.get("activate"):
        require(
            kind == "medicines" and data.get("verified") is True,
            "Confirm local clinical review.",
        )
        pending = find(catalog[kind], ref(data["activate"]))
        check(
            pending.get("pending") and not pending["active"],
            "Review already completed.",
        )
        check(
            not any(
                x["active"] and x["name"].casefold() == pending["name"].casefold()
                for x in catalog[kind]
            ),
            "An active item already has this name.",
        )
        pending.update(active=True, pending=False, reviewedBy=actor["id"])
    elif data.get("retire"):
        find(catalog[kind], ref(data["retire"]))["active"] = False
    else:
        if kind == "medicines":
            item = fields(data, "name", 100)
            item.update(fields(data, "ingredient strength form route", 100, True))
            item.update(fields(data, "alias", 100, True))
            comparable = ("name", "ingredient", "strength", "form", "route")
        else:
            item = dict(
                name=string(data.get("name"), 100), price=integer(data.get("price"))
            )
            comparable = ("name",)

        def signature(row):
            return tuple(" ".join(row[k].casefold().split()) for k in comparable)

        check(
            not any(
                x["active"] and signature(x) == signature(item) for x in catalog[kind]
            ),
            "Already in the catalogue.",
        )
        catalog[kind].append(dict(**item, id=uid(), active=True, author=actor["id"]))
    catalog["version"] += 1
    store_catalogue(tx, catalog)


def issue(tx, p, kind, content, actor, now, release=False):
    from backend.admin.subscription import policy

    doc = dict(
        id=uid(),
        kind=kind,
        at=now.isoformat(),
        author=actor["name"],
        actor=actor["id"],
        clinic=policy(tx.get("live", empty_live()), now.date())["name"],
        subject={k: p[k] for k in ("id", "name", "dob")},
        content=content,
    )
    tx.put("document-" + doc["id"], doc)
    meta = {k: doc[k] for k in ("id", "kind", "at", "author")}
    meta.update(released=release, status="Issued")
    if kind == "Visit":
        meta["preview"] = content.get("complaint", "")[:140]
    p["timeline"].insert(0, meta)
    return meta


def document(tx, p, key):
    meta = find(p["timeline"], ref(key))
    original = tx.get("document-" + meta["id"])
    check(
        original and original["subject"]["id"] == p["id"], "Document unavailable.", 404
    )
    return {**original, **meta}


def clinical_draft(tx, p, d):
    result = fields(
        d, "history allergies current complaint exam assessment plan advice", 3000, True
    )
    tests = d.get("tests", [])
    require(
        isinstance(tests, list) and len(tests) <= 20, "Use up to 20 investigations."
    )
    result["tests"] = [string(test, 120) for test in tests]
    result["entry"] = ref(d["entry"]) if d.get("entry") else ""
    prior = p.get("draft")
    if prior:
        check(
            result["entry"] == prior["entry"],
            "Finish the pending draft before changing visits.",
        )
    result["teeth"] = []
    for row in rows(d.get("teeth", []), 80):
        tooth = integer(row.get("tooth"), 48)
        require(tooth in FDI, "Invalid tooth.")
        surface = string(row.get("surface"), 30)
        options = {"Whole", "Mesial", "Distal", "Lingual", "Palatal"}
        options.update(
            {"Incisal", "Labial"} if tooth % 10 <= 3 else {"Occlusal", "Buccal"}
        )
        if tooth // 10 > 2:
            options.discard("Palatal")
        require(surface in options, "Check the selected surface for this tooth.")
        result["teeth"].append(
            dict(
                tooth=tooth,
                surface=surface,
                finding=string(row.get("finding"), 80),
                note=string(row.get("note", ""), 500, True),
            )
        )
    result["rx"] = []
    for line in rows(d.get("rx", []), 20):
        variant = find(catalogue(tx)["medicines"], ref(line.get("id")))
        check(variant["active"], "A medicine is retired. Remove it and review.")
        result["rx"].append(
            dict(
                medicine=variant,
                **fields(line, "dose route timing duration quantity directions", 300),
            )
        )
        if line.get("fromTemplate") is True:
            result["rx"][-1]["fromTemplate"] = True
    if d.get("treatment") is not None:
        from backend.clinical.treatment import patient_copy

        result["treatment"] = patient_copy(tx, p, d["treatment"])
    if result["entry"] and not prior:
        entry = find(tx.get("live", empty_live())["active"], result["entry"])
        check(
            entry.get("patient") == p["id"] and entry["status"] == "In consultation",
            "Verify the linked visit.",
        )
    return result


def sign(tx, p, d, actor, now, demo):
    draft = p["draft"]
    check(draft and draft["owner"] == actor["id"], "Save and review your draft first.")
    check(
        d.get("reviewed") is True and d.get("draft") == draft["id"],
        "Review the current draft.",
    )
    require(
        draft.get("complaint", "").strip(),
        "Enter the chief complaint before signing.",
    )
    rx = draft["rx"]
    if rx:
        require(
            d["manual"] is True if "manual" in d else False,
            "Manual prescription safety review required.",
        )
        check(
            demo
            or (
                os.getenv("RX_APPROVED") == "yes"
                and os.getenv("PRESCRIBER_ID") == actor["id"]
                and os.getenv("REGISTRATION_NUMBER")
            ),
            "Prescription issue disabled until local clinical approval and prescriber setup.",
            403,
        )
        for line in rx:
            variant = find(catalogue(tx)["medicines"], line["medicine"]["id"])
            check(
                variant == line["medicine"] and variant["active"],
                "Medicine changed. Review again.",
            )
    if draft.get("treatment"):
        from backend.clinical.treatment import structure

        structure(tx, draft["treatment"])
        from backend.clinical.progress import ensure

        ensure(p, draft["treatment"])
        p["lastTreatment"] = draft["treatment"]
    note = issue(tx, p, "Visit", dict(**draft, attested=True), actor, now)
    p["profile"].update(
        {key: draft[key] for key in ("history", "allergies", "current") if draft[key]}
    )
    p["findings"].extend(
        dict(**f, at=now.isoformat(), visit=note["id"]) for f in draft["teeth"]
    )
    issue(
        tx,
        p,
        "Summary",
        dict(
            visit=note["id"],
            tests=draft.get("tests", []),
            **(
                {
                    "treatmentPlan": draft["treatment"]["name"],
                    "plannedSittings": draft["treatment"]["sessions"],
                    "plannedProcedures": [
                        line["name"]
                        for line in draft["treatment"]["lines"]
                        if line["included"]
                    ],
                }
                if draft.get("treatment")
                else {}
            ),
            **{k: draft[k] for k in ("complaint", "assessment", "plan", "advice")},
        ),
        actor,
        now,
    )
    if rx:
        issue(
            tx,
            p,
            "Prescription",
            dict(
                visit=note["id"],
                rx=rx,
                advice=draft["advice"],
                manualReview=True,
                registration="DEMO ONLY" if demo else os.environ["REGISTRATION_NUMBER"],
            ),
            actor,
            now,
        )
    p["draft"] = None


def image_record(tx, p, d, actor, now):
    try:
        raw = base64.b64decode(string(d.get("image"), 725000), validate=True)
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"]) as im:
            require(
                im.width * im.height <= 12000000
                and not getattr(im, "is_animated", False),
                "Use a single image up to 12 megapixels.",
            )
            im.verify()
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"]) as im:
            im.load()
            mime = im.get_format_mimetype()
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(422, "Unreadable JPEG or PNG.")
    issue(
        tx,
        p,
        "Image",
        dict(caption=string(d.get("caption")), mime=mime, image=d["image"]),
        actor,
        now,
    )
