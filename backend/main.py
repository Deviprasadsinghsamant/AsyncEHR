import json
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.api_core.exceptions import (
    Aborted,
    DeadlineExceeded,
    ResourceExhausted,
    ServiceUnavailable,
)
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.admin.organisation import routes as admin_routes
from backend.api.charts import charts
from backend.api.displays import displays
from backend.api.facilities import facilities
from backend.api.integrations import integrations
from backend.api.outpatient import outpatient
from backend.api.registration import registration
from backend.api.schedule import schedule
from backend.api.sessions import sessions
from backend.api.support import support
from backend.api.voice import voice
from backend.auth.edge import SessionEnvelope
from backend.auth.guard import external, guard
from backend.auth.jobs import desk
from backend.infrastructure.storage import LocalStore, configured_store
from backend.infrastructure.tenants import CODE, OWNERS, clinic, scope
from backend.scheduling.queue import (
    today,
)

WEB = Path(__file__).resolve().parents[1] / "frontend" / "dist"
CLOUD = bool(os.getenv("K_SERVICE"))
ADMIN = not external() or os.getenv("ADMIN_LOGIN") == "1"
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
    from backend.admin.owner import bootstrap
    from backend.auth.staff import staff_key
    from backend.clinical.dictation import configure_demo
    from backend.demo import seed, seed_directory
    from backend.demo_housekeeping import seed_housekeeping
    from backend.demo_outpatient import seed_parallel
    from backend.demo_pharmacy import seed_pharmacy
    from backend.demo_roster import seed_roster

    configure_demo()

    seed(store)
    seed_directory(store)
    seed_parallel(store)
    seed_pharmacy(store)
    seed_housekeeping(store)
    seed_roster(store)

    if not scope(store, OWNERS).run(lambda get, put: get(staff_key("9000000099"))):
        bootstrap(store, "9000000099", "Demo owner", "demo-owner-only")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
if not CLOUD:
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )


@app.exception_handler(Aborted)
@app.exception_handler(DeadlineExceeded)
@app.exception_handler(ServiceUnavailable)
@app.exception_handler(ResourceExhausted)
async def unavailable(request, exc):
    return JSONResponse(
        {
            "detail": "Storage temporarily unavailable. Check current records before retrying any change."
        },
        503,
        headers={"Retry-After": "15", "Cache-Control": "no-store"},
    )


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Avoid returning submitted passwords and patient fields in error details.
    return JSONResponse({"detail": "Check all required fields and formats."}, 422)


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.scope["path"]
    if path.startswith("/c/"):
        code, sep, rest = path[3:].partition("/")
        if (
            not CODE.fullmatch(code)
            or not sep
            or not (
                rest
                in (
                    "",
                    "desk",
                    "desk/settings",
                    "registration",
                    "nursing",
                    "wards",
                    "hospital",
                    "pharmacy",
                    "housekeeping",
                    "roster",
                    "diagnostics",
                    "bookings",
                    "transfers",
                    "safety",
                    "library",
                    "billing",
                    "display",
                    "care",
                    "portal",
                    "activate",
                    "manifest.webmanifest",
                    "portal.webmanifest",
                )
                or (rest.startswith("api/") and not rest.startswith("api/admin"))
            )
        ):
            return JSONResponse({"detail": "Unknown clinic route."}, 404)
        clinic.set(code)
        request.scope["path"] = "/" + rest
    else:
        clinic.set("")
    desk.set(
        request.headers.get("x-clinic-desk", "")[:20]
        if request.scope["path"].startswith(("/api/v2/operations", "/api/v2/pharmacy"))
        else ""
    )
    blocked = guard(request)
    if blocked is not None:
        return blocked

    if request.method == "POST" and (
        request.headers.get("x-clinic") != "1"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        return JSONResponse({"detail": "Use the clinic app."}, 403)
    if (
        CLOUD
        and request.method == "POST"
        and request.scope["path"].startswith("/api/")
        and not request.scope["path"].endswith("/logout")
        and request.headers.get("x-clinic-protocol") != "2"
    ):
        return JSONResponse(
            {
                "detail": "Update required. Reload AsyncEHR before continuing. No changes were saved."
            },
            426,
            headers={"Cache-Control": "no-store"},
        )
    if request.method == "POST":
        limit = (
            4194304
            if request.scope["path"].startswith("/api/portal/reports/")
            or request.scope["path"] == "/api/dictation"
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
            if request.scope["path"].startswith("/api/")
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
    if request.scope["path"].startswith(
        ("/display", "/api/v2/display", "/api/v2/me/queue")
    ):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        )
    if request.scope["path"].startswith("/api/case-studies/"):
        # One static page with its own style block and no scripts, images or forms.
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        )
    return response


@app.get("/display")
def display_screen():
    return FileResponse(WEB / "display.html")


@app.get("/api/access")
def access():
    return {"staff_mfa": external(), "release": "15.5"}


@app.get("/")
def index():
    # Existing clinic links at /c/{clinic}/ always open the staff desk.
    return FileResponse(WEB / ("index.html" if clinic.get() else "home.html"))


if ADMIN:

    @app.get("/admin")
    def admin():
        return FileResponse(WEB / "index.html")


@app.get("/hospital")
@app.get("/wards")
def hospital_workspace():
    from backend.wards.rollout import enabled

    if not enabled(DEMO):
        return JSONResponse({"detail": "Hospital services unavailable."}, 404)
    return FileResponse(WEB / "index.html")


@app.get("/desk")
@app.get("/registration")
@app.get("/desk/settings")
@app.get("/nursing")
@app.get("/diagnostics")
@app.get("/bookings")
@app.get("/transfers")
@app.get("/safety")
@app.get("/library")
@app.get("/pharmacy")
@app.get("/housekeeping")
@app.get("/roster")
@app.get("/billing")
@app.get("/activate")
@app.get("/care")
@app.get("/portal")
def workspace(request: Request):
    return FileResponse(
        WEB / ("portal.html" if request.url.path == "/portal" else "index.html")
    )


@app.get("/manifest.webmanifest")
@app.get("/portal.webmanifest")
def manifest(request: Request):
    path = request.url.path
    manifest = json.loads((WEB / path.lstrip("/")).read_text(encoding="utf8"))
    base = "/c/" + clinic.get() if clinic.get() else ""
    manifest.update(
        start_url=base
        + ("/" if base and path == "/manifest.webmanifest" else manifest["start_url"]),
        scope=base + manifest["scope"],
        id=base + manifest.get("id", manifest["start_url"]),
    )
    return JSONResponse(manifest, media_type="application/manifest+json")


@app.get("/sw.js")
def worker():
    return FileResponse(WEB / "sw.js", media_type="text/javascript")


app.add_middleware(GZipMiddleware, minimum_size=1100)
# Outermost, so tenant paths are still original when cookie paths are matched.
app.add_middleware(SessionEnvelope)


def get_store():
    return scope(store, clinic.get())


app.include_router(admin_routes(lambda: store, get_store, ADMIN, CLOUD))
app.include_router(facilities(get_store, SESSION_COOKIE))
app.include_router(outpatient(get_store, SESSION_COOKIE, lambda: DEMO, lambda: today()))
app.include_router(
    displays(get_store, SESSION_COOKIE, PORTAL_COOKIE, CLOUD, lambda: today())
)


app.include_router(voice(get_store, SESSION_COOKIE))
app.include_router(support(get_store, SESSION_COOKIE))
app.include_router(sessions(get_store, SESSION_COOKIE, PORTAL_COOKIE, CLOUD))
app.include_router(registration(get_store, SESSION_COOKIE))
app.include_router(schedule(get_store, SESSION_COOKIE, lambda: DEMO, lambda: today()))
app.include_router(
    charts(get_store, SESSION_COOKIE, PORTAL_COOKIE, lambda: DEMO, CLOUD)
)
app.include_router(integrations(get_store, SESSION_COOKIE, PORTAL_COOKIE))
app.mount("/static", StaticFiles(directory=WEB, check_dir=False), name="static")
