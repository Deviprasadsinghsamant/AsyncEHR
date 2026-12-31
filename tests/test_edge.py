"""Sign-in through a stand-in for Firebase Hosting, which forwards only __session."""

import os
import time
import unittest
from unittest.mock import patch

import pyotp
from fastapi.testclient import TestClient

from backend.admin.enrollment import invite_owner
from backend.auth import edge
from backend.auth.staff import staff_key
from backend.infrastructure.tenants import OWNERS, scope
from tests import test_display, test_records
from tests.test_outpatient import BASE, CODE, fx

SITE = "https://healthcare.asyncbros.in"


class Hosting:
    """Drop every cookie but __session and present the Cloud Run host."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = []
            for k, v in scope["headers"]:
                if k == b"host":
                    v = b"testserver"
                if k == b"cookie":
                    v = b"; ".join(
                        c for c in v.split(b"; ") if c.startswith(b"__session=")
                    )
                    if not v:
                        continue
                headers.append((k, v))
            scope = dict(scope, headers=headers)
        await self.app(scope, receive, send)


def browser(origin=SITE):
    return TestClient(
        Hosting(fx.main.app), base_url=SITE, headers={**fx.H, "origin": origin}
    )


class Public(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, CLINIC_PUBLIC_URL=SITE)
        env.start()
        self.addCleanup(env.stop)


class StaffAndOwner(Public):
    def setUp(self):
        super().setUp()
        self.c = test_records.RecordTests()
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)

    def test_mfa_staff_and_owner_share_one_browser(self):
        phone, seed = "9000000021", pyotp.random_base32()

        def pair(get, put):
            put(staff_key(phone), dict(get(staff_key(phone)), totp=seed))

        fx.main.store.run(pair)
        token = "t" * 43
        invite_owner(
            scope(fx.main.store, OWNERS), "9000000031", "owner@example.com", token
        )
        with patch.dict(os.environ, PHONE_ACCESS="1"):
            c = browser()
            now = int(time.time())
            creds = dict(
                phone=phone, password=test_records.PASS, code=pyotp.TOTP(seed).at(now)
            )
            for origin in ("https://evil.example", "https://asyncbros.in", ""):
                r = browser(origin).post("/api/login", json=creds)
                self.assertEqual(r.status_code, 403)
            r = c.post("/api/login", json=creds)
            self.assertEqual(r.status_code, 200, r.text)
            cookie = r.headers["set-cookie"]
            self.assertTrue(cookie.startswith("__session="))
            self.assertEqual(len(r.headers.get_list("set-cookie")), 1)
            for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
                self.assertIn(flag, cookie)
            self.assertEqual(c.get("/api/board").status_code, 200)
            self.assertEqual(c.post("/internal/reminders").status_code, 404)

            args = dict(phone="9000000031", invite=token)
            r = c.post("/api/admin/activate", json=dict(args, action="prepare"))
            otp = pyotp.TOTP(r.json()["seed"])
            r = c.post(
                "/api/admin/activate",
                json=dict(
                    args, action="finish", password=test_records.PASS, code=otp.now()
                ),
            )
            self.assertEqual(r.status_code, 200, r.text)
            later = now + 60
            with patch("backend.auth.staff.time.time", return_value=later):
                r = c.post(
                    "/api/admin/login",
                    json=dict(
                        phone="9000000031",
                        password=test_records.PASS,
                        code=otp.at(later),
                    ),
                )
            self.assertEqual(r.status_code, 200, r.text)
            listing = c.post("/api/admin", json={"action": "list"})
            self.assertEqual(listing.status_code, 200, listing.text)
            self.assertEqual(c.get("/api/board").status_code, 200)
            # Signing out of one workspace must leave the other signed in.
            self.assertEqual(c.post("/api/logout", json={}).status_code, 200)
            self.assertEqual(c.get("/api/board").status_code, 401)
            listing = c.post("/api/admin", json={"action": "list"})
            self.assertEqual(listing.status_code, 200)

    def test_direct_cloud_run_address_is_unchanged(self):
        c = TestClient(fx.main.app, headers=fx.H)
        r = c.post(
            "/api/login", json=dict(phone="9000000021", password=test_records.PASS)
        )
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("__session", r.headers["set-cookie"])
        self.assertEqual(c.get("/api/board").status_code, 200)


class PatientAndScreen(test_display.DisplayTests):
    # Run only the hosted cases, not the inherited suite.
    test_economical_queue = None
    test_pairing_isolation_expiry_and_revocation = None

    def setUp(self):
        env = patch.dict(os.environ, CLINIC_PUBLIC_URL=SITE)
        env.start()
        self.addCleanup(env.stop)
        super().setUp()
        self.screen = browser()

    def test_patient(self):
        c = browser()
        r = c.post(
            BASE + "portal/login",
            json=dict(account="demo-patient", password="demo-visit-only"),
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = dict(action="view", request_id="0" * 32)
        self.assertEqual(c.post(BASE + "portal", json=body).status_code, 200)
        # A clinic's session is not valid at another clinic.
        self.assertEqual(c.post("/api/portal", json=body).status_code, 401)
        self.assertEqual(c.post(BASE + "portal/logout", json={}).status_code, 200)
        self.assertEqual(c.post(BASE + "portal", json=body).status_code, 401)

    def test_waiting_room_screen(self):
        self.post(self.a, "v2/display-settings", enabled=True, revision=1)
        pairing = dict(self.challenge(), revision=2)
        self.post(self.a, "v2/display-pairings", **pairing)
        self.assertTrue(self.post(self.screen, "v2/display-claims")["paired"])
        r = self.screen.get(self.route)
        self.assertEqual(r.status_code, 200, r.text)


class Envelope(unittest.TestCase):
    def test_paths_expiry_and_malformed_input(self):
        jar = {
            ("a", "/"): ("one", 200),
            ("tv", f"/c/{CODE}/api/v2/display"): ("two", 300),
        }
        value = edge.pack(jar)
        self.assertEqual(edge.unpack(value, 100), jar)
        self.assertEqual(list(edge.unpack(value, 250)), [("tv", list(jar)[1][1])])
        for bad in ("", "%%%", "e30", "bnVsbA", "W1sxLDJdXQ", "x" * 5000):
            self.assertEqual(edge.unpack(bad, 0), {})
        path = list(jar)[1][1]
        self.assertTrue(edge.applies(path, path + "/board"))
        self.assertFalse(edge.applies(path, path + "-devices"))

    def test_injection_and_size(self):
        for token in ("x; admin=1", "a\r\nb", "é"):
            packed = edge.pack({("a", "/"): (token, 9)})
            self.assertEqual(edge.unpack(packed, 0), {})
        big = {(f"n{i}", "/"): ("v" * 120, 1000 + i) for i in range(60)}
        value = edge.pack(big)
        self.assertLessEqual(len(value), edge.LIMIT)
        self.assertIn(("n59", "/"), edge.unpack(value, 0))


if __name__ == "__main__":
    unittest.main()
