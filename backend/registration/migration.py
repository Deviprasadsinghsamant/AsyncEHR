"""Preview-only until a staged batch passes a fresh, atomic comparison."""

import json
from copy import deepcopy
from uuid import uuid4

from fastapi import HTTPException

from backend.auth.staff import digest
from backend.clinical.records import (
    Batch,
    as_date,
    check,
    issue,
    phone_index,
    record_key,
    register,
    require,
    rows,
    string,
)
from backend.operations.common import listing, publish
from backend.scheduling.queue import phone_number

from .identity import answers, apply, config, person, similar, summary

LIMIT = 20
JOBS = "registration-staged"


def mapping(source, external):
    return "registration-source-" + digest(
        json.dumps([source.casefold(), external.casefold()])
    )


def normalize(tx, row, now, actor):
    name = " ".join(string(row.get("name"), 80).split())
    require(any(c.isalpha() for c in name), "Invalid name.")
    dob = string(row.get("dob", ""), 10, True)
    if dob:
        day = as_date(dob)
        require(day.year >= 1900 and day <= now.date(), "Invalid birth date.")
        dob = str(day)
    age = str(row.get("age", "")).strip()
    require(
        not age or (age.isdecimal() and len(age) <= 3 and int(age) <= 125),
        "Invalid age.",
    )
    require(not (dob and age), "Provide date of birth or age.")
    note = string(row.get("summary", ""), 2000, True)
    visit_date = string(row.get("visit_date", ""), 10, True)
    if note:
        require(
            actor["role"] in ("Dentist", "Doctor"),
            "Clinical imports require an authorised clinician.",
        )
        require(as_date(visit_date) <= now.date(), "Check the original visit date.")
    require(not visit_date or note, "Add a historical summary or remove its date.")
    fields = row.get("fields", [])
    require(isinstance(fields, list) and len(fields) <= 8, "Invalid fields.")
    return {
        "name": name,
        "phone": phone_number(string(row.get("phone"), 24)),
        "external_id": string(row.get("external_id"), 72),
        "dob": dob,
        "age": int(age) if age else None,
        "summary": note,
        "visit_date": visit_date,
        "fields": fields,
        "revision": row.get("revision"),
    }


def preview(tx, d, actor, now):
    source = string(d.get("source"), 50)
    raw = rows(d.get("rows"), LIMIT)
    require(raw, "Supply at least one row.")
    result = []
    keys = set()
    for i, row in enumerate(raw):
        item = {"index": i, "status": "invalid", "choices": [], "error": ""}
        result.append(item)
        try:
            require(isinstance(row, dict), "Invalid row.")
            v = normalize(tx, row, now, actor)
            mid = mapping(source, v["external_id"])
            require(mid not in keys, "Repeated external ID in this batch.")
            keys.add(mid)
            item.update(row=v, sourceKey=mid)
        except HTTPException as e:
            item["error"] = e.detail
    valid = [x for x in result if "row" in x]
    tx.prefetch(
        list(
            {k for x in valid for k in (x["sourceKey"], phone_index(x["row"]["phone"]))}
        )
    )
    seen = set()
    frequencies = {}
    for item in valid:
        mobile = item["row"]["phone"]
        frequencies[mobile] = frequencies.get(mobile, 0) + 1
    for item in valid:
        v = item["row"]
        mapped = tx.get(item["sourceKey"])
        if mapped:
            item.update(status="imported", error="Source ID already migrated.")
            continue
        key = (v["phone"], v["name"].casefold())
        if key in seen:
            item.update(error="Repeated name and phone. Reconcile in a separate batch.")
            continue
        seen.add(key)
        index = tx.get(phone_index(v["phone"]), {}).get("people", [])
        item["choices"] = [
            summary(p)
            for p in index
            if not p.get("duplicateOf")
            and not (v["dob"] and p["dob"] and v["dob"] != p["dob"])
        ]
        item["status"] = "review" if index or frequencies[v["phone"]] > 1 else "new"
        item["similar"] = any(similar(p["name"], v["name"]) for p in index)
        try:
            answers(tx, v)
        except HTTPException as e:
            item["createError"] = e.detail
            if not item["choices"]:
                item.update(status="invalid", error=e.detail)
    signature = digest(
        json.dumps([source, config(tx)["revision"], result], sort_keys=True)
    )
    return {"rows": result, "source": source, "signature": signature}


def decisions(report, values):
    require(
        isinstance(values, list) and len(values) == len(report["rows"]),
        "Review each row.",
    )
    used = set()
    for item, pick in zip(report["rows"], values):
        if pick == "skip":
            continue
        require(
            item["status"] in ("new", "review"),
            "Skip invalid or previously imported rows.",
        )
        if pick == "new":
            require(
                not item.get("createError"),
                item.get("createError", "Check extra fields."),
            )
        else:
            require(
                any(x["id"] == pick for x in item["choices"]),
                "Select a chart or skip each conflict.",
            )
            require(
                pick not in used, "Review multiple source IDs for one chart separately."
            )
            used.add(pick)
    require(any(pick != "skip" for pick in values), "Select a row to migrate.")


def staged(tx, d, actor, now, action):
    if action == "import-history":
        from backend.clinical.records import integer

        return listing(
            tx, "registration-import-log", integer(d.get("page", -1), 10000000, -1)
        )
    jobs = tx.get(JOBS, {})
    if action == "preview":
        return preview(tx, d, actor, now)
    if action == "stage":
        report = preview(tx, d, actor, now)
        check(
            report["signature"] == d.get("signature"), "Matches changed. Preview again."
        )
        decisions(report, d.get("picks"))
        check(len(jobs) < 15, "Resolve existing staged batches first.")
        key = uuid4().hex
        jobs[key] = {
            "source": report["source"],
            "count": len(report["rows"]),
            "by": actor["id"],
            "at": now.isoformat(),
        }
        tx.put(
            "registration-stage-" + key,
            {
                "by": actor["id"],
                "rows": d["rows"],
                "source": report["source"],
                "signature": report["signature"],
                "picks": d["picks"],
            },
        )
        tx.put(JOBS, jobs)
        return {"batch": key}
    key = string(d.get("batch"), 32)
    check(key in jobs and jobs[key]["by"] == actor["id"], "Batch unavailable.", 403)
    address = "registration-stage-" + key
    batch = tx.get(address)
    if action == "rehearse":
        # Isolate all mutations, including cached records already read by the request.
        simulated = Batch(lambda name: deepcopy(tx.get(name)))
        result = staged(simulated, d, actor, now, "commit")
        simulated.flush(lambda key, value: None)
        jobs[key]["rehearsal"] = {**result, "at": now.isoformat()}
        tx.put(JOBS, jobs)
        return result
    if action == "discard":
        result = {"discarded": True}
    else:
        report = preview(tx, batch, actor, now)
        check(
            report["signature"] == batch["signature"],
            "Data changed. Discard the staging copy and preview again.",
        )
        decisions(report, batch["picks"])
        if action == "resume":
            return dict(**report, picks=batch["picks"], batch=key)
        check(
            action == "commit" and d.get("signature") == report["signature"],
            "Review this batch first.",
        )
        result = {"created": 0, "linked": 0, "skipped": 0, "summaries": 0}
        for item, pick in zip(report["rows"], batch["picks"]):
            if pick == "skip":
                result["skipped"] += 1
                continue
            v = item["row"]
            if pick == "new":
                p = register(tx, v, actor, now, distinct=True)
                apply(tx, p, v)
                p["importSource"] = report["source"]
                result["created"] += 1
            else:
                p = person(tx, pick)
                check(
                    p["phone"] == v["phone"] and not p.get("duplicateOf"),
                    "Review identity again.",
                )
                result["linked"] += 1
            if v["summary"]:
                issue(
                    tx,
                    p,
                    "Imported summary",
                    {
                        "source": report["source"],
                        "visitDate": v["visit_date"],
                        "summary": v["summary"],
                    },
                    actor,
                    now,
                )
                p["version"] += 1
                result["summaries"] += 1
            tx.put(record_key(p["id"]), p)
            tx.put(
                item["sourceKey"],
                {
                    "batch": key,
                    "patient": p["id"],
                    "by": actor["id"],
                    "at": now.isoformat(),
                },
            )
    receipt = {
        "id": key,
        "by": actor["name"],
        "at": now.isoformat(),
        "source": batch["source"],
        "rows": len(batch["rows"]),
        "result": result,
        "rehearsed": bool(jobs[key].get("rehearsal")),
    }
    publish(tx, "registration-import-log", {"id": key}, receipt)
    del jobs[key]
    tx.put(JOBS, jobs)
    tx.put(
        address,
        {
            "result": result,
            "at": now.isoformat(),
            "by": actor["id"],
            "source": batch["source"],
        },
    )
    return result
