"""Carry the app's own cookies through Firebase Hosting, which forwards only __session.

Cookies keep their names, paths and lifetimes inside one HttpOnly envelope. Requests
sent directly to Cloud Run are untouched. Tokens are still verified by each route.
"""

import base64
import json
import os
import re
import time
from http.cookies import CookieError, SimpleCookie

ENVELOPE = "__session"
NAME = re.compile(r"[A-Za-z0-9_-]{1,80}")
VALUE = re.compile(r"[A-Za-z0-9._-]{1,512}")
PATH = re.compile(r"/[A-Za-z0-9/_-]{0,120}")
LIMIT = 3600


def public_origin():
    return os.getenv("CLINIC_PUBLIC_URL", "").rstrip("/")


def unpack(value, now):
    """Return only well-formed, unexpired entries as {(name, path): (value, expiry)}."""
    try:
        padded = value + "=" * (-len(value) % 4)
        rows = json.loads(base64.b64decode(padded, altchars=b"-_", validate=True))
        return {
            (name, path): (token, until)
            for name, path, token, until in rows
            if NAME.fullmatch(name)
            and name != ENVELOPE
            and PATH.fullmatch(path)
            and VALUE.fullmatch(token)
            and type(until) is int
            and until > now
        }
    except (ValueError, TypeError, RecursionError):
        return {}


def pack(jar):
    rows = sorted(
        ([name, path, token, until] for (name, path), (token, until) in jar.items()),
        key=lambda row: -row[3],
    )
    while True:
        raw = json.dumps(rows, separators=(",", ":")).encode()
        value = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        if len(value) <= LIMIT:
            return value
        rows.pop()  # Browsers drop oversized cookies. Lose the soonest to expire.


def applies(path, request_path):
    return (
        path == "/"
        or request_path == path
        or request_path.startswith(path.rstrip("/") + "/")
    )


def parse(header):
    # One malformed third-party cookie must not hide the others.
    result = {}
    for part in header.split(";"):
        name, sep, value = part.strip().partition("=")
        if sep:
            result.setdefault(name, value.strip('"'))
    return result


class SessionEnvelope:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        origin = public_origin()
        if scope["type"] != "http" or not origin:
            return await self.app(scope, receive, send)
        now = int(time.time())
        request_path = scope["path"]
        headers = scope["headers"]
        cookies = parse(
            "; ".join(v.decode("latin-1") for k, v in headers if k == b"cookie")
        )
        jar = unpack(cookies.pop(ENVELOPE, ""), now)
        if jar:
            # Longest path first, matching browser precedence.
            for (name, path), (token, _) in sorted(
                jar.items(), key=lambda item: -len(item[0][1])
            ):
                if applies(path, request_path):
                    cookies.setdefault(name, token)
            merged = "; ".join(f"{k}={v}" for k, v in cookies.items())
            scope = dict(
                scope,
                headers=[(k, v) for k, v in headers if k != b"cookie"]
                + ([(b"cookie", merged.encode("latin-1"))] if merged else []),
            )
        # Every route that sets a cookie is a POST, and browsers send Origin on those.
        hosted = any(k == b"origin" and v.decode("latin-1") == origin for k, v in headers)
        if not hosted:
            return await self.app(scope, receive, send)

        async def respond(message):
            if message["type"] == "http.response.start":
                kept, issued = [], []
                for k, v in message.get("headers", []):
                    (issued if k.lower() == b"set-cookie" else kept).append((k, v))
                if issued:
                    for _, raw in issued:
                        update(jar, raw.decode("latin-1"), now)
                    kept.append((b"set-cookie", envelope(jar, now).encode("latin-1")))
                    message = dict(message, headers=kept)
            await send(message)

        await self.app(scope, receive, respond)


def update(jar, header, now):
    try:
        parsed = SimpleCookie(header)
    except CookieError:
        return
    for name, item in parsed.items():
        key = (name, item["path"] or "/")
        age = int(item["max-age"] or 0)
        if item.value and age > 0:
            jar[key] = (item.value, now + age)
        else:
            jar.pop(key, None)


def envelope(jar, now):
    life = max((until for _, until in jar.values()), default=now) - now
    return (
        f"{ENVELOPE}={pack(jar) if jar else ''}; Max-Age={life}; Path=/; "
        "Secure; HttpOnly; SameSite=Strict"
    )
