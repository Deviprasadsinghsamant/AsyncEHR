"""Every API route must reject visitors, other clinics and the wrong kind of session."""

import re
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import pyotp
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.admin.enrollment import invite_owner
from backend.auth.staff import staff_key
from backend.demo_outpatient import CODE
from backend.infrastructure.tenants import OWNERS, key, scope
from backend.wards import rollout
from tests import test_outpatient
from tests.test_outpatient import BASE, fx

# Routes that answer without a session, each reviewed individually.
OPEN = {
    ("GET", "/api/access"),
    ("GET", "/api/push"),  # Public web push identifiers.
    ("GET", "/api/case-studies/{token}"),
    ("POST", "/api/activate"),
    ("POST", "/api/admin/activate"),
    ("POST", "/api/admin/login"),
    ("POST", "/api/login"),
    ("POST", "/api/logout"),
    ("POST", "/api/portal/login"),
    ("POST", "/api/portal/logout"),
    ("POST", "/api/v2/display/challenge"),
}
PATIENT = {
    "/api/portal",
    "/api/portal/privacy",
    "/api/portal/reports/{key}",
    "/api/v2/me/queue",
}
SCREEN = {"/api/v2/display-claims", "/api/v2/display/board"}


def endpoints(routes, prefix=""):
    for r in routes:
        if hasattr(r, "methods") and hasattr(r, "endpoint"):
            for method in r.methods - {"HEAD"}:
                yield method, prefix + r.path
        elif hasattr(r, "original_router"):
            yield from endpoints(r.original_router.routes, prefix)
        elif getattr(r, "routes", None):
            yield from endpoints(r.routes, prefix + getattr(r, "path", ""))


class Access(test_outpatient.Outpatient):
    # Reuse the two-clinic fixture without repeating its inherited scenarios.
    locals().update(
        {k: None for k in dir(test_outpatient.Outpatient) if k.startswith("test_")}
    )

    def setUp(self):
        super().setUp()
        # Hospital routes are off by default. Open that gate to reach their login check.
        gate = patch.object(rollout, "boundary")
        gate.start()
        self.addCleanup(gate.stop)

    def routes(self):
        found = {
            (m, p) for m, p in endpoints(fx.main.app.routes) if p.startswith("/api/")
        }
        self.assertGreater(len(found), 55)
        self.assertLessEqual(OPEN, found)
        return sorted(found - OPEN)

    def call(self, client, method, path, base):
        """Send a well-formed request, so only authorisation can reject it."""
        uid = uuid4().hex
        if path.startswith("/api/admin"):
            base = "/api/"
        url = base + re.sub(r"\{\w+\}", uid, path).removeprefix("/api/")
        if method == "GET":
            params = dict.fromkeys(("day", "start", "end"), self.day)
            params.update(facility=uid, service=uid, revision=1)
            return client.get(url, params=params)
        if path.startswith("/api/portal/reports/"):
            return client.post(
                url, content=b"%PDF-", headers={"content-type": "application/pdf"}
            )
        secret = "a" * 20
        common = dict(action="view", request_id=str(uuid4()), data={"facility": uid})
        queue = dict(request_id=str(uuid4()), version=0, action="finish", day=self.day)
        data = {
            "/api/admin": dict(action="list"),
            "/api/admin/password": dict(current=secret, password=secret + "b"),
            "/api/clinical-options": dict(patient=uid),
            "/api/command": queue,
            "/api/v2/desk/command": queue,
            "/api/portal/privacy": dict(action="export", password=secret),
            "/api/push": dict(device=uid, enabled=False),
            "/api/unlock": dict(password=secret),
            "/api/v2/directory": dict(
                request_id=str(uuid4()), revision=0, action="initialize"
            ),
            "/api/v2/directory/invite": dict(name="Example", phone="9000000177"),
            "/api/v2/directory/outpatient": dict(revision=1),
            "/api/v2/display-settings": dict(revision=1, enabled=True),
            "/api/v2/display-pairings": dict(
                code="00000000", name="TV", facility=uid, rooms={uid: "A"}, revision=1
            ),
            "/api/v2/encounters/{uid}": dict(
                revision=0, request_id=str(uuid4()), data={}
            ),
            "/api/v2/intakes/{uid}/observations": dict(common, revision=0),
        }.get(path, common)
        return client.post(url, json=data, headers={"x-chart": uid})

    def rejected(self, client, base, skip=(), allowed=(401,)):
        for method, path in self.routes():
            if path in skip:
                continue
            with self.subTest(f"{method} {path}"):
                r = self.call(client, method, path, base)
                self.assertIn(r.status_code, allowed, f"{path} {r.text[:200]}")

    def test_visitor(self):
        self.rejected(TestClient(fx.main.app, headers=fx.H), BASE)

    def test_forged_sessions(self):
        c = TestClient(fx.main.app, headers=fx.H)
        for name in ("clinic", "clinic_portal", "org_console"):
            for suffix in ("", "-" + CODE):
                c.cookies.set(name + suffix, "staff-" + "0" * 64 + "." + "x" * 43)
        self.rejected(c, BASE)

    def test_staff_session_from_another_clinic(self):
        # Present this clinic's valid cookie under the default clinic's cookie name.
        value = self.a.cookies["clinic-" + CODE]
        c = TestClient(fx.main.app, headers=fx.H)
        c.cookies.set("clinic", value)
        c.cookies.set("clinic_portal", value)
        c.cookies.set("org_console", value)
        self.rejected(c, "/api/")

    def test_patient_session_on_staff_routes(self):
        patient = self.login(account="demo-patient")
        value = patient.cookies["clinic_portal-" + CODE]
        for name in ("clinic-" + CODE, "org_console"):
            patient.cookies.set(name, value)
        self.rejected(patient, BASE, PATIENT)

    def test_staff_session_on_patient_and_owner_routes(self):
        value = self.a.cookies["clinic-" + CODE]
        self.a.cookies.set("clinic_portal-" + CODE, value)
        self.a.cookies.set("org_console", value)
        for method, path in self.routes():
            if path in PATIENT | SCREEN or path.startswith("/api/admin"):
                with self.subTest(path):
                    r = self.call(self.a, method, path, BASE)
                    self.assertIn(r.status_code, (401, 403), r.text[:200])

    def test_login_replies_do_not_reveal_accounts(self):
        def attempts(path, **who):
            c = TestClient(fx.main.app, headers=fx.H)
            return [
                (r.status_code, r.text)
                for r in (
                    c.post(path, json=dict(who, password="wrong-password-1"))
                    for _ in range(7)
                )
            ]

        for path, known, unknown in (
            (BASE + "login", dict(phone="9000000001"), dict(phone="9111111111")),
            (
                BASE + "portal/login",
                dict(account="demo-patient"),
                dict(account="nobody-here"),
            ),
        ):
            with self.subTest(path):
                replies = attempts(path, **known)
                self.assertEqual(replies, attempts(path, **unknown))
                self.assertEqual({code for code, _ in replies}, {401})
                # The correct password stays refused while the account is locked.
                r = TestClient(fx.main.app, headers=fx.H).post(
                    path, json=dict(known, password="demo-visit-only")
                )
                self.assertEqual((r.status_code, r.text), replies[0])

    def test_sign_out_everywhere(self):
        phone = dict(phone="9000000000")
        lost, here = self.login(**phone), self.login(**phone)
        others = self.b.get(BASE + "v2/support").status_code
        path = BASE + "v2/support"
        # An ordinary sign-out leaves the other devices alone.
        self.assertEqual(self.a.post(BASE + "logout", json={}).status_code, 200)
        self.assertEqual(lost.get(path).status_code, 200)
        r = here.post(BASE + "logout", json={"everywhere": True})
        self.assertEqual(r.status_code, 200, r.text)
        for client in (lost, here):
            self.assertEqual(client.get(path).status_code, 401)
        self.assertEqual(self.b.get(path).status_code, others)
        # Without a session it must not claim success.
        r = lost.post(BASE + "logout", json={"everywhere": True})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(lost.post(BASE + "logout").status_code, 200)

    def test_owner_recovery(self):
        owners = scope(fx.main.store, OWNERS)
        phone, email = "9000000041", "owner@example.com"
        first, second = "f" * 43, "s" * 43
        invite_owner(owners, phone, email, first)
        c = TestClient(fx.main.app, headers=fx.H)

        def enrol(invite, now):
            args = dict(phone=phone, invite=invite)
            r = c.post("/api/admin/activate", json=dict(args, action="prepare"))
            self.assertEqual(r.status_code, 200, r.text)
            otp = pyotp.TOTP(r.json()["seed"])
            r = c.post(
                "/api/admin/activate",
                json=dict(args, action="finish", password=fx.PASS, code=otp.now()),
            )
            self.assertEqual(r.status_code, 200, r.text)
            return enter(otp, now)

        def enter(otp, now):
            with patch("backend.auth.staff.time.time", return_value=now):
                return c.post(
                    "/api/admin/login",
                    json=dict(phone=email, password=fx.PASS, code=otp.at(now)),
                ).status_code

        now = int(time.time())
        self.assertEqual(enrol(first, now + 60), 200)
        listing = dict(action="list")
        self.assertEqual(c.post("/api/admin", json=listing).status_code, 200)
        before = owners.run(lambda get, put: get(staff_key(phone)))
        for wrong in (("9000000042", email), (phone, "other@example.com")):
            with self.assertRaises(HTTPException):
                invite_owner(owners, *wrong, second, recover=True)
        with self.assertRaises(HTTPException):
            invite_owner(owners, phone, email, second)
        self.assertEqual(c.post("/api/admin", json=listing).status_code, 200)

        invite_owner(owners, phone, email, second, recover=True)
        # The old session, password and authenticator stop working immediately.
        self.assertEqual(c.post("/api/admin", json=listing).status_code, 401)
        self.assertEqual(enter(pyotp.TOTP(before["totp"]), now + 120), 401)
        self.assertEqual(enrol(second, now + 180), 200)
        after = owners.run(lambda get, put: get(staff_key(phone)))
        self.assertEqual(after["id"], before["id"])
        self.assertNotEqual(after["totp"], before["totp"])

    def test_case_study_page_policy(self):
        token = "a" * 32
        row = dict(start="2026-01-01", end="2026-01-31", paid=1, partners=2)
        row["sites"] = [dict(active=1, scheduled=2, completed=3)]
        fx.main.store.run(
            lambda get, put: put(key(OWNERS, "pilot-public-" + token), row)
        )
        r = TestClient(fx.main.app).get("/api/case-studies/" + token)
        self.assertEqual(r.status_code, 200)
        policy = r.headers["content-security-policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertIn("style-src 'unsafe-inline'", policy)
        self.assertNotIn("<script", r.text)


if __name__ == "__main__":
    unittest.main()
