"""Read-only release checks. No patient or account reads. Never log response bodies."""

import argparse
import hashlib
import time
from datetime import datetime, timezone, UTC
from pathlib import Path

import google.auth
import requests
from google.auth.transport.requests import AuthorizedSession

PROJECT = "asyncclinicehr"
LOCATION = "asia-south1"
BASE = f"projects/{PROJECT}/locations/{LOCATION}"
ROOT = Path(__file__).resolve().parents[1]
ORIGINS = (
    "https://healthcare.asyncbros.in",
    "https://asyncclinic-phones-136071908493.asia-south1.run.app",
)


def check(ok, label):
    if not ok:
        raise SystemExit("Check failed: " + label)


def public(origin, compare):
    start = time.monotonic()

    def get(path, expected=200):
        response = requests.get(origin + path, timeout=30, allow_redirects=False)
        check(
            response.status_code == expected,
            f"{origin}{path} HTTP {response.status_code}",
        )
        return response

    result = get("/api/access")
    check(
        "no-store" in result.headers.get("Cache-Control", ""),
        "private response caching",
    )
    check(
        result.json() == {"release": "15.5", "staff_mfa": True}, "release and staff MFA"
    )
    get("/api/board", 401)
    if compare:
        for asset in ("app.js", "registration-tools.js", "app.css", "home.js", "sw.js"):
            local = (ROOT / "frontend" / "dist" / asset).read_bytes()
            served = get("/static/" + asset).content
            check(
                hashlib.sha256(local).digest() == hashlib.sha256(served).digest(),
                "asset mismatch " + asset,
            )
    print(origin, "OK", round(time.monotonic() - start, 2), "s")


def services():
    auth, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform.read-only"]
    )
    http = AuthorizedSession(auth)

    def metadata(url, fields):
        res = http.get(url, params={"fields": fields}, timeout=25)
        check(res.ok, f"metadata HTTP {res.status_code}")
        return res.json()

    for name in ("asyncclinic", "asyncclinic-phones"):
        service = metadata(
            "https://run.googleapis.com/v2/" + BASE + "/services/" + name,
            "trafficStatuses(revision,percent),template(scaling),invokerIamDisabled",
        )
        active = [r for r in service["trafficStatuses"] if r.get("percent")]
        check(len(active) == 1 and active[0]["percent"] == 100, "split traffic")
        scale = service["template"]["scaling"]
        check(
            scale.get("minInstanceCount", 0) == 0
            and scale.get("maxInstanceCount") == 1,
            "review scaling",
        )
        if name == "asyncclinic":
            check(not service.get("invokerIamDisabled"), "private IAM check")
            anonymous = requests.get(
                "https://asyncclinic-136071908493.asia-south1.run.app/api/access",
                timeout=20,
                allow_redirects=False,
            )
            check(anonymous.status_code == 403, "private endpoint")
        print(name, active[0]["revision"], "OK")
    db = metadata(
        "https://firestore.googleapis.com/v1/projects/"
        + PROJECT
        + "/databases/(default)",
        "deleteProtectionState",
    )
    check(
        db.get("deleteProtectionState") == "DELETE_PROTECTION_ENABLED",
        "database deletion protection",
    )
    job = metadata(
        "https://cloudscheduler.googleapis.com/v1/"
        + BASE
        + "/jobs/asyncclinic-reminders",
        "state,status(code),lastAttemptTime",
    )
    check(
        job["state"] == "ENABLED" and not job.get("status", {}).get("code"),
        "scheduler state",
    )
    last = datetime.fromisoformat(job["lastAttemptTime"])
    check((datetime.now(UTC) - last).total_seconds() < 900, "stale scheduler")
    print("Deletion protection and reminder job OK", last.isoformat())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Compare production with the local build.",
    )
    parser.add_argument(
        "--cloud",
        action="store_true",
        help="Require project credentials and check infrastructure.",
    )
    args = parser.parse_args()
    if args.cloud:
        services()
    for origin in ORIGINS:
        public(origin, args.compare)


if __name__ == "__main__":
    main()
