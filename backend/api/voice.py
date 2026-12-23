from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from backend.auth.staff import authenticate
from backend.clinical import chart_review, dictation
from backend.clinical.records import Batch, check, record_key, ref
from backend.clinical.service import audit
from backend.infrastructure.tenants import cookie_name
from backend.scheduling.queue import today


def voice(store, cookie):
    router = APIRouter()

    def access(get, request, pid, review):
        tx = Batch(get)
        staff = authenticate(tx.get, request.cookies.get(cookie_name(cookie), ""))
        check(staff["role"] == "Dentist", "Dentist required.", 403)
        p = tx.get(record_key(pid))
        check(p, "Chart unavailable.", 404)
        check(dictation.permitted(p), "Record patient permission for Groq first.", 403)
        check(dictation.enabled(), "Voice processing is disabled.", 503)
        if review:
            check(dictation.chart_enabled(), "History processing is disabled.", 403)
        return tx, staff, p

    def process(request, pid, raw=None, mime=None, data=None):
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
            usage["count"] += 1
            tx.put(key, usage)
            audit(
                tx,
                staff,
                "groq-chart-review" if review else "groq-dictation",
                pid,
                instant,
            )
            tx.flush(put)
            return (
                case,
                staff["id"],
                p["groqPermission"]["at"],
                {"name": p["name"], "dob": p.get("dob")},
            )

        case, owner, granted, identity = store().run(authorize)
        result = (
            chart_review.generate(case)
            if review
            else dictation.analyse(
                raw, mime, redact=lambda text: chart_review.redact(text, identity)
            )
        )

        def verify(get, put):
            _, staff, p = access(get, request, pid, review)
            check(
                owner == staff["id"] and granted == p["groqPermission"]["at"],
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
