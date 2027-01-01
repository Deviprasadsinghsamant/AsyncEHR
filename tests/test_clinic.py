import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.auth.staff import provision
from backend.infrastructure.storage import LocalStore
from backend.scheduling.queue import phone_number, today

# Isolate every test even when the operator has a real cloud environment set.
tmp = tempfile.TemporaryDirectory()
os.environ.pop("FIRESTORE_PROJECT", None)
os.environ.pop("LOCAL_DEMO", None)
os.environ["LOCAL_DB"] = tmp.name + "/test.sqlite3"
from backend import main

HEADERS = {"X-Clinic": "1"}
LOGIN = dict(phone="9000000001", password="fictional-password")
PATIENT = dict(name="Synthetic Visit", phone="+91 90000 00002")


class ClinicTest(unittest.TestCase):
    def setUp(self):
        main.store = LocalStore(tmp.name + "/" + uuid4().hex + ".sqlite3")
        provision(main.store, LOGIN["phone"], "Example", "Dentist", LOGIN["password"])
        self.client = TestClient(main.app, headers=HEADERS)
        self.assertEqual(self.client.post("/api/login", json=LOGIN).status_code, 200)
        self.day = today().date().isoformat()
        self.tomorrow = (today().date() + timedelta(days=1)).isoformat()

    def board(self, day=None):
        return self.client.get("/api/board", params={"day": day or self.day}).json()

    def run_action(self, action, expected=200, **args):
        data = dict(
            day=self.day,
            version=self.board()["version"],
            request_id=str(uuid4()),
            action=action,
        )
        data.update(args)
        r = self.client.post("/api/command", json=data)
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def test_urgent_handoff(self):
        key = self.run_action("walkin", urgent=True, **PATIENT)["record"]
        self.assertTrue(self.board()["active"][0]["priority"])
        self.run_action("leave", 403, id=key)
        self.run_action("acknowledge", id=key)
        self.assertEqual(self.board()["active"][0]["acknowledgedBy"], "Example")
        self.run_action("priority", id=key, priority=False)
        self.run_action("escalate", id=key)
        self.assertNotIn("acknowledged", self.board()["active"][0])
        self.run_action("start", id=key)
        self.assertTrue(self.board()["active"][0]["acknowledged"])
        self.run_action("finish", id=key)

    def test_queue(self):
        first = self.run_action("walkin", **PATIENT)
        self.run_action("walkin", 409, **PATIENT)
        self.run_action("walkin", 409, phone=PATIENT["phone"], name="Other")
        other = self.run_action(
            "walkin", phone=PATIENT["phone"], name="Other", priority=True, chart="new"
        )
        self.assertNotEqual(first["patient"], other["patient"])
        self.run_action("defer", id=first["record"])
        self.run_action("return", id=first["record"])
        self.run_action("call", id=other["record"])
        self.run_action("start", 409, id=first["record"])
        self.run_action("start", id=other["record"])
        self.run_action("finish", id=other["record"])
        self.run_action("leave", id=first["record"])
        self.assertEqual(
            [x["status"] for x in self.board()["closed"]], ["Completed", "Left"]
        )

    def test_appointments(self):
        first = self.run_action("book", target=self.tomorrow, time="10:00", **PATIENT)
        self.run_action("book", 409, target=self.tomorrow, time="10:15", **PATIENT)
        self.run_action("book", target=self.tomorrow, time="10:30", **PATIENT)
        self.run_action(
            "move", 409, day=self.tomorrow, id=first["record"], time="10:45"
        )
        self.assertEqual(self.board(self.tomorrow)["appointments"][0]["time"], "10:00")
        self.run_action("move", day=self.tomorrow, id=first["record"], time="11:00")
        self.run_action("cancel", day=self.tomorrow, id=first["record"])
        self.assertEqual(
            self.board(self.tomorrow)["appointments"][1]["status"], "Cancelled"
        )

    def test_concurrent_and_replay(self):
        payloads = [
            dict(
                action="walkin",
                version=0,
                day=self.day,
                name=n,
                phone=PATIENT["phone"],
                request_id=str(uuid4()),
            )
            for n in ("Example", "Example Two")
        ]
        with ThreadPoolExecutor(2) as pool:
            responses = list(
                pool.map(lambda x: self.client.post("/api/command", json=x), payloads)
            )
        self.assertEqual(sorted(x.status_code for x in responses), [200, 409])
        i = next(i for i in range(2) if responses[i].status_code == 200)
        self.assertEqual(
            self.client.post("/api/command", json=payloads[i]).json(),
            responses[i].json(),
        )
        self.assertEqual(len(self.board()["active"]), 1)

    def test_auth(self):
        self.assertEqual(
            self.client.get("/api/board").headers["cache-control"], "no-store"
        )
        self.assertEqual(
            TestClient(main.app).post("/api/login", json=LOGIN).status_code, 403
        )
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/board").status_code, 401)
        provision(
            main.store, LOGIN["phone"], "Test", "Reception", LOGIN["password"], True
        )
        self.client.post("/api/login", json=LOGIN)
        result = self.run_action("walkin", **PATIENT)
        self.run_action("start", 403, id=result["record"])
        self.run_action("walkin", 422, phone="123", name="X")
        self.assertEqual(phone_number(PATIENT["phone"]), "9000000002")

    def test_public_home_and_staff_shortcuts(self):
        home = self.client.get("/")
        self.assertIn("Healthcare software for clinics and hospitals", home.text)
        self.assertIn("/static/home.js", home.text)
        self.assertNotIn("/static/app.js", home.text)
        self.assertNotIn("demo-visit-only", home.text)
        # The feature list is readable without running any script.
        for feature in ("Test and scan booking", "Batch recall", "Records export"):
            self.assertIn(feature, home.text)
        self.assertRegex(home.text, r"Hospital wards\W.{0,40}Pilot")
        for page in ("/desk", "/care", "/portal", "/admin", "/activate"):
            self.assertIn("/static/app.js", self.client.get(page).text)
        for asset in (
            "home.js",
            "home.css",
            "consultation.webp",
            "newsreader-normal.woff2",
            "newsreader-italic.woff2",
        ):
            self.assertEqual(self.client.get("/static/" + asset).status_code, 200)
        for path in ("/manifest.webmanifest", "/static/manifest.webmanifest"):
            manifest = self.client.get(path).json()
            self.assertEqual(manifest["start_url"], "/desk")
            self.assertEqual(manifest["id"], "/")
        self.assertEqual(
            self.client.get("/portal.webmanifest").json()["start_url"], "/portal"
        )

    def test_static(self):
        for path in (
            "/",
            "/sw.js",
            "/static/manifest.webmanifest",
            "/static/icon-192.png",
            "/static/app.js",
        ):
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(
            self.client.get("/api/board?version=0").json()["unchanged"], True
        )

    def test_check_in_across_midnight(self):
        tomorrow = today() + timedelta(days=1)
        visit = self.run_action("book", target=self.tomorrow, time="09:00", **PATIENT)
        with patch("backend.main.today", return_value=tomorrow):
            entry = self.run_action("arrive", day=self.tomorrow, id=visit["record"])
            self.run_action("arrive", 409, day=self.tomorrow, id=visit["record"])
            self.run_action("start", day=self.tomorrow, id=entry["record"])
        after = tomorrow + timedelta(days=1)
        with patch("backend.main.today", return_value=after):
            self.run_action("finish", day=after.date().isoformat(), id=entry["record"])
            self.assertEqual(
                self.board(self.tomorrow)["appointments"][0]["status"], "Completed"
            )
            self.assertEqual(len(self.board(after.date().isoformat())["closed"]), 1)

    def test_reject_changed_retry(self):
        request = str(uuid4())
        self.run_action("walkin", request_id=request, **PATIENT)
        self.run_action(
            "walkin", 409, request_id=request, name="Other", phone=PATIENT["phone"]
        )
        self.assertEqual(len(self.board()["active"]), 1)

    def test_move_across_dates(self):
        visit = self.run_action("book", target=self.tomorrow, time="10:00", **PATIENT)
        later = (today().date() + timedelta(days=2)).isoformat()
        self.run_action(
            "move", day=self.tomorrow, target=later, time="09:30", id=visit["record"]
        )
        self.assertEqual(self.board(self.tomorrow)["appointments"], [])
        self.assertEqual(
            self.board(later)["appointments"][0]["history"][0]["time"], "10:00"
        )
