import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.api.charts import charts
from backend.api.integrations import integrations
from backend.api.schedule import schedule
from backend.api.sessions import sessions
from backend.api.voice import voice
from backend.auth.guard import external, guard
from backend.infrastructure.storage import LocalStore, configured_store
from backend.scheduling.queue import (
    today,
)

WEB = Path(__file__).resolve().parents[1] / "frontend" / "dist"
CLOUD = bool(os.getenv("K_SERVICE"))
DEMO = os.getenv("LOCAL_DEMO") == "1"
SESSION_COOKIE = "clinic_demo" if DEMO else "clinic"
PORTAL_COOKIE = SESSION_COOKIE + "_portal"
if external() and (DEMO or not CLOUD or not os.getenv("FIRESTORE_PROJECT")):
    raise RuntimeError("External access requires Cloud Run with Firestore.")
if external():
    SESSION_COOKIE = "__Host-clinic"
    PORTAL_COOKIE = "__Host-clinic-portal"
if DEMO and (os.getenv("FIRESTORE_PROJECT") or CLOUD):
    raise RuntimeError("Demo is restricted to isolated local storage.")
store = LocalStore("data/demo.sqlite3") if DEMO else configured_store()
if DEMO:
    from backend.clinical.dictation import configure_demo
    from backend.demo import seed

    configure_demo()

    seed(store)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
if not CLOUD:
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Avoid returning submitted passwords and patient fields in error details.
    return JSONResponse({"detail": "Check all required fields and formats."}, 422)


@app.middleware("http")
async def protect(request: Request, call_next):
    blocked = guard(request)
    if blocked is not None:
        return blocked

    if request.method == "POST" and (
        request.headers.get("x-clinic") != "1"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        return JSONResponse({"detail": "Use the clinic app."}, 403)
    if request.method == "POST":
        limit = (
            4194304
            if request.url.path.startswith("/api/portal/reports/")
            or request.url.path == "/api/dictation"
            else 850000
        )
        parts = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                return JSONResponse({"detail": "Upload is too large."}, 413)
            parts.append(chunk)
        request._body = b"".join(parts)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store"
            if request.url.path.startswith("/api/")
            else "no-cache",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' https://firebaseinstallations.googleapis.com https://fcmregistrations.googleapis.com; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        }
    )
    if CLOUD:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    response.headers["Permissions-Policy"] = (
        "camera=(), geolocation=(), microphone=(self)"
    )
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/api/access")
def access():
    return {"staff_mfa": external(), "release": "pilot-phone-1"}


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/care")
@app.get("/portal")
def workspace(request: Request):
    return FileResponse(
        WEB / ("portal.html" if request.url.path == "/portal" else "index.html")
    )


@app.get("/sw.js")
def worker():
    return FileResponse(WEB / "sw.js", media_type="text/javascript")


app.add_middleware(GZipMiddleware, minimum_size=1100)


def get_store():
    return store


app.include_router(voice(get_store, SESSION_COOKIE))
app.include_router(sessions(get_store, SESSION_COOKIE, PORTAL_COOKIE, CLOUD))
app.include_router(schedule(get_store, SESSION_COOKIE, lambda: DEMO, lambda: today()))
app.include_router(
    charts(get_store, SESSION_COOKIE, PORTAL_COOKIE, lambda: DEMO, CLOUD)
)
app.include_router(integrations(get_store, SESSION_COOKIE, PORTAL_COOKIE))
app.mount("/static", StaticFiles(directory=WEB, check_dir=False), name="static")
