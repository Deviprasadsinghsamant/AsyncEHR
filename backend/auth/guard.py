"""Bound unauthenticated work per instance and keep internal jobs off phone endpoints."""

import os
import time
from collections import deque
from threading import Lock

from fastapi.responses import JSONResponse

from backend.auth.edge import public_origin


def external():
    return os.getenv("PHONE_ACCESS") == "1"


class Throttle:
    def __init__(self, limit, seconds):
        self.events = deque()
        self.lock = Lock()
        self.limit = limit
        self.seconds = seconds

    def permit(self):
        now = time.monotonic()
        with self.lock:
            while self.events and self.events[0] <= now - self.seconds:
                self.events.popleft()
            if len(self.events) >= self.limit:
                return False
            self.events.append(now)
            return True


logins = Throttle(18, 60)
operations = Throttle(180, 60)


def guard(request):
    path = request.url.path
    if not external():
        return None
    if path.startswith("/internal"):
        return JSONResponse({"detail": "Unavailable."}, 404)
    if request.method == "POST":
        origin = request.headers.get("origin")
        # Firebase Hosting forwards the Cloud Run host, so name the public site explicitly.
        if not origin or origin not in (
            "https://" + request.headers.get("host", ""),
            public_origin(),
        ):
            return JSONResponse({"detail": "Use the secure clinic site."}, 403)
    if path.startswith("/api/"):
        rate = (
            logins
            if path.endswith(("/login", "/activate", "/password"))
            else operations
        )
        if not rate.permit():
            return JSONResponse(
                {"detail": "Please wait a minute and retry."},
                429,
                headers={"Retry-After": "60", "Cache-Control": "no-store"},
            )
