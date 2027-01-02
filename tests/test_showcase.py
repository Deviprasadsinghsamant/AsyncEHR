"""The sample clinic that an owner can build for demonstrations."""

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pyotp
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.auth.staff import provision, staff_key
from backend.clinical.records import Batch, register
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import scope
from backend.scheduling.queue import empty_live, today
from operations import showcase
from tests import test_clinic as fx

SECRET = "a made-up phrase for tests"
OWN = ("9000000501", "9000000502")
# The first page of each role, as its own screen asks for it.
HOMES = {
    "Lab operator": "operations",
    "Imaging operator": "operations",
    "Result verifier": "operations",
    "Cashier": "operations",
    "Finance supervisor": "operations",
    "Pharmacist": "pharmacy",
    "Housekeeping": "housekeeping",
}


class Showcase(unittest.TestCase):
    def setUp(self):
        fx.main.store = self.store = LocalStore(
            fx.tmp.name + "/" + uuid4().hex + ".sqlite3"
        )
        self.now = today().replace(hour=10, minute=0, second=0, microsecond=0)
        mock = patch.object(fx.main, "today", lambda: self.now)
        mock.start()
        self.addCleanup(mock.stop)
        for number, role in zip(OWN, ("Dentist", "Reception"), strict=True):
            provision(self.store, number, "Own " + role, role, SECRET)
        self.seed = pyotp.random_base32()

        def begin(get, put):
            tx = Batch(get)
            actor = {"id": "own"}
            self.own = register(
                tx, dict(name="Own Patient", phone="9000000503"), actor, self.now
            )["id"]
            until = str(self.now.date() - timedelta(days=3))
            tx.put(
                "live",
                dict(
                    empty_live(),
                    subscription=dict(
                        name="Own Clinic", state="active", through=until, grace=7
                    ),
                ),
            )
            tx.flush(put)

        self.store.run(begin)

    def build(self):
        return showcase.build(self.store, "asyncbros", SECRET, self.seed, self.now)

    def login(self, number, code=None):
        c = TestClient(fx.main.app, headers={"X-Clinic": "1", "X-Clinic-Protocol": "2"})
        r = c.post(
            "/api/login", json=dict(phone=number, password=SECRET, code=code or "")
        )
        return c, r.status_code

    def enter(self, number):
        c, status = self.login(number, pyotp.TOTP(self.seed).now())
        self.assertEqual(status, 200, number)
        return c

    def read(self, c, path, action="home", **data):
        r = c.post(
            f"/api/v2/{path}/read",
            json=dict(action=action, data=data, request_id=str(uuid4())),
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def get(self, key):
        return self.store.run(lambda get, put: get(key))

    def test_every_sample_login_works_and_needs_the_code(self):
        before = self.get(staff_key(OWN[0]))
        portal = self.build()
        self.assertEqual(showcase.refresh(self.store, "asyncbros", self.now), 6)
        for number, (name, role) in showcase.STAFF.items():
            self.assertEqual(self.login(number)[1], 401)
            c = self.enter(number)
            if role in HOMES:
                home = self.read(c, HOMES[role])
                self.assertEqual(home["staff"]["name"], name)
                self.assertTrue(home["sites"], role)
            elif role == "Nurse":
                r = c.get("/api/v2/intakes")
                self.assertEqual(r.status_code, 200, r.text)
            else:
                r = c.get("/api/board")
                self.assertEqual(r.status_code, 200, r.text)
                board = r.json()
                if role in ("Reception", "Facility admin"):
                    self.assertEqual(len(board["lanes"]), 3)
                else:
                    self.assertEqual(len(board["active"]), 3)
        # The clinic's own people and patients stay as they were.
        self.assertEqual(self.get(staff_key(OWN[0])), before)
        self.assertEqual(self.get("patient-" + self.own)["name"], "Own Patient")
        for number in OWN:
            c, status = self.login(number)
            self.assertEqual(status, 200)
            self.assertEqual(c.get("/api/board").status_code, 200)
        c = TestClient(fx.main.app, headers={"X-Clinic": "1"})
        r = c.post("/api/portal/login", json=dict(account=portal, password=SECRET))
        self.assertEqual(r.status_code, 200, r.text)
        r = c.post(
            "/api/portal", json=dict(action="view", request_id=str(uuid4()), data={})
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(showcase.PORTAL, r.text)

    def test_the_desk_pharmacy_tests_and_cleaning_have_something_to_show(self):
        self.build()
        site = self.get(DIRECTORY_KEY)["primary"]
        stock = self.read(
            self.enter(showcase.PHARMACY), "pharmacy", "shelves", facility=site
        )
        self.assertEqual(len(stock["items"]), 5)
        cleaner = self.enter(showcase.CLEANING)
        clean = self.read(cleaner, "housekeeping", "today", facility=site)
        # The record room is cleaned at 8:00, before this clinic was set up at 10:00.
        self.assertEqual(len(clean["rows"]), 4)
        rooms = self.read(self.enter("9000000062"), "bookings", "desk", facility=site)[
            "rooms"
        ]
        self.assertEqual([r["name"] for r in rooms], ["X-ray 1"])
        mine = self.read(cleaner, "roster", "mine", facility=site)
        self.assertEqual(mine["published"], [True, False])
        self.assertTrue(any(x["shifts"] for x in mine["days"]))

    def test_the_queue_can_be_filled_again_on_another_day(self):
        self.build()
        showcase.refresh(self.store, "asyncbros", self.now)
        self.assertEqual(showcase.refresh(self.store, "asyncbros", self.now), 0)
        self.now += timedelta(days=1)
        self.assertEqual(showcase.refresh(self.store, "asyncbros", self.now), 6)
        board = self.enter(showcase.DOCTOR).get("/api/board").json()
        self.assertEqual({t["day"] for t in board["active"]}, {str(self.now.date())})
        # Weeks later the sample roster is there again.
        live = self.get("live")
        live["subscription"]["through"] = str(self.now.date() + timedelta(days=30))
        self.store.run(lambda get, put: put("live", live))
        self.now += timedelta(days=21)
        showcase.refresh(self.store, "asyncbros", self.now)
        site = self.get(DIRECTORY_KEY)["primary"]
        cleaner = self.enter(showcase.CLEANING)
        mine = self.read(cleaner, "roster", "mine", facility=site)
        self.assertEqual(mine["published"], [True, False])

    def test_it_refuses_a_clinic_that_is_already_set_up(self):
        with self.assertRaises(HTTPException):
            showcase.refresh(self.store, "asyncbros", self.now)
        with self.assertRaisesRegex(HTTPException, "No clinic has this code"):
            showcase.build(
                scope(self.store, "org-00000000000a"),
                "org-00000000000a",
                SECRET,
                self.seed,
                self.now,
            )
        live = self.get("live")
        left = dict(live, active=[dict(token="A01", day="2026-12-23")])
        self.store.run(lambda get, put: put("live", left))
        with self.assertRaisesRegex(HTTPException, "A01 from 2026-12-23"):
            self.build()
        self.store.run(lambda get, put: put("live", live))
        provision(self.store, showcase.DESK, "Someone", "Reception", SECRET)
        with self.assertRaisesRegex(HTTPException, "already exist"):
            self.build()
        self.assertIsNone(self.get(DIRECTORY_KEY))
        self.assertIsNone(self.get(staff_key(showcase.DENTIST)))

    def test_it_runs_once_and_not_after_the_subscription_ended(self):
        self.now += timedelta(days=30)
        with self.assertRaisesRegex(HTTPException, "subscription has ended"):
            self.build()
        self.now -= timedelta(days=30)
        self.build()
        with self.assertRaisesRegex(HTTPException, "its own departments"):
            self.build()

    def test_passwords_from_the_public_guide_are_refused(self):
        tries = iter(
            [*showcase.PUBLIC, "too short", SECRET, "different", SECRET, SECRET]
        )
        with (
            patch.object(showcase, "getpass", lambda _: next(tries)),
            patch("builtins.print"),
        ):
            self.assertEqual(showcase.choose_password(), SECRET)
        with (
            patch("builtins.print"),
            patch.object(showcase.pyotp, "random_base32", lambda: self.seed),
            patch("builtins.input", side_effect=["000", pyotp.TOTP(self.seed).now()]),
        ):
            self.assertEqual(showcase.choose_code("asyncbros"), self.seed)


if __name__ == "__main__":
    unittest.main()
