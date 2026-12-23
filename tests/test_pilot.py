"""Private test cases with no live Groq, Cloud Run or Firestore calls."""

import json
import os
import time
from unittest import TestCase
from unittest.mock import patch

import pyotp
from fastapi.testclient import TestClient

from backend import main
from backend.admin.import_catalogue import import_pending
from backend.auth.staff import staff_key
from backend.clinical import dictation
from tests import test_records


class PilotTests(TestCase):
    def setUp(self):
        self.c = test_records.RecordTests()
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)

    def test_minimal_medicine_and_visit(self):
        c = self.c
        c.op("catalogue-change", dict(kind="medicines", revision=0, name="Example"))
        med = c.op("catalogue", version=-1)["medicines"][0]
        self.assertTrue(med["active"])
        self.assertFalse(med["route"])
        for name in ("   ", ""):
            c.op("catalogue-change", dict(kind="medicines", revision=1, name=name), 422)
        c.op("save", {"complaint": " "})
        draft = c.view()["draft"]["id"]
        c.op("sign", dict(draft=draft, reviewed=True), 422)
        c.op("save", {"complaint": "Example complaint", "tests": ["Test item"]})
        draft = c.view()["draft"]["id"]
        c.op("sign", dict(draft=draft, reviewed=True))
        self.assertEqual(c.doc("Visit")["content"]["tests"], ["Test item"])
        self.assertEqual(c.doc("Summary")["content"]["complaint"], "Example complaint")
        c.login("Reception")
        self.assertFalse(c.view()["timeline"])

    def test_reference_medicines_inactive(self):
        c = self.c
        self.assertEqual(import_pending(main.store, True)["pending"], 200)
        self.assertEqual(import_pending(main.store, True)["added"], 0)
        m = c.op("catalogue", version=-1)["medicines"][0]
        c.op("save", {"rx": [{"id": m["id"]}]}, 409)
        d = dict(kind="medicines", revision=1, activate=m["id"])
        c.op("catalogue-change", d, 422)
        c.op("catalogue-change", dict(d, verified=True))
        self.assertEqual(
            sum(x["active"] for x in c.op("catalogue", version=-1)["medicines"]), 1
        )

    def test_book_published_only(self):
        c = self.c
        c.invite()
        day = {"day": c.date}
        self.assertEqual(c.op("availability", day, portal=True)["slots"], [])
        opening = dict(
            day,
            time="10:00",
            end="11:30",
            dentist="Test Dentist",
            duration=30,
            revision=0,
        )
        c.op("reserve", opening, 409, True)
        c.op("publish", opening, 403, True)
        c.op("publish", opening)
        c.op("publish", opening, 409)
        slots = c.op("availability", day, portal=True)
        self.assertEqual(set(slots), {"day", "slots"})
        self.assertEqual(len(slots["slots"]), 3)
        c.op("reserve", dict(opening, duration=90), 409, True)
        c.op("reserve", dict(opening, phone="9999999999", name="Wrong"), portal=True)
        chart = c.view(True)
        self.assertEqual(chart["appointments"][0]["dentist"], "Test Dentist")
        self.assertEqual(
            c.staff.get("/api/board?day=" + c.date).json()["appointments"][0]["name"],
            c.person["name"],
        )
        c.op("reserve", opening, 409, True)
        c.op("publish", dict(day, withdraw="10:30", revision=1))
        self.assertEqual(
            [s["time"] for s in c.op("availability", day, portal=True)["slots"]],
            ["11:00"],
        )
        c.invite("Billing")
        c.op("availability", day, 403, True)
        c.op("reserve", opening, 403, True)

    def test_staff_appointment_blocks_online(self):
        c = self.c
        c.invite()
        d = dict(day=c.date, time="10:00", duration=30, dentist="Test")
        c.login("Reception")
        c.op("publish", dict(d, end="11:00", revision=0))
        c.op("book", dict(day=c.date, time="10:15", duration=30, visit="Existing"))
        self.assertEqual(
            c.op("availability", {"day": c.date}, portal=True)["slots"], []
        )

    def test_dictation_does_not_order(self):
        c = self.c
        payload = dict(
            content=b"0" * 100, headers={"X-Chart": c.pid, "Content-Type": "audio/webm"}
        )
        self.assertEqual(c.staff.post("/api/dictation", **payload).status_code, 403)
        payload["headers"]["X-Dictation-Consent"] = "confirmed"
        with (
            patch.dict(os.environ, GROQ_API_KEY="test-only", GROQ_APPROVED="yes"),
            patch.object(dictation, "call") as send,
        ):
            self.assertEqual(c.staff.post("/api/dictation", **payload).status_code, 403)
            c.op("groq-permission", dict(enabled=True, scope=dictation.scope()))
            payload["headers"].pop("X-Dictation-Consent")
            fields = {k: "" for k in dictation.FIELDS}
            draft = dict(
                fields,
                complaint="Example",
                medicines=["Example medicine"],
                tests=["Example test"],
                imaging=["Example scan"],
            )
            send.side_effect = [
                {"text": "Example. Consider Example test."},
                {"choices": [{"message": {"content": json.dumps(draft)}}]},
            ]
            r = c.staff.post("/api/dictation", **payload)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["fields"], {"complaint": "Example"})
            self.assertEqual(r.json()["medicines"], [])
            self.assertEqual(r.json()["tests"], ["Example test"])
            self.assertFalse(c.view()["draft"])
            self.assertEqual(r.json()["imaging"], [])
            self.assertEqual(send.call_count, 2)
            c.login("Reception")
            self.assertEqual(c.staff.post("/api/dictation", **payload).status_code, 403)
            self.assertEqual(send.call_count, 2)

    def test_clinic_rules(self):
        c = self.c
        c.op("catalogue-change", dict(kind="medicines", name="Fictional", revision=0))
        item = c.op("catalogue", version=-1)["medicines"][0]
        rule = dict(
            kind="protocols",
            phrase="Synthetic case",
            medicine=item["id"],
            test="Test only",
            revision=1,
            basis="Clinic policy",
        )
        c.op("catalogue-change", rule, 422)
        c.op("catalogue-change", dict(rule, verified=True))
        saved = c.op("catalogue", version=-1)["protocols"][0]
        self.assertEqual(saved["medicine"], item["id"])
        self.assertIsNone(c.view()["draft"])
        c.login("Reception")
        c.op("catalogue-change", dict(rule, verified=True, revision=2), 403)

    def test_phone_access_mfa_and_origin(self):
        seed = pyotp.random_base32()
        phone = "9000000021"
        key = staff_key(phone)

        def pair(get, put):
            user = get(key)
            user["totp"] = seed
            put(key, user)

        with patch.dict(os.environ, PHONE_ACCESS="1"):
            client = TestClient(
                main.app, base_url="https://testserver", headers=test_records.H
            )
            creds = {"phone": phone, "password": test_records.PASS}
            self.assertEqual(client.post("/api/login", json=creds).status_code, 403)
            client.headers.update({"origin": "https://testserver"})
            self.assertEqual(client.post("/api/login", json=creds).status_code, 401)
            self.assertEqual(client.post("/internal/reminders").status_code, 404)
            main.store.run(pair)
            self.assertEqual(client.post("/api/login", json=creds).status_code, 401)
            instant = int(time.time())
            with patch("backend.auth.staff.time.time", return_value=instant):
                creds["code"] = pyotp.TOTP(seed).at(instant)
                self.assertEqual(client.post("/api/login", json=creds).status_code, 200)
                self.assertEqual(client.get("/api/board").status_code, 200)
                self.assertEqual(client.post("/api/login", json=creds).status_code, 401)
            self.assertEqual(self.c.staff.get("/api/board").status_code, 401)
