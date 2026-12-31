from contextlib import contextmanager
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from backend.auth.staff import authenticate
from backend.clinical import chart_review, dictation, forms
from backend.clinical.records import Batch, check, record_key, ref
from backend.clinical.service import audit
from backend.facilities.directory import DIRECTORY_KEY
from backend.features import policy as features
from backend.features.management import usage_key
from backend.infrastructure.tenants import cookie_name
from backend.scheduling import encounters
from backend.scheduling.queue import today

# An assistant request can wait over a minute for the provider. Two at a time leaves
# room for everyone else. The app holds the recording and asks again.
SLOTS = BoundedSemaphore(2)


@contextmanager
def assistant_slot():
    if not SLOTS.acquire(blocking=False):
        raise HTTPException(
            429,
            "The assistant is busy with other notes. Try again shortly or continue manually.",
            headers={"X-Assistant": "busy"},
        )
    try:
        yield
    finally:
        SLOTS.release()


def voice(store, cookie):
    router = APIRouter()

    def access(get, request, pid, review):
        tx = Batch(get)
        uid = request.headers.get("x-encounter")
        staff = authenticate(
            tx.get, request.cookies.get(cookie_name(cookie), ""), directory=bool(uid)
        )
        if tx.get("live", {}).get("outpatientV2"):
            check(uid, "Open the assigned consultation first.", 403)
            row = encounters.owned(tx, staff, uid, today(), pid)
            forms.privileged(tx, row, staff, today())
            plan = tx.get(DIRECTORY_KEY)
            check(
                not plan.get("pausedCare")
                and row["status"] == "In consultation"
                and not row.get("signed")
                and row.get("form", {}).get("voice")
                and forms.template(plan, row["service"])["voice"],
                "Voice unavailable for this visit.",
                403,
            )
            check(
                request.headers.get("x-draft", "")
                == (row.get("draft") or {}).get("id", "")
                and request.headers.get("x-intake", "0")
                == str(tx.get("intake-" + uid, {}).get("revision", 0)),
                "Draft or observations changed. Review again.",
            )
            tx.encounter = row
        else:
            check(staff["role"] == "Dentist" and not uid, "Dentist required.", 403)
        features.ensure(
            tx.get("live", {}),
            "ai.dictation",
            today(),
            getattr(tx, "encounter", {}).get("facility", ""),
        )
        p = tx.get(record_key(pid))
        check(p, "Chart unavailable.", 404)
        if uid:
            check(
                p["profile"] == row.get("profileBase"),
                "Shared history changed. Reconcile before using voice.",
            )
            p = dict(p, draft=row.get("draft"))
        check(dictation.permitted(p), "Record patient permission for AI processing first.", 403)
        check(dictation.enabled(), "Voice processing is disabled.", 503)
        if review:
            check(dictation.chart_enabled(), "History processing is disabled.", 403)
        return tx, staff, p

    def process(request, pid, raw=None, mime=None, data=None):
        with assistant_slot():
            return answer(request, pid, raw, mime, data)

    def answer(request, pid, raw, mime, data):
        review = data is not None

        def authorize(get, put):
            tx, staff, p = access(get, request, pid, review)
            instant = today()
            key = ("chartreviews-" if review else "dictations-") + str(instant.date())
            usage = tx.get(key, {"count": 0})
            if usage["count"] >= 30:
                raise HTTPException(429, "Clinic assistant limit reached for today.")
            case = None
            if review:
                check(
                    p["version"] == data.get("version"),
                    "Chart changed. Refresh and try again.",
                )
                check(
                    not p["draft"] or p["draft"]["owner"] == staff["id"],
                    "Another clinician owns the draft.",
                    403,
                )
                case = chart_review.context(tx, p, data, instant)
            from uuid import UUID, uuid4

            try:
                rid = UUID(request.headers.get("x-request-id") or str(uuid4())).hex
            except ValueError:
                raise HTTPException(422, "Invalid request identifier.")
            marker = "feature-ai-request-" + rid
            check(not tx.get(marker), "This request has already been submitted.")
            month = usage_key(instant)
            total = tx.get(month, {"count": 0})
            cap = features.current(tx.get("live", {}), instant)["limits"].get(
                "aiMonthly"
            )
            check(
                cap is None or total["count"] < cap,
                "Monthly assistant allowance reached.",
                429,
            )
            tx.put(marker, dict(month=month, at=instant.isoformat()))
            tx.put(month, dict(count=total["count"] + 1))
            usage["count"] += 1
            tx.put(key, usage)
            audit(
                tx,
                staff,
                "ai-chart-review" if review else "ai-dictation",
                pid,
                instant,
            )
            tx.flush(put)
            return (
                case,
                staff["id"],
                dictation.permission(p)["at"],
                {"name": p["name"], "dob": p.get("dob")},
                getattr(tx, "encounter", {}).get("form", {}),
                p["version"],
            )

        case, owner, granted, identity, form, version = store().run(authorize)
        result = (
            (chart_review.generate(case, form) if form else chart_review.generate(case))
            if review
            else dictation.analyse(
                raw,
                mime,
                redact=lambda text: chart_review.redact(text, identity),
                **({"form": form} if form else {}),
            )
        )

        def verify(get, put):
            _, staff, p = access(get, request, pid, review)
            check(
                owner == staff["id"]
                and granted == dictation.permission(p)["at"]
                and version == p["version"],
                "Permission changed. Try again.",
                403,
            )
            if review:
                check(
                    p["version"] == data.get("version"),
                    "The chart changed. Review again.",
                )

        store().run(verify)
        return result

    @router.post("/api/dictation")
    async def transcribe(request: Request):
        pid = ref(request.headers.get("x-chart", ""))
        raw = await request.body()
        mime = request.headers.get("content-type", "").split(";")[0].lower()
        return await run_in_threadpool(process, request, pid, raw, mime)

    @router.post("/api/clinical-options")
    def options(request: Request, data: dict):
        return process(request, ref(data.get("patient")), data=data)

    return router
