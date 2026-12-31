"""Clinics can ask for help without seeing each other or sharing patient details."""

import unittest
from datetime import date, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from backend.admin.subscription import notice
from backend.demo_outpatient import CODE
from backend.infrastructure.tenants import key
from tests import test_outpatient
from tests.test_outpatient import BASE, fx

PATH = BASE + "v2/support"


class Support(test_outpatient.Outpatient):
    locals().update(
        {k: None for k in dir(test_outpatient.Outpatient) if k.startswith("test_")}
    )

    def setUp(self):
        super().setUp()
        bootstrap(fx.main.store, "9000000077", "Owner", fx.PASS)
        self.owner = TestClient(fx.main.app, headers=fx.H)
        r = self.owner.post(
            "/api/admin/login", json={"phone": "9000000077", "password": fx.PASS}
        )
        self.assertEqual(r.status_code, 200)

    def send(self, client, action="ask", status=200, uid=None, **fields):
        body = dict(action=action, request_id=uid or str(uuid4()), **fields)
        if action == "ask":
            body = {"category": "Training", "text": "How do I add a room?", **body}
        r = client.post(PATH, json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def admin(self, action, status=200, clinic=CODE, **fields):
        r = self.owner.post(
            "/api/admin", json=dict(fields, action=action, clinic=clinic)
        )
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def waiting(self):
        rows = self.admin("list")["clinics"]
        return next(c["support"] for c in rows if c["id"] == CODE)

    def test_conversation(self):
        uid = str(uuid4())
        for _ in range(2):  # A retried request is stored once.
            mine = self.send(self.a, uid=uid, urgent=True)
        self.assertEqual(len(mine["open"]), 1)
        item = mine["open"][0]
        self.assertEqual(self.waiting(), {"waiting": 1, "urgent": True})

        # A colleague without setup access sees only their own requests.
        self.assertEqual(self.b.get(PATH).json()["open"], [])
        self.assertIsNone(self.b.get(PATH).json()["plan"])
        self.send(self.b, "reply", 404, id=item["id"], text="Not mine")
        self.send(self.b, "close", 404, id=item["id"])

        # Another clinic never sees it.
        other = self.admin("support-read", clinic="asyncbros")
        self.assertEqual(other["open"], [])
        self.admin("support-read", 404, clinic="org-" + "f" * 12)

        args = dict(
            id=item["id"], request_id=str(uuid4()), text="Open Team & services."
        )
        self.admin("support-answer", **args)
        self.admin("support-answer", **args)
        thread = self.a.get(PATH).json()["open"][0]["messages"]
        self.assertEqual([m["support"] for m in thread], [False, True])
        self.assertEqual(self.waiting()["waiting"], 0)

        self.send(self.a, "reply", id=item["id"], text="It works now.")
        self.assertEqual(self.waiting()["waiting"], 1)
        done = self.send(self.a, "close", id=item["id"])
        self.assertEqual((len(done["open"]), len(done["closed"])), (0, 1))
        self.assertEqual(self.waiting()["waiting"], 0)
        self.send(self.a, "reply", 409, id=item["id"], text="Again")

    def test_patient_details_and_limits(self):
        for text in ("Call 9000000001", "Call 90000 00001", "ID 1234-5678-9012", " "):
            self.send(self.a, status=422, text=text)
        self.send(self.a, status=422, text="x" * 601)
        self.send(self.a, status=422, category="Prescription")
        self.send(self.a, text="Two rooms show 100 200 300 waiting.")
        for _ in range(9):
            self.send(self.a)
        self.send(self.a, status=409)

    def test_signed_out_and_patient(self):
        visitor = TestClient(fx.main.app, headers=fx.H)
        self.assertEqual(visitor.get(PATH).status_code, 401)
        self.assertEqual(
            self.a.post("/api/admin", json={"action": "support-read"}).status_code, 401
        )

    def test_plan_notice(self):
        def state(name, days):
            through = date(2026, 6, 30)
            live = dict(
                subscription=dict(state=name, name="X", through=str(through), grace=7)
            )
            found = notice(live, through - timedelta(days=days))
            return found and (found["state"], found["days"], found["pauses"])

        self.assertIsNone(state("trial", 15))
        self.assertEqual(state("trial", 14), ("trial", 14, "2026-07-07"))
        self.assertIsNone(state("active", 8))
        self.assertEqual(state("active", 7)[0], "active")
        self.assertEqual(state("active", -1)[0], "grace")
        self.assertEqual(state("active", -7)[0], "grace")
        self.assertEqual(state("active", -8)[0], "restricted")
        self.assertIsNone(notice({}, date(2026, 6, 30)))

    def test_managers_see_the_plan_notice(self):
        def expire(get, put):
            live = get(key(CODE, "live"))
            live["subscription"] = dict(
                state="trial",
                name="Example",
                through=str(date.fromisoformat(self.day) + timedelta(days=3)),
                grace=7,
            )
            put(key(CODE, "live"), live)

        staff = self.b.cookies["clinic-" + CODE].partition(".")[0]

        def grant(allowed):
            def run(get, put):
                user = get(key(CODE, staff))
                user["directoryScope"] = allowed
                put(key(CODE, staff), user)

            return run

        fx.main.store.run(expire)
        for allowed, shown in (("", None), ("*", 3)):
            fx.main.store.run(grant(allowed))
            board = self.b.get(BASE + "v2/desk/lanes", params={"day": self.day}).json()
            self.assertEqual((board["planNotice"] or {}).get("days"), shown)


if __name__ == "__main__":
    unittest.main()
