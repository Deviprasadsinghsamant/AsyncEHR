"""Doctor-requested, single-use report submissions. The original never enters Firestore."""

import hashlib
import json
import os
import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from backend.clinical.records import (
    Batch,
    as_date,
    check,
    find,
    issue,
    record_key,
    ref,
    require,
    string,
)

MAX_UPLOAD = 4 * 1024**2
RENDER_SLOT = threading.BoundedSemaphore(1)


def request_report(p, d, actor, now):
    due = as_date(d.get("due"))
    require(
        now.date() <= due <= now.date() + timedelta(days=90),
        "Choose a deadline within 90 days.",
    )
    request = dict(
        id=uuid4().hex,
        doctor=actor["id"],
        requestedBy=actor["name"],
        at=now.isoformat(),
        label=string(d.get("label"), 120),
        instructions=string(d.get("instructions", ""), 500, True),
        due=str(due),
        status="Requested",
    )
    p.setdefault("reports", []).insert(0, request)
    return request


def pending(p, key, now):
    item = find(p.get("reports", []), ref(key))
    check(item["status"] == "Requested", "This request is no longer open.")
    check(
        as_date(item["due"]) >= now.date(),
        "This request expired. Ask the doctor to request it again.",
    )
    return item


def change_report(p, d, actor, now, action):
    item = find(p.get("reports", []), ref(d.get("id")))
    if action == "cancel-report":
        check(item["status"] == "Requested", "This request is no longer open.")
        item.update(
            status="Cancelled", cancelled=now.isoformat(), cancelledBy=actor["id"]
        )
    else:
        check(item["status"] == "Submitted", "This upload has already been reviewed.")
        require(
            d.get("decision") in ("Reviewed", "Rejected"), "Select a review decision."
        )
        item.update(
            status=d["decision"],
            reply=string(d.get("reply"), 500),
            reviewed=now.isoformat(),
            reviewer=actor["id"],
        )
    return item


def render_report(raw):
    require(0 < len(raw) <= MAX_UPLOAD, "Choose a file up to 4 MiB.")
    check(
        RENDER_SLOT.acquire(blocking=False),
        "Another report is being processed. Retry shortly.",
        429,
    )
    try:
        # Do not pass Firebase, application or other environment secrets into the helper.
        env = {
            k: os.environ[k]
            for k in ("SYSTEMROOT", "WINDIR", "LANG")
            if k in os.environ
        }
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(Path(__file__).with_name("report_render.py")),
            ],
            input=raw,
            capture_output=True,
            timeout=14,
            env=env,
        )
        require(
            result.returncode == 0 and 0 < len(result.stdout) < 4100000,
            "Use an unencrypted PDF (1–5 pages), JPEG or PNG. File may be damaged or too large to render.",
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(
            422, "This file took too long to open. Ask for a simpler copy."
        )
    finally:
        RENDER_SLOT.release()


def upload(store, cookie, key, raw, now, actor_for, audit, add_task, notify):
    """Check twice so revocation, expiry or a concurrent submit wins during rendering."""
    ref(key)
    fingerprint = hashlib.sha256(raw).hexdigest()

    def authorize(tx, instant):
        actor = actor_for(tx, cookie, instant)
        from backend.features import policy as features

        features.ensure(tx.get("live", {}), "patient.upload_requested", instant)
        check(
            actor["scope"] == "Patient",
            "Only the patient can submit a requested report.",
            403,
        )
        p = tx.get(record_key(actor["patient"]))
        check(p, "Chart unavailable.", 404)
        item = find(p.get("reports", []), key)
        duplicate = (
            item["status"] == "Submitted"
            and item.get("submittedBy") == actor["id"]
            and item.get("digest") == fingerprint
        )
        if not duplicate:
            pending(p, key, instant)
        return actor, p, item, duplicate

    if store.run(lambda get, put: authorize(Batch(get), now())[-1]):
        return {"status": "Submitted"}
    rendered = render_report(raw)

    def commit(get, put):
        tx = Batch(get)
        instant = now()
        actor, p, item, duplicate = authorize(tx, instant)
        if duplicate:
            return {"status": "Submitted"}
        sizes = []
        for index, page in enumerate(rendered["pages"]):
            pieces = [page[i : i + 700000] for i in range(0, len(page), 700000)]
            for part, blob in enumerate(pieces):
                tx.put(f"report-{key}-{index}-{part}", {"body": blob})
            sizes.append(len(pieces))
        meta = issue(
            tx,
            p,
            "Report",
            dict(
                request=key,
                caption=item["label"],
                pieces=sizes,
                format=rendered["kind"],
                digest=fingerprint,
            ),
            actor,
            instant,
        )
        item.update(
            status="Submitted",
            submitted=instant.isoformat(),
            submittedBy=actor["id"],
            document=meta["id"],
            digest=fingerprint,
            pages=len(sizes),
        )
        task = add_task(
            tx,
            p,
            {"kind": "Report received", "text": item["label"]},
            {"id": actor["id"], "role": "Submission"},
            instant,
        )
        item["task"] = task["id"]
        if item.get("order"):
            from backend.operations import diagnostics

            order = tx.get("order-" + item["order"])
            check(
                order and order["patient"] == p["id"] and order["status"] == "External",
                "Order changed. Contact the clinic.",
            )
            task["order"] = order["id"]
            order["uploadDue"] = diagnostics.review_due(tx, order, instant)
            diagnostics.save(
                tx,
                order,
                dict(id=actor["id"], name="Patient"),
                instant,
                "report-upload",
            )
            diagnostics.alert(tx, order, instant)
        else:
            notify(
                tx,
                "staff-" + item["doctor"] if item.get("doctor") else "doctor",
                "incoming",
                instant,
            )
        p["version"] += 1
        tx.put(record_key(p["id"]), p)
        audit(tx, actor, "report-submitted", p["id"], instant, key)
        tx.flush(put)
        return {"status": "Submitted"}

    return store.run(commit)


def pages(tx, doc):
    payload = doc["content"]
    key = ref(payload["request"])
    return [
        "".join(tx.get(f"report-{key}-{i}-{part}")["body"] for part in range(count))
        for i, count in enumerate(payload["pieces"])
    ]
