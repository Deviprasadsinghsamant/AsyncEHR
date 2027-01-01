"""Health packages: one price, charged once, with every included test accounted for."""

import unittest

from tests import test_library
from tests import test_operations as ops
from tests import test_outpatient as opd


class Packages(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    api = ops.Operations.api
    chart = test_library.Library.chart
    write = test_library.Library.write

    def setUp(self):
        ops.Operations.setUp(self)
        for code, name, category in (
            ("SUGAR", "Fasting glucose", "Laboratory"),
            ("LIPID", "Lipid profile", "Laboratory"),
            ("ECHO", "Heart ultrasound", "Imaging"),
        ):
            self.tariff(code=code, name=name, category=category, price=50000)

    def tariff(self, status=200, **fields):
        book = self.api(self.finance, "settings", read=True)["catalog"]
        return self.api(
            self.finance,
            "tariff",
            status,
            **dict(dict(version=book["version"], department="Tests"), **fields),
        )

    def package(self, status=200, **fields):
        base = dict(
            code="HEART",
            name="Heart check",
            category="Package",
            price=90000,
            includes=["SUGAR", "LIPID"],
        )
        return self.tariff(status, **dict(base, **fields))

    def sign(self, tests, packages, details=(), status=200):
        saved = self.write(
            "save",
            status,
            previousDraft="",
            complaint="Health check",
            tests=tests,
            orderDetails=list(details),
            packages=[dict(code=x) for x in packages],
        )
        if status != 200:
            return saved
        draft = saved["draft"]
        return self.write("sign", previousDraft=draft, draft=draft, reviewed=True)

    def perform(self, key, accession):
        match = dict(identity=self.pid[-6:].upper(), patient=self.pid)
        for action, more in (
            ("accept", dict(queue="Lab A")),
            ("collect", dict(accession=accession, **match)),
            ("receive", dict(accession=accession, **match)),
            ("perform", dict(accession=accession, **match)),
        ):
            revision = self.api(self.lab, "order", read=True, id=key)["revision"]
            self.api(self.lab, action, id=key, revision=revision, **more)

    def account(self):
        return self.api(self.finance, "account", read=True, patient=self.pid)

    def test_price_book(self):
        self.package(422, includes=["SUGAR"])
        self.package(422, includes=["SUGAR", "SUGAR"])
        self.package(409, includes=["SUGAR", "MISSING"])
        self.package(422, price=None)
        self.package()
        again = dict(code="SUGAR", name="Fasting glucose", category="Laboratory")
        held = self.tariff(409, retire=True, price=50000, **again)
        self.assertIn("Heart check", held["detail"])
        chart = self.chart()
        self.assertEqual(
            [x["name"] for x in chart["packages"][0]["tests"]],
            ["Fasting glucose", "Lipid profile"],
        )
        self.assertNotIn("Heart check", [x["name"] for x in chart["services"]])
        self.package(retire=True)
        self.tariff(retire=True, price=50000, **again)
        self.assertEqual(self.chart()["packages"], [])

    def test_choice_is_checked(self):
        self.package()
        self.package(code="FULL", name="Full check", includes=["LIPID", "ECHO"])
        both = ["Fasting glucose", "Lipid profile"]
        self.sign(both, ["OTHER"], status=409)
        self.sign(["Heart ultrasound"], ["HEART"], status=422)
        self.sign([*both, "Heart ultrasound"], ["HEART", "FULL"], status=422)
        outside = [dict(name="Lipid profile", destination="External")]
        self.sign(both, ["HEART"], outside, status=422)

    def test_charged_once(self):
        self.package()
        orders = self.sign(
            ["Fasting glucose", "Lipid profile", "Complete blood count"], ["HEART"]
        )["orders"]
        # A later price change does not touch what was already ordered.
        self.package(price=99900)
        self.assertEqual(self.account()["charges"], {})
        self.perform(orders[0], "A1")
        lines = self.account()["charges"].values()
        self.assertEqual(
            sorted((x["category"], x["status"], x["total"]) for x in lines),
            [("Laboratory", "Included", 0), ("Package", "Pending", 90000)],
        )
        self.perform(orders[1], "A2")
        self.perform(orders[2], "A3")
        account = self.account()
        self.assertEqual(len(account["charges"]), 4)
        self.assertEqual(
            sum(x["category"] == "Package" for x in account["charges"].values()), 1
        )

        def check():
            report = self.api(self.finance, "reconciliation", read=True, day=self.day)
            return [x["issue"] for x in report["items"] if x["issue"]]

        self.assertEqual(check(), [])
        shift = self.api(self.finance, "open", opening=0, till="Main")["id"]
        self.api(
            self.finance,
            "invoice",
            patient=self.pid,
            version=account["version"],
            shift=shift,
            lines=list(account["charges"]),
        )
        self.assertEqual(self.account()["charges"], {})
        self.assertEqual(check(), [])

        # A test made free by hand is still caught.
        def tamper(get, put):
            key = "package-" + get("order-" + orders[0])["package"]["id"]
            put(key, dict(get(key), orders=[orders[1]]))

        self.store.run(tamper)
        self.assertEqual(check(), ["Unapproved price change"])


if __name__ == "__main__":
    unittest.main()
