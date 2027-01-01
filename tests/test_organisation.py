"""Cross-clinic authorisation, onboarding, intake, prescribing and catalogue regressions."""

import unittest
from unittest.mock import patch
from uuid import uuid4

import pyotp
from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from backend.scheduling.queue import today
from tests import test_records as fixtures


class Workflows(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.RecordTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.client = self.case.staff

    def command(self, action, status=200, **kwargs):
        board = self.client.get("/api/board").json()
        response = self.client.post(
            "/api/command",
            json=dict(
                request_id=str(uuid4()),
                day=board["today"],
                version=board["version"],
                action=action,
                **kwargs,
            ),
        )
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_staff_walkin_booking_and_chair(self):
        c = self.case
        doctor = self.client.cookies.get("clinic")
        c.login("Reception")
        self.command(
            "book",
            409,
            name="Family member",
            phone=c.person["phone"],
            target=c.date,
            time="09:30",
            age=24,
        )
        booking = self.command(
            "book",
            chart="new",
            name="Family member",
            phone=c.person["phone"],
            target=c.date,
            time="09:30",
            age=24,
        )
        self.command("walkin", 409, name="Family member", phone=c.person["phone"])
        result = self.command(
            "walkin",
            chart=booking["patient"],
            name="Family member",
            phone=c.person["phone"],
        )
        self.assertEqual(booking["patient"], result["patient"])
        self.assertNotEqual(c.pid, result["patient"])
        self.command("start", 403, id=result["record"])
        self.client.cookies.set("clinic", doctor, domain="testserver.local", path="/")
        self.command("start", id=result["record"])
        c.pid = result["patient"]
        self.assertEqual(c.view()["age"], 24)
        self.assertFalse(c.view()["dob"])
        self.command("return", id=result["record"])
        self.command("start", id=result["record"])
        self.command("leave", id=result["record"])
        self.assertFalse(self.client.get("/api/board").json()["active"])

    def test_distinct_chart_and_explicit_selection(self):
        c = self.case
        args = dict(name=c.person["name"], phone=c.person["phone"])
        other = self.command("walkin", chart="new", **args)
        self.command("leave", id=other["record"])
        self.command("walkin", 409, **args)
        self.command("walkin", 409, chart=uuid4().hex, **args)
        picked = self.command("walkin", chart=c.pid, **args)
        self.assertEqual(picked["patient"], c.pid)

    def test_tests_and_printable_document(self):
        c = self.case
        item = dict(
            name="Example scan",
            category="Imaging",
            kind="tests",
            alias="EX",
            revision=0,
        )
        c.op("catalogue-change", item)
        c.op("catalogue-change", dict(item, revision=1), 409)
        self.assertEqual(c.op("catalogue", version=-1)["tests"][0]["alias"], "EX")
        c.op(
            "save",
            dict(
                complaint="Test",
                tests=["Example scan", "Custom lab"],
                followUp="In two weeks",
            ),
        )
        result = c.op("sign", dict(draft=c.view()["draft"]["id"], reviewed=True))
        self.assertEqual(c.doc("Summary")["id"], result["documentId"])
        self.assertEqual(c.doc("Summary")["content"]["followUp"], "In two weeks")

    def test_signed_prescription_snapshot(self):
        c = self.case
        c.draft()
        draft = c.view()["draft"]
        draft["tests"] = ["Mock image"]
        for line in draft["rx"]:
            line["id"] = line["medicine"]["id"]
        c.op("save", draft)
        result = c.op(
            "sign", dict(draft=c.view()["draft"]["id"], reviewed=True, manual=True)
        )
        doc = c.doc("Prescription")
        self.assertEqual(doc["id"], result["documentId"])
        self.assertEqual(doc["content"]["tests"], ["Mock image"])
        self.assertEqual(doc["content"]["complaint"], "Example")
        self.assertNotIn("history", doc["content"])

    def test_owner_and_clinic_isolation(self):
        main = fixtures.main
        root = main.store
        bootstrap(root, "9000000077", "Org owner", fixtures.PASS)
        self.assertEqual(
            self.client.post("/api/admin", json={"action": "list"}).status_code, 401
        )
        owner = TestClient(main.app, headers=fixtures.H)
        self.assertEqual(
            owner.post(
                "/api/admin/login",
                json=dict(phone="9000000077", password=fixtures.PASS),
            ).status_code,
            200,
        )

        def manage(action, **payload):
            res = owner.post("/api/admin", json=dict(action=action, **payload))
            self.assertEqual(res.status_code, 200, res.text)
            return res.json()

        result = manage("create", name="Other clinic")
        code = result["selected"]
        base = "/c/" + code
        self.assertEqual(owner.get(base + "/care").status_code, 200)
        self.assertIn("/static/app.js", owner.get(base + "/").text)
        self.assertIn("/static/app.js", owner.get(base + "/desk").text)
        manifest = owner.get(base + "/manifest.webmanifest").json()
        self.assertEqual(manifest["start_url"], base + "/")
        self.assertEqual(manifest["scope"], base + "/")
        self.assertEqual(manifest["id"], base + "/")
        self.assertEqual(self.client.get(base + "/api/board").status_code, 401)
        self.assertEqual(
            owner.post(base + "/api/admin", json={"action": "list"}).status_code, 404
        )
        self.assertEqual(
            owner.get(base + "/portal.webmanifest").json()["start_url"],
            base + "/portal",
        )
        phone = "9000000021"
        team = manage(
            "invite", clinic=code, name="Clinic dentist", phone=phone, role="Dentist"
        )
        invited = team["team"][0]
        self.assertFalse(invited.get("directoryScope"))
        # A doctor can be invited as the person who runs the clinic. A nurse cannot.
        for number, role, scope in (
            ("9000000031", "Doctor", "*"),
            ("9000000032", "Nurse", None),
        ):
            more = manage(
                "invite",
                clinic=code,
                name="Clinic " + role,
                phone=number,
                role=role,
                directoryScope="*",
            )
            (row,) = [x for x in more["team"] if x["phone"] == number]
            self.assertEqual(row.get("directoryScope"), scope)
            manage("disable", clinic=code, id=row["id"], phone=number)
        manage(
            "prescriber",
            clinic=code,
            id=invited["id"],
            phone=phone,
            registration="EXAMPLE",
        )
        auth = dict(phone=phone, invite=team["invite"])
        session = TestClient(main.app, headers=fixtures.H)
        uri = base + "/api/activate"
        seed = session.post(uri, json=dict(auth, action="prepare")).json()["seed"]
        otp = pyotp.TOTP(seed)
        payload = dict(auth, action="finish", password=fixtures.PASS, code=otp.now())
        self.assertEqual(session.post(uri, json=payload).status_code, 200)
        self.assertEqual(session.post(uri, json=payload).status_code, 403)
        with patch(
            "backend.auth.staff.time.time", return_value=today().timestamp() + 35
        ):
            response = session.post(
                base + "/api/login",
                json=dict(
                    phone=phone,
                    password=fixtures.PASS,
                    code=otp.at(today().timestamp() + 35),
                ),
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(session.get("/api/board").status_code, 401)
        board = session.get(base + "/api/board").json()
        self.assertEqual(board["clinic"], "Other clinic")
        self.assertEqual(board["staff"]["registration"], "EXAMPLE")
        self.assertEqual(
            session.post(
                base + "/api/care",
                json=dict(
                    action="view", patient=self.case.pid, request_id=str(uuid4())
                ),
            ).status_code,
            404,
        )
        manage(
            "update", clinic=code, name="Other clinic", state="restricted", revision=1
        )
        self.assertEqual(session.get(base + "/api/board").json()["plan"], "restricted")
        manage("disable", clinic=code, id=invited["id"], phone=phone)
        self.assertEqual(session.get(base + "/api/board").status_code, 401)

    def test_live_owner_enrollment(self):
        import os

        from backend.admin.enrollment import invite_owner
        from backend.auth.staff import provision
        from backend.infrastructure.tenants import OWNERS, scope

        phone = "8240000001"
        email = "operator@example.org"
        token = uuid4().hex
        root = fixtures.main.store
        owners = scope(root, OWNERS)
        invite_owner(owners, phone, email, token)
        provision(root, phone, "Dentist", "Dentist", fixtures.PASS)
        url = "/api/admin"
        login = url + "/login"
        origin = "https://testserver"
        owner = TestClient(
            fixtures.main.app, base_url=origin, headers={**fixtures.H, "origin": origin}
        )
        args = dict(phone=phone, invite=token)
        with patch.dict(os.environ, PHONE_ACCESS="1"):
            self.assertEqual(
                owner.post(
                    "/api/activate", json=dict(args, action="prepare")
                ).status_code,
                403,
            )
            setup = url + "/activate"
            self.assertEqual(
                owner.post(
                    setup, json=dict(args, invite="wrong", action="prepare")
                ).status_code,
                403,
            )
            seed = owner.post(setup, json=dict(args, action="prepare")).json()["seed"]
            otp = pyotp.TOTP(seed)
            body = dict(args, action="finish", password=fixtures.PASS, code=otp.now())
            self.assertEqual(owner.post(setup, json=body).status_code, 200)
            self.assertEqual(owner.post(setup, json=body).status_code, 403)
            auth = dict(phone=email.upper(), password=fixtures.PASS)
            self.assertEqual(owner.post(login, json=auth).status_code, 401)
            now = today().timestamp() + 60
            with patch("backend.auth.staff.time.time", return_value=now):
                session = owner.post(login, json=dict(auth, code=otp.at(now)))
                self.assertEqual(session.status_code, 200, session.text)
                self.assertIn("Secure", session.headers["set-cookie"])
                self.assertEqual(
                    owner.post(url, json={"action": "list"}).status_code, 200
                )
                self.assertEqual(owner.get("/api/board").status_code, 401)
                copied = dict(owner.cookies)
                change = dict(current=fixtures.PASS, password=fixtures.PASS + "x")
                self.assertEqual(
                    owner.post(
                        url + "/password", json=dict(change, current="bad")
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    owner.post(url + "/password", json=change).status_code, 200
                )
                owner.cookies.update(copied)
                self.assertEqual(
                    owner.post(url, json={"action": "list"}).status_code, 401
                )
            with patch("backend.auth.staff.time.time", return_value=now + 60):
                updated = dict(phone=phone, code=otp.at(now + 60))
                self.assertEqual(
                    owner.post(
                        login, json=dict(updated, password=fixtures.PASS)
                    ).status_code,
                    401,
                )
                self.assertEqual(
                    owner.post(
                        login, json=dict(updated, password=change["password"])
                    ).status_code,
                    200,
                )

    def test_registration_once_and_frozen_directions(self):
        c = self.case
        sign = c.draft()
        med = c.view()["draft"]["rx"][0]["medicine"]["id"]
        order = dict(
            kind="medicines",
            presetFor=med,
            preset={"dose": "Sample", "timing": "Custom example"},
        )
        c.op("catalogue-change", dict(order, revision=1))
        self.assertEqual(
            c.op("catalogue", version=-1)["presets"][med]["dose"], "Sample"
        )
        fixtures.main.DEMO = False
        c.op("sign", dict(sign, registration="EX-123"))
        self.assertEqual(c.doc("Prescription")["content"]["registration"], "EX-123")
        self.assertEqual(c.doc("Prescription")["content"]["rx"][0]["dose"], "a")
        c.view()
        c.op("save", dict(complaint="Follow-up", rx=[dict(id=med, dose="Visit only")]))
        c.op("sign", dict(sign, draft=c.view()["draft"]["id"]))
        self.assertEqual(c.doc("Prescription")["content"]["registration"], "EX-123")
        self.assertEqual(
            c.op("catalogue", version=-1)["presets"][med]["dose"], "Sample"
        )
        c.op("catalogue-change", dict(order, revision=2, preset={}))
        self.assertNotIn(med, c.op("catalogue", version=-1)["presets"])
