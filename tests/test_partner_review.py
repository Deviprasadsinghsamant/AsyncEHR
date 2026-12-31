"""Owner-only aggregate reporting and synthetic interchange on disposable stores."""

import unittest
from datetime import timedelta

from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from backend.admin.pilot import NUMBERS
from backend.facilities.directory import DIRECTORY_KEY
from backend.scheduling.queue import today
from tests import test_outpatient as opd


class Pilot(unittest.TestCase):
    login = opd.Outpatient.login
    board = opd.Outpatient.board
    post = opd.Outpatient.post
    command = opd.Outpatient.command

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.site = self.store.run(lambda get, put: get(DIRECTORY_KEY)["primary"])
        self.owner = TestClient(opd.fx.main.app, headers=opd.fx.H)
        bootstrap(self.store.root, "9000000099", "Fictional owner", opd.fx.PASS)
        response = self.owner.post(
            "/api/admin/login", json={"phone": "9000000099", "password": opd.fx.PASS}
        )
        self.assertEqual(response.status_code, 200, response.text)

    def pilot(self, action, status=200, **params):
        data = {
            "clinic": opd.CODE,
            "facility": self.site,
            **params,
            "action": "pilot-" + action,
        }
        response = self.owner.post("/api/admin", json=data)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_review(self):
        self.assertEqual(
            self.desk.post("/api/admin", json={"action": "pilot-history"}).status_code,
            401,
        )
        self.pilot("fetch", 403, facility="wrong")
        date = {"start": self.day, "end": self.day, "scheduled": [self.day]}
        self.pilot(
            "fetch", 422, **{**date, "start": str(today().date() - timedelta(days=31))}
        )
        before = self.pilot("fetch", **date)
        price = dict.fromkeys(NUMBERS, 0)
        price.update(
            price=20000,
            staffIncluded=3,
            cloud=5000,
            projectCost=11000,
            basis="Measured",
            reference="REF-1",
            outcome="Agreed",
        )
        ticket = self.command(
            self.desk, "walkin", self.second, name="Private example", phone="9000000110"
        )
        self.command(self.b, "start", self.second, 1, id=ticket["record"])
        self.command(self.b, "finish", self.second, 2, id=ticket["record"])
        self.pilot("save", 409, stamp=before["stamp"], **date, **price)
        report = self.pilot("fetch", **date)
        self.assertEqual(report["stats"]["active"], 1)
        self.assertEqual(report["stats"]["weekly"][0]["roles"]["clinicians"], 1)
        self.assertEqual(report["stats"]["weekly"][0]["roles"]["Reception"], 1)
        for secret in [
            ticket["patient"],
            ticket["record"],
            "Private example",
            "9000000110",
        ]:
            self.assertNotIn(secret, str(report))
        first = self.pilot("save", stamp=report["stamp"], **date, **price)
        self.assertEqual(first["perVisit"], 5000)
        self.assertEqual(
            self.pilot("save", stamp=report["stamp"], **date, **price), first
        )
        second = self.owner.post(
            "/api/admin", json={"action": "create", "name": "Fictional second clinic"}
        ).json()["selected"]
        other = dict(clinic=second, facility="clinic", **date)
        report = self.pilot("fetch", **other)
        self.assertFalse(report["stats"]["completed"])
        price["outcome"] = "Interested"
        row = self.pilot("save", stamp=report["stamp"], **other, **price)
        self.assertIsNone(row["perVisit"])
        ids = [x["id"] for x in self.pilot("history")["items"]]
        self.assertEqual(len(ids), 2)
        pair = self.pilot("compare", ids=ids)
        self.assertTrue(pair["blockers"])
        self.assertEqual(pair["paid"], 1)
        self.pilot("study", 403, ids=ids, revision=0)
        self.pilot(
            "allow", ids=ids, revision=0, first="REF-A", second="REF-B", confirmed=True
        )
        study = self.pilot("study", ids=ids[::-1], revision=1)
        self.assertNotIn(second, str(study))
        self.assertEqual(study["partners"], 2)
        article = self.pilot("publish", ids=ids, revision=1, confirmed=True)
        url = "/api/case-studies/" + article["link"]
        page = self.desk.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("Private example", page.text)
        self.assertNotIn(second, page.text)
        self.assertNotIn("REF-A", page.text)
        self.assertEqual(len(self.pilot("publications")["items"]), 1)
        self.pilot("withdraw", ids=ids, revision=2)
        self.assertEqual(self.desk.get(url).status_code, 404)
        self.pilot("study", 403, ids=ids, revision=3)

    def test_lab(self):
        a = self.pilot("lab-begin", partner="LAB-01", revision=0)
        self.pilot("lab-outage", 409, revision=0)
        self.pilot("lab-outage", revision=1)
        self.pilot("lab-receive", 409, revision=2, message=a["samples"][1])
        self.pilot("lab-send", revision=2)
        retry = self.pilot("lab-send", revision=3)
        self.assertEqual(a["packet"], retry["packet"])
        self.pilot("lab-receive", 409, revision=4, message=a["samples"][4])
        self.pilot(
            "lab-receive",
            422,
            revision=4,
            message=dict(a["samples"][2], value="different"),
        )
        for i, msg in enumerate(a["samples"], 4):
            r = self.pilot("lab-receive", revision=i, message=msg)
        self.assertEqual(r["missing"], [])
        self.assertEqual(len(r["received"]), 3)
        close = self.pilot("lab-close", revision=9, reviewed=True)
        self.assertEqual(close["state"], "Closed")
        self.assertFalse(close["partnerReference"])
        self.assertEqual(self.pilot("lab-read"), close)
