import os
import secrets

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from backend.auth.staff import authenticate
from backend.clinical.records import Batch
from backend.clinical.service import audit, portal_actor, task
from backend.documents.reports import upload
from backend.notifications import delivery, reminders
from backend.scheduling.queue import today


def integrations(store, staff_cookie, patient_cookie):
    router = APIRouter()

    @router.post("/api/portal/reports/{key}")
    async def submit(request: Request, key: str):
        if request.headers.get("content-type", "").split(";")[0] not in (
            "application/pdf",
            "image/jpeg",
            "image/png",
        ):
            raise HTTPException(415, "Use PDF, JPEG or PNG.")
        return await run_in_threadpool(
            upload,
            store(),
            request.cookies.get(patient_cookie, ""),
            key,
            await request.body(),
            today,
            portal_actor,
            audit,
            task,
            reminders.notify,
        )

    @router.get("/api/push")
    def settings():
        return delivery.config()

    @router.post("/api/push")
    def register(request: Request, data: dict):
        portal = data.get("portal") is True
        cookie = request.cookies.get(patient_cookie if portal else staff_cookie, "")

        def commit(get, put):
            tx = Batch(get)
            now = today()
            actor = (
                portal_actor(tx, cookie, now)
                if portal
                else authenticate(tx.get, cookie)
            )
            reminders.bind(tx, actor, cookie, data, now)
            tx.flush(put)
            return {"ok": True}

        return store().run(commit)

    @router.post("/internal/reminders")
    def run(request: Request):
        secret = os.getenv("SCHEDULER_SECRET")
        if not secret or not secrets.compare_digest(
            secret, request.headers.get("x-job-secret", "")
        ):
            raise HTTPException(403)
        if not delivery.config():
            raise HTTPException(503)
        return reminders.dispatch(store(), today())

    return router
