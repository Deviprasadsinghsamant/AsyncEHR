"""Critical Phase 5 scenarios. Local SQLite, fictional staff and patients only."""

import unittest
from uuid import uuid4

from backend.facilities.directory import DIRECTORY_KEY
from tests import test_outpatient as opd


class Operations(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.addCleanup(setattr, opd.fx.main, "DEMO", opd.fx.main.DEMO)
        opd.fx.main.DEMO = True
        self.lab, self.scan, self.verify, self.cash, self.finance = [
            self.login(phone="900000006" + str(i)) for i in range(1, 6)
        ]
        self.site = self.store.run(lambda get, put: get(DIRECTORY_KEY)["primary"])
        self.t = self.command(
            self.desk, "walkin", self.second, name="Test person", phone="9000000110"
        )
        self.pid = self.t["patient"]
        self.command(self.b, "start", self.second, 1, id=self.t["record"])

    def api(self, c, action, status=200, read=False, key=None, **fields):
        return self.post(
            c,
            "v2/operations" + ("/read" if read else ""),
            status,
            request_id=key or str(uuid4()),
            action=action,
            data=dict(facility=self.site, **fields),
        )

    def order(self, tests, details):
        path = "v2/encounters/" + self.t["record"]
        chart = self.b.get(opd.BASE + path).json()["chart"]

        def write(action, **fields):
            return self.post(
                self.b,
                path + "/actions",
                action=action,
                data=fields,
                patient=self.pid,
                version=chart["version"],
                request_id=str(uuid4()),
            )

        draft = write(
            "save",
            previousDraft="",
            complaint="Test visit",
            tests=tests,
            orderDetails=details,
        )["draft"]
        return write("sign", previousDraft=draft, draft=draft, reviewed=True)["orders"]

    def test_patient_journey(self):
        lab, scan = self.order(
            ["Complete blood count", "Chest X-ray"],
            [dict(name="Chest X-ray", category="Imaging", side="Bilateral")],
        )
        self.api(self.cash, "order", 403, read=True, id=lab)
        self.api(self.scan, "order", 403, read=True, id=lab)
        self.api(self.desk, "orders", 403, read=True)
        self.api(self.lab, "account", 403, read=True, patient=self.pid)

        def account():
            return self.api(self.finance, "account", read=True, patient=self.pid)

        self.assertEqual(account()["charges"], {})
        s = self.api(self.finance, "open", opening=0, till="Main")["id"]

        def post(action, status=200, **d):
            return self.api(
                self.finance,
                action,
                status,
                patient=self.pid,
                version=account()["version"],
                shift=s,
                **d,
            )

        post("receive", amount=100000, method="Cash", confirmed=True)
        self.command(self.b, "finish", self.second, 2, id=self.t["record"])
        match = dict(identity=self.pid[-6:].upper(), patient=self.pid)

        def step(c, order, action, status=200, **fields):
            revision = self.api(c, "order", read=True, id=order)["revision"]
            return self.api(c, action, status, id=order, revision=revision, **fields)

        step(self.lab, lab, "accept", queue="Lab A")
        step(
            self.lab,
            lab,
            "collect",
            409,
            identity="WRONG",
            patient=self.pid,
            accession="A1",
        )
        step(self.lab, lab, "collect", accession="A1", **match)
        step(self.lab, lab, "reject", accession="A1", reason="Example rejection")
        step(self.lab, lab, "collect", accession="A2", **match)
        step(self.lab, lab, "receive", accession="A2", **match)
        step(self.lab, lab, "perform", accession="A2", **match)
        step(self.lab, lab, "perform", 403, accession="A2", **match)
        step(self.scan, scan, "accept", queue="Imaging")
        step(
            self.scan,
            scan,
            "schedule",
            resource="Room A",
            minutes=15,
            start=self.day + "T00:00",
            modality="Example",
            site="Chest",
            side="Bilateral",
        )
        step(self.scan, scan, "perform", study="Study1", **match)
        for c, key in ((self.lab, lab), (self.scan, scan)):
            step(
                c,
                key,
                "report",
                narrative="Synthetic only",
                observations=[dict(name="Test", value="1", unit="Example")],
            )
            step(c, key, "verify", 403)
            step(self.verify, key, "verify")
            step(self.b, key, "release", 403)
            step(self.b, key, "acknowledge")
            step(self.b, key, "follow-up", followUp="Example action")
            step(self.b, key, "release")
        step(
            self.verify,
            lab,
            "cover",
            cover=self.board(self.a)["staff"]["id"],
            through=self.day,
            reason="Shift ending",
        )

        # The ordering duty ends before an amendment arrives.
        def depart(get, put):
            plan = get(DIRECTORY_KEY)
            plan["items"][self.second]["active"] = False
            put(DIRECTORY_KEY, plan)

        self.store.run(depart)
        self.api(self.b, "order", 403, read=True, id=lab)
        step(
            self.lab,
            lab,
            "correct",
            reason="Example reason",
            narrative="New version",
            urgent=True,
        )
        step(self.verify, lab, "verify")
        self.assertTrue(self.api(self.a, "orders", read=True)["critical"])
        detail = self.api(self.a, "order", read=True, id=lab)
        self.assertEqual(detail["review"], "Pending")
        self.assertEqual(detail["reports"][0]["status"], "Superseded")
        self.assertFalse(detail["reports"][1]["released"])
        step(self.a, lab, "acknowledge")
        step(self.a, lab, "follow-up", followUp="Example follow-up")
        step(self.a, lab, "release")
        a = account()
        self.assertEqual(len(a["charges"]), 3)
        self.assertEqual(a["totals"]["unbilled"], 200000)
        lines = list(a["charges"])
        invoice = post("invoice", lines=lines)["id"]
        post("invoice", 409, lines=lines)
        post("apply", amount=100000, invoice=invoice)
        post("receive", amount=70000, method="Cash", confirmed=True, invoice=invoice)
        self.assertEqual(account()["totals"]["due"], 30000)
        post("reverse", amount=5000, invoice=invoice, reason="Allocation reversal")
        post("apply", amount=5000, invoice=invoice)
        post("credit", amount=50000, reason="Partial service credit", invoice=invoice)
        self.assertEqual(account()["totals"]["deposit"], 20000)
        post(
            "refund",
            409,
            amount=20001,
            reason="Too much",
            method="Cash",
            confirmed=True,
        )
        post(
            "refund",
            amount=20000,
            reason="Return credit",
            method="Cash",
            confirmed=True,
        )
        self.assertEqual(
            account()["totals"],
            dict(
                allocated=150000,
                net=150000,
                invoiced=150000,
                deposit=0,
                unbilled=0,
                needsPricing=0,
                due=0,
            ),
        )
        shift = self.api(self.finance, "till", read=True, id=s)["shift"]
        self.api(self.finance, "close", 409, shift=s, version=1, counted=150000)
        self.api(
            self.finance, "close", shift=s, version=shift["version"], counted=150000
        )
        post("receive", 409, amount=100, method="Cash", confirmed=True)
        self.assertEqual(
            self.store.run(lambda get, put: get("money-" + self.day)["cash"]), 150000
        )

    def test_cancel_and_variance(self):
        self.api(self.finance, "rollout", version=1, paused=True)
        line = self.order(["Other"], [])[0]
        args = dict(id=line, revision=1, reason="No longer needed")
        key = str(uuid4())
        first = self.api(self.b, "cancel", key=key, **args)
        self.assertEqual(first, self.api(self.b, "cancel", key=key, **args))
        self.api(self.b, "cancel", 409, **args)
        s = self.api(self.cash, "open", till="Counter", opening=10000)["id"]
        self.api(
            self.cash, "close", shift=s, version=1, counted=9900, reason="Difference"
        )
        self.api(self.cash, "approve", 403, shift=s, version=2, reason="Self")
        self.api(self.finance, "approve", shift=s, version=2, reason="Reviewed")
