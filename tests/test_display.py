"""Privacy and consistency gates on temporary SQLite. No live patient data."""

import unittest
from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.scheduling.queue import today
from tests import test_outpatient as opd
from tests.test_outpatient import BASE, fx


class DisplayTests(unittest.TestCase):
    setUpClinic = opd.Outpatient.setUp
    login = opd.Outpatient.login
    command = opd.Outpatient.command
    board = opd.Outpatient.board
    post = opd.Outpatient.post

    def setUp(self):
        self.setUpClinic()
        self.now = today().replace(hour=12, minute=0, second=0)
        self.patcher = patch.object(fx.main, "today", lambda: self.now)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        # Sign-in uses the real clock. At night that is over a session before noon.
        lasting = patch("backend.auth.portal.SESSION_AGE", 2 * 86400)
        lasting.start()
        self.addCleanup(lasting.stop)
        self.screen = TestClient(fx.main.app, headers=fx.H)
        self.facility = self.board(self.a)["lanes"][0]["facility"]
        self.route = BASE + "v2/display/board"

    def challenge(self):
        code = self.post(self.screen, "v2/display/challenge")["code"]
        return {
            "code": code,
            "facility": self.facility,
            "name": "Private screen name",
            "revision": 1,
            "rooms": {self.second: "02"},
            "preview": False,
        }

    def test_economical_queue(self):
        body = dict(enabled=True, economical=True, revision=1)
        self.post(self.desk, "v2/display-settings", 403, **body)
        self.post(self.a, "v2/display-settings", **body)
        self.assertTrue(self.board(self.desk)["economicalQueue"])
        portal = self.login(account="demo-patient")
        self.assertTrue(portal.get(BASE + "v2/me/queue").json()["manual"])
        self.post(
            self.a, "v2/display-settings", enabled=True, economical=False, revision=2
        )
        self.assertFalse(portal.get(BASE + "v2/me/queue").json()["manual"])

    def test_pairing_isolation_expiry_and_revocation(self):
        self.assertEqual(self.screen.get(self.route).status_code, 401)
        pairing = self.challenge()
        self.post(self.desk, "v2/display-pairings", 403, **pairing)
        self.post(
            self.a,
            "v2/display-pairings",
            422,
            **dict(pairing, rooms={self.second: "Sensitive clinic"}),
        )
        self.now += timedelta(minutes=6)
        self.post(self.a, "v2/display-pairings", 409, **pairing)
        pairing = self.challenge()
        credential = self.screen.cookies.get("tv_challenge-" + opd.CODE)
        device = self.post(self.a, "v2/display-pairings", **pairing)
        self.post(self.a, "v2/display-pairings", 409, **pairing)
        self.post(self.a, "v2/display-claims", 401)
        self.assertEqual(
            self.screen.post(
                "/api/v2/display-claims",
                headers={"cookie": "tv_challenge=" + credential},
            ).status_code,
            401,
        )
        result = self.screen.post(BASE + "v2/display-claims")
        self.assertTrue(result.json()["paired"])
        self.assertIn("HttpOnly", result.headers["set-cookie"])
        self.assertIn("SameSite=strict", result.headers["set-cookie"])
        self.assertEqual(
            self.screen.post(
                BASE + "v2/display-claims",
                headers={"cookie": "tv_challenge-" + opd.CODE + "=" + credential},
            ).status_code,
            401,
        )
        self.assertEqual(self.screen.get(BASE + "board").status_code, 401)
        self.assertEqual(self.screen.get(BASE + "v2/me/queue").status_code, 401)
        self.assertEqual(self.screen.get(self.route).status_code, 200)
        self.post(self.a, "v2/display-devices/" + device["id"] + "/revoke")
        self.assertEqual(self.screen.get(self.route).status_code, 401)

    def test_same_order_and_safe_handoff(self):
        self.portal = self.login(account="demo-patient")
        self.post(self.a, "v2/display-pairings", **self.challenge())
        self.post(self.screen, "v2/display-claims")
        self.store.run(
            lambda get, put: put(
                "lane-" + self.second,
                {"sequence": 13, "version": 0, "active": [], "day": self.day},
            )
        )

        def room():
            response = self.screen.get(self.route + "?lane=" + self.first)
            self.assertEqual(response.headers["cache-control"], "no-store")
            board = response.json()
            self.assertEqual(
                set(board), {"asOf", "validUntil", "expiresAt", "rooms", "preview"}
            )
            self.assertEqual(len(board["rooms"]), 1)
            r = board["rooms"][0]
            self.assertEqual(
                set(r), {"room", "current", "waiting", "revision", "announcement"}
            )
            self.assertEqual(r["room"], "02")
            return r

        def me():
            response = self.portal.get(BASE + "v2/me/queue")
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()["tickets"]

        ids = {}
        for i in range(14, 20):
            result = self.command(
                self.desk,
                "walkin",
                self.second,
                i - 14,
                name="Mira Example" if i == 17 else "Example " + str(i),
                phone="9000000119" if i == 17 else "90000000" + str(i),
                priority=i == 18,
            )
            ids[i] = result["record"]
            self.assertEqual(result["token"], "B" + str(i))
        self.command(self.b, "start", self.second, 6, id=ids[14])
        self.command(self.b, "defer", self.second, 7, id=ids[15], reason="Synthetic")
        self.assertEqual(room()["waiting"], ["B18", "B16", "B17", "B19"])
        self.assertEqual(
            (me()[0]["position"], me()[0]["ahead"], me()[0]["current"]), (3, 2, "B14")
        )
        self.command(self.desk, "priority", self.second, 8, id=ids[19], priority=True)
        desk = self.board(self.b)
        self.assertEqual(
            next(x["position"] for x in desk["active"] if x["token"] == "B17"), 4
        )
        self.assertEqual(me()[0]["position"], 4)
        self.assertEqual(me()[0]["revision"], room()["revision"])
        self.assertNotIn("B18", str(me()))
        self.command(self.b, "finish", self.second, 9, id=ids[14])
        self.command(self.b, "start", self.second, 10, id=ids[18])
        before = room()
        self.command(self.b, "recall", self.second, 11, id=ids[18])
        self.assertGreater(room()["announcement"], before["announcement"])
        self.assertEqual(room()["current"], "B18")
        self.command(
            self.desk,
            "transfer",
            self.second,
            12,
            id=ids[17],
            destination=self.first,
            reason="Move",
        )
        self.assertNotIn("B17", room()["waiting"])
        self.assertEqual(me()[0]["position"], 1)
        self.command(self.desk, "leave", self.first, 1, id=ids[17])
        self.assertEqual(me(), [])
        self.now = self.now.replace(hour=23, minute=50)
        self.assertEqual(self.screen.get(self.route).json()["rooms"], [])
