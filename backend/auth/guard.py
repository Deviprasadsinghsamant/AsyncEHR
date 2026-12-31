"""Bound unauthenticated work per instance and keep internal jobs off phone endpoints."""

import logging
import os
import time
from collections import Counter, deque
from ipaddress import ip_address, ip_network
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


class Shares:
    """Limit each visitor as well as the whole container, so one cannot use it all."""

    def __init__(self, each, total, seconds):
        self.each = each
        self.total = total
        self.seconds = seconds
        self.events = deque()
        self.counts = Counter()
        self.lock = Lock()

    def permit(self, source):
        now = time.monotonic()
        with self.lock:
            while self.events and self.events[0][0] <= now - self.seconds:
                _, old = self.events.popleft()
                self.counts[old] -= 1
                if not self.counts[old]:
                    del self.counts[old]
            if len(self.events) >= self.total or self.counts[source] >= self.each:
                return False
            self.events.append((now, source))
            self.counts[source] += 1
            return True


logins = Shares(18, 60, 60)
operations = Shares(180, 360, 60)

# Networks that carry Firebase Hosting traffic to Cloud Run. Hosting does not document
# this chain, so unknown entries fall back to a shared limit instead of being trusted.
GOOGLE = [
    ip_network(block)
    for block in (
        "64.233.160.0/19",
        "66.102.0.0/20",
        "66.249.64.0/19",
        "72.14.192.0/18",
        "74.125.0.0/16",
        "108.177.0.0/17",
        "142.250.0.0/15",
        "172.217.0.0/16",
        "173.194.0.0/16",
        "192.178.0.0/15",
        "209.85.128.0/17",
        "216.58.192.0/19",
        "216.239.32.0/19",
        "2001:4860::/32",
        "2404:6800::/32",
        "2607:f8b0::/32",
        "2800:3f0::/32",
        "2a00:1450::/32",
    )
]
# Published at https://api.fastly.com/public-ip-list
EDGE = [
    ip_network(block)
    for block in (
        "23.235.32.0/20",
        "43.249.72.0/22",
        "90.98.0.0/17",
        "90.98.128.0/18",
        "103.244.50.0/24",
        "103.245.222.0/23",
        "103.245.224.0/24",
        "104.156.80.0/20",
        "140.248.64.0/18",
        "140.248.128.0/17",
        "146.75.0.0/17",
        "151.101.0.0/16",
        "157.52.64.0/18",
        "167.82.0.0/17",
        "167.82.128.0/20",
        "167.82.160.0/20",
        "167.82.224.0/20",
        "172.111.64.0/18",
        "185.31.16.0/22",
        "199.27.72.0/21",
        "199.232.0.0/16",
        "2a04:4e40::/32",
        "2a04:4e42::/31",
        "2a04:4e44::/32",
    )
]
paths_seen = set()


def address(value):
    try:
        ip = ip_address(value.strip())
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def carrier(ip):
    """Say which known network an address belongs to, if any."""
    if not ip:
        return "unreadable"
    if any(ip in block for block in GOOGLE):
        return "google"
    return "edge" if any(ip in block for block in EDGE) else "visitor"


def visitor(request):
    """Name the caller for rate limits. Never use this address to grant access.

    Cloud Run appends the connecting address last, so a direct caller is always the
    last entry. When that is a Google front end, step back over the hosting networks
    to the nearest other address. Anything further left may be the caller's invention.
    """
    hops = ",".join(request.headers.getlist("x-forwarded-for")).split(",")[-6:]
    chain = [address(hop) for hop in hops]
    kinds = [carrier(ip) for ip in chain]
    ip = chain[-1]
    if kinds[-1] == "google":
        for hop, kind in zip(reversed(chain), reversed(kinds)):
            if kind not in ("google", "edge"):
                ip = hop or ip
                break
        # Record each new shape once, without addresses, so a change can be noticed.
        shape = " > ".join(kinds)
        if shape not in paths_seen and len(paths_seen) < 8:
            paths_seen.add(shape)
            logging.warning("Forwarding path: %s", shape)
    if not ip:
        return "unknown"
    # One IPv6 subscriber usually controls a whole /64.
    return str(ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)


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
            if path.endswith(("/login", "/activate", "/password", "/unlock"))
            else operations
        )
        if not rate.permit(visitor(request)):
            return JSONResponse(
                {"detail": "Please wait a minute and retry."},
                429,
                headers={"Retry-After": "60", "Cache-Control": "no-store"},
            )
