"""Critical outpatient flows on isolated tenant-scoped SQLite."""

import unittest
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.demo_outpatient import CODE, seed_parallel
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import scope
from backend.scheduling.queue import today
from tests import test_records as fx

BASE = f"/c/{CODE}/api/"


class Outpatient(unittest.TestCase):
    def setUp(self):
        fx.main.store = LocalStore(fx.workspace.name + "/" + uuid4().hex + ".sqlite3")
        seed_parallel(fx.main.store)
        self.store = scope(fx.main.store, CODE)
        self.desk, self.a, self.b = [
            self.login(phone=n) for n in ("9000000001", "9000000000", "9000000088")
        ]
        self.day = str(today().date())
        self.first, self.second = [self.board(c)["lane"] for c in (self.a, self.b)]
        self.assertNotEqual(self.first, self.second)

    def login(self, **user):
        c = TestClient(fx.main.app, headers=fx.H)
        self.post(
            c,
            "portal/login" if "account" in user else "login",
            password="demo-visit-only",
            **user,
        )
        return c

    def post(self, c, path, status=200, **body):
        r = c.post(BASE + path, json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def board(self, c, lane=""):
        r = c.get(BASE + "board?lane=" + lane)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def command(self, c, action, lane, version=0, status=200, **extra):
        return self.post(
            c,
            "command",
            status,
            request_id=str(uuid4()),
            day=self.day,
            action=action,
            assignment=lane,
            directoryRevision=1,
            version=version,
            **extra,
        )

    def act(self, c, action, status=200, patient="", version=-1, **data):
        return self.post(
            c,
            "portal" if c == getattr(self, "portal", None) else "care",
            status,
            action=action,
            data=data,
            request_id=str(uuid4()),
            patient=patient,
            version=version,
        )

    def test_parallel_visits_and_ownership(self):
        one = self.command(
            self.desk, "walkin", self.first, name="First Example", phone="9000000100"
        )
        two = self.command(
            self.desk, "walkin", self.second, name="Second Example", phone="9000000101"
        )
        self.command(self.b, "start", self.first, 1, 403, id=one["record"])
        self.command(self.a, "start", self.first, 1, id=one["record"])
        self.command(self.b, "start", self.second, 1, id=two["record"])
        self.assertEqual(len(self.board(self.a)["active"]), 1)
        path = "v2/encounters/" + two["record"]
        self.assertEqual(self.a.get(BASE + path).status_code, 403)
        self.assertEqual(self.desk.get(BASE + path).status_code, 403)
        note = dict(revision=0, data=dict(complaint="Example"))
        self.post(self.b, path, request_id=str(uuid4()), **note)
        self.post(self.b, path, 409, request_id=str(uuid4()), **note)
        self.act(self.b, "sign", 403, patient=two["patient"])
        self.command(self.b, "finish", self.second, 2, id=two["record"])
        self.assertEqual(self.board(self.b)["unfinished"][0]["id"], two["record"])
        args = dict(patient=one["patient"], entry=one["record"])
        version = self.act(self.a, "view", **args)["chart"]["version"]
        saved = self.act(
            self.a,
            "save",
            version=version,
            previousDraft="",
            complaint="Fictional",
            **args,
        )
        self.act(
            self.a,
            "save",
            409,
            version=version,
            previousDraft="",
            complaint="Old tab",
            **args,
        )
        self.assertIsNone(
            self.act(self.a, "view", patient=one["patient"])["chart"]["draft"]
        )
        self.act(
            self.a,
            "sign",
            version=version,
            previousDraft=saved["draft"],
            draft=saved["draft"],
            reviewed=True,
            **args,
        )
        self.command(self.a, "finish", self.first, 2, id=one["record"])

    def test_room_and_patient_locks(self):
        who = dict(name="One Example", phone="9000000100")
        one, two = [
            self.command(self.desk, "walkin", l, **who)
            for l in (self.first, self.second)
        ]
        self.command(self.a, "start", self.first, 1, id=one["record"])
        self.command(self.b, "start", self.second, 1, 409, id=two["record"])
        self.command(self.a, "return", self.first, 2, id=one["record"], reason="Break")
        room = "occupant-room-" + self.board(self.b)["lanes"][0]["room"]
        self.store.run(lambda get, put: put(room, {"id": "overrunning-shift"}))
        self.command(self.b, "start", self.second, 1, 409, id=two["record"])
        self.store.run(lambda get, put: put(room, {}))
        self.command(self.b, "start", self.second, 1, id=two["record"])

    def test_shared_equipment_and_activation(self):
        from backend.facilities.directory import DIRECTORY_KEY

        def prepare(get, put):
            plan = get(DIRECTORY_KEY)
            live = get("live")
            plan.pop("outpatientV2")
            live.pop("outpatientV2")
            uid = uuid4().hex
            plan["items"][uid] = dict(
                id=uid,
                name="Scanner",
                facility=plan["primary"],
                active=True,
                kind="room",
                resource="Equipment",
            )
            for row in plan["items"].values():
                if row["kind"] == "service":
                    row.update(equipment=[uid], cleanup=15)
            put(DIRECTORY_KEY, plan)
            put("live", live)

        self.store.run(prepare)
        url = "v2/directory/outpatient"
        self.post(self.desk, url, 403, revision=1)
        self.post(self.a, url, revision=1)
        self.day = str(today().date() + timedelta(days=1))

        def book(lane, name, time, expected):
            self.post(
                self.desk,
                "command",
                expected,
                action="book",
                request_id=str(uuid4()),
                version=0,
                day=self.day,
                assignment=lane,
                directoryRevision=2,
                time=time,
                name=name,
                # Different people, so only the equipment lock can reject the second booking.
                phone={
                    "A Person": "9000000111",
                    "B Person": "9000000112",
                    "C Person": "9000000113",
                }[name],
            )

        book(self.first, "A Person", "09:00", 200)
        book(self.second, "B Person", "09:30", 409)
        book(self.second, "B Person", "09:45", 200)
        self.post(self.a, url, revision=2, pause=True)
        book(self.first, "C Person", "10:45", 409)

    def test_portal_calendar(self):
        self.day = str(today().date() + timedelta(days=1))
        self.portal = self.login(account="demo-patient")
        for rev, lane in enumerate((self.first, self.second)):
            self.act(
                self.desk,
                "publish",
                day=self.day,
                time="09:00",
                end="10:00",
                assignment=lane,
                directoryRevision=1,
                revision=rev,
            )

        def reserve(index, status=200):
            v = self.act(self.portal, "view")["chart"]["version"]
            return self.act(
                self.portal,
                "reserve",
                status,
                version=v,
                day=self.day,
                id=slots[index]["id"],
                directoryRevision=1,
                revision=2,
            )

        slots = self.act(self.portal, "availability", day=self.day)["slots"]
        self.assertEqual(len(slots), 4)
        first = reserve(0)["booking"]
        reserve(0, 409)
        reserve(1, 409)
        reserve(3)
        self.command(
            self.desk,
            "book",
            self.first,
            0,
            409,
            name="Other Person",
            phone="9000000100",
            time="09:15",
        )
        self.command(
            self.desk,
            "move",
            self.second,
            0,
            409,
            id=first,
            time="09:30",
            bookingRevision=1,
        )
        self.command(self.desk, "cancel", self.first, id=first, bookingRevision=1)
        self.command(
            self.desk,
            "book",
            self.first,
            name="Other Person",
            phone="9000000100",
            time="09:00",
        )
