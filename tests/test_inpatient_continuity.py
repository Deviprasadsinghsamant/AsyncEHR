"""H11 and H12 only. Synthetic stays, no cloud credentials."""

import unittest
from datetime import timedelta
from uuid import uuid4

from backend.clinical.service import visible
from backend.facilities.directory import DIRECTORY_KEY
from backend.wards.transition import FIELDS
from tests import test_operations as op
from tests import test_wards as base


class Continuity(unittest.TestCase):
    login = base.Wards.login
    post = base.Wards.post
    board = base.Wards.board
    send = base.Wards.send
    read = base.Wards.read
    admit = base.Wards.admit
    detail = base.Wards.detail
    request = base.Wards.request
    beds = base.Wards.beds
    identity = base.Wards.identity
    bed = base.Wards.bed
    api = op.Operations.api

    def setUp(self):
        base.Wards.setUp(self)
        self.site = self.store.run(lambda get, put: get(DIRECTORY_KEY)["primary"])
        self.r = self.admit(1)
        self.match = self.identity(self.r)
        self.pid = self.match["patient"]

    def do(self, c, action, status=200, **d):
        result = self.send(c, action, self.r, status=status, **d)
        if status == 200:
            self.r = result
        return result

    def info(self):
        return self.detail(self.r)

    def test_shift_replacement_and_stock(self):
        pharm = self.login(phone="9000000066")
        self.read(self.n, "pharmacy", 403)
        self.read(pharm, "detail", 403, id=self.r["id"], ward=self.east)
        drug = dict(medicine="Example A", unit="unit")
        batch = self.send(
            pharm,
            "receive-stock",
            **drug,
            lot="L1",
            expiry="2099-01-01",
            packs=2,
            size=3,
            price=125,
        )["id"]

        def stock():
            return self.read(pharm, "pharmacy")["batches"][batch]

        self.send(
            pharm,
            "waste-stock",
            status=409,
            batch=batch,
            batchVersion=1,
            units=7,
            reason="Test",
        )
        order = dict(
            **drug,
            units=1,
            interval=1,
            count=4,
            dose="Simulation",
            route="Example",
            directions="Test",
            start=self.now.isoformat(),
        )
        self.do(self.n, "prescribe", 403, **order)
        self.do(self.b, "prescribe", **order)

        def dispense():
            [(key, order)] = [
                (k, v)
                for k, v in self.info()["meds"].items()
                if v["state"] == "Ordered"
            ]
            rx = dict(rx=key, orderVersion=order["version"])
            self.do(
                pharm, "verify-rx", **rx, batch=batch, batchVersion=stock()["version"]
            )
            self.assertEqual(stock()["reserved"], 4)
            self.do(pharm, "dispense", **rx)
            return rx

        old = dispense()
        slot = self.info()["meds"][old["rx"]]["doses"][0]["id"]
        self.do(self.n, "offer", role="nurse", to=self.reliefid, summary="Shift")
        stale = self.r
        self.do(self.b, "replace-rx", **old, **order, reason="Changed")
        self.send(self.relief, "receive-shift", stale, status=409)
        self.do(self.relief, "receive-shift")
        self.do(
            self.relief, "dose", 409, **old, slot=slot, outcome="Given", **self.match
        )
        self.do(pharm, "return-stock", **old, units=4, reason="Intact")
        rx = dispense()
        for s, outcome in zip(
            self.info()["meds"][rx["rx"]]["doses"],
            ["Held", "Omitted", "Refused", "Given"],
        ):
            d = dict(
                **rx, slot=s["id"], outcome=outcome, reason="Example", **self.match
            )
            self.do(self.n, "dose", 403, **d)
            self.do(self.relief, "dose", **d)
            self.do(self.relief, "dose", 409, **dict(d, outcome="Given"))
            self.now += timedelta(hours=1)
        self.do(pharm, "return-stock", **rx, units=2, reason="Returned")
        self.do(pharm, "waste-dose", **rx, units=1, reason="Waste")
        self.assertEqual(stock()["onHand"], 4)
        self.assertEqual(stock()["reserved"], 0)
        self.assertEqual(self.info()["care"]["pharmacy"], 250)
        self.assertFalse(self.read(pharm, "pharmacy")["queue"])

    def test_departure_late_result_and_settlement(self):
        lab, verify, finance = [
            self.login(phone="900000006" + i) for i in ("1", "3", "5")
        ]
        self.do(
            self.n,
            "observe",
            observed=self.now.isoformat(),
            code="Pulse",
            unit="beats/min",
            value=72,
        )
        self.do(self.n, "fluid", observed=self.now.isoformat(), kind="Intake", value=50)
        self.do(self.b, "note", kind="Round", note="Sample")
        self.do(self.n, "task", duty="nurse", due=self.now.isoformat(), work="Review")
        key = next(iter(self.info()["tasks"]))
        self.do(self.n, "escalate-task", task=key, outcome="Check")
        self.do(self.b, "complete-task", task=key, outcome="Reviewed")
        self.do(
            self.b, "investigate", name="Complete blood count", category="Laboratory"
        )
        order = self.info()["tests"][0]
        # The ward warns about a repeat and refuses it until someone gives a reason.
        shown = self.detail(self.r, c=self.b)["care"]["orderAlerts"]["recent"]
        self.assertEqual([x["name"] for x in shown], ["Complete blood count"])
        self.assertNotIn("orderAlerts", self.info()["care"])
        self.do(
            self.b,
            "investigate",
            422,
            name="Complete blood count",
            category="Laboratory",
        )
        self.assertEqual(self.info()["tests"], [order])
        self.now += timedelta(days=1, hours=1)
        self.do(
            self.b,
            "plan",
            **dict.fromkeys(FIELDS, "Synthetic"),
            owner=self.did,
            backup=self.aid,
            disposition="Home",
            due=(self.now + timedelta(days=1)).isoformat(),
        )
        self.do(self.b, "end", 422)
        self.do(self.n, "sign-discharge", 403)
        self.do(self.b, "sign-discharge")
        doc = self.info()["care"]["document"]
        self.assertFalse(visible(doc, dict(role="Patient", scope="Patient")))
        self.do(self.b, "release-summary", document=doc["id"], recipient="Patient")
        params = dict(sourceVersion=self.beds()[0]["version"], **self.match)
        prior = self.r
        key = str(uuid4())
        self.do(self.n, "depart", key=key, **params)
        self.assertEqual(self.r, self.send(self.n, "depart", prior, key=key, **params))
        self.assertEqual(self.beds()[0]["state"], "Cleaning")
        doc = self.info()["care"]["document"]
        self.assertTrue(visible(doc, dict(role="Patient", scope="Patient")))
        self.assertFalse(visible(doc, dict(role="Patient", scope="Family")))

        def account():
            return self.api(finance, "account", read=True, patient=self.pid)

        self.assertEqual(account()["totals"]["unbilled"], 250000)

        shift = self.api(finance, "open", opening=0, till="Main")["id"]

        def post(action, status=200, **d):
            return self.api(
                finance,
                action,
                status,
                patient=self.pid,
                shift=shift,
                version=account()["version"],
                **d,
            )

        ward_invoice = post("invoice", lines=list(account()["charges"]))["id"]
        post(
            "receive",
            invoice=ward_invoice,
            amount=250000,
            method="Cash",
            confirmed=True,
        )
        post("settle-stay", 409, stay=self.r["stay"])

        def step(c, action, **d):
            rev = self.api(c, "order", read=True, id=order)["revision"]
            self.api(c, action, id=order, revision=rev, **d)

        step(lab, "accept", queue="Station A")
        for action in ("collect", "receive", "perform"):
            step(lab, action, **self.match, accession="B1")
        step(lab, "report", narrative="First")
        for i in range(2):
            if i:
                step(lab, "correct", reason="Example correction", narrative="Corrected")
            step(verify, "verify")
            self.assertIn(order, self.info()["pendingResults"])
            step(self.a, "acknowledge")
            step(self.a, "follow-up", followUp="Example")
            step(self.a, "release")
            rev = self.info()["care"]["tests"][0]["revision"]
            self.do(self.a, "communicate", order=order, revision=rev, contact="Called")
            self.assertFalse(self.info()["pendingResults"])
        self.do(self.b, "follow-up-stay", contact="Complete")
        self.assertFalse(self.read(self.b, "follow", ward=self.east)["items"])
        invoice = post("invoice", lines=list(account()["charges"]))["id"]
        self.assertEqual(account()["totals"]["due"], 50000)
        post("settle-stay", 409, stay=self.r["stay"])
        post("receive", invoice=invoice, amount=50000, method="Cash", confirmed=True)
        post("settle-stay", stay=self.r["stay"])
        self.assertEqual(account()["departures"][self.r["stay"]]["state"], "Settled")
