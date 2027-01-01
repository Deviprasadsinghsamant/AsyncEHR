"""The pharmacy from the supplier's delivery to the patient's bill and back."""

import csv
import json
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from backend.demo_pharmacy import MEDICINES, seed_pharmacy
from backend.operations import common
from backend.pharmacy import counter, shop, stock
from operations.handover import Folder, pharmacy
from operations.recovery import records
from tests import test_library
from tests import test_operations as ops
from tests import test_outpatient as opd

EXAMPLES = json.loads(
    (Path(__file__).parent / "pharmacy_bills.json").read_text(encoding="utf8")
)
SETTINGS = dict(
    name="Example Pharmacy",
    address="1 Example Road",
    phone="",
    licence="EX-20-0001, EX-21-0001",
    pharmacist="Mira Pharmacy",
    registration="EX-PH-1",
    tax="Regular",
    gstin="27ABCDE1234F1Z0",
    prefix="ph",
    approve=100000,
    discount=10,
    returnDays=7,
)


def month(days):
    return str(opd.today().date() + timedelta(days=days))[:7]


def medicine(name, **more):
    row = dict(
        name=name,
        maker="Example Labs",
        ingredient="",
        medicine="",
        unit="Tablet",
        size=10,
        loose=True,
        schedule=shop.OPEN,
        hsn="3004",
        rate=5,
        barcode="",
        rack="A1",
        reorder=20,
        target=100,
    )
    return dict(row, **more)


class Amounts(unittest.TestCase):
    def test_worked_examples(self):
        for x in EXAMPLES["lines"]:
            found = counter.line_amounts(
                *[x[k] for k in ("mrp", "size", "units", "percent", "rate")],
                x["registered"],
            )
            self.assertEqual(found, {k: x[k] for k in found}, x)
            self.assertEqual(found["taxable"] + found["tax"], found["net"])
            self.assertLessEqual(found["gross"] * x["size"], x["mrp"] * x["units"])
        for x in EXAMPLES["totals"]:
            self.assertEqual(counter.payable(x["total"]), x["amount"])

    def test_numbers_restart_each_financial_year(self):
        now = opd.today()
        book = dict(prefix="PH", numbers={})
        march = now.replace(year=2027, month=3, day=31)
        april = now.replace(year=2027, month=4, day=1)
        found = [shop.number(book, "bill", x) for x in (march, march, april)]
        self.assertEqual(
            found, ["PH/26-27/000001", "PH/26-27/000002", "PH/27-28/000001"]
        )
        self.assertEqual(shop.number(book, "credit", march), "PHR/26-27/000001")
        self.assertLessEqual(len(shop.number(book, "credit", march)), 16)


class Pharmacy(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    care = opd.Outpatient.act
    api = ops.Operations.api
    chart = test_library.Library.chart
    write = test_library.Library.write

    def setUp(self):
        ops.Operations.setUp(self)
        self.p = self.login(phone="9000000066")

    def ask(self, c, action, status=200, **fields):
        return self.send(c, "v2/pharmacy/read", action, status, **fields)

    def act(self, c, action, status=200, **fields):
        return self.send(c, "v2/pharmacy", action, status, **fields)

    def send(self, c, path, action, status, **fields):
        fields.setdefault("facility", self.site)
        return self.post(
            c, path, status, request_id=str(uuid4()), action=action, data=fields
        )

    def grant(self, through="2099-12-31"):
        found = self.post(
            self.a,
            "v2/operations/read",
            request_id=str(uuid4()),
            action="grants",
            data=dict(facility=self.site),
        )
        key = next(k for k, v in found["people"].items() if v["role"] == "Pharmacist")
        self.api(self.a, "grant", user=key, revision=found["revision"], through=through)

    def open(self, **more):
        self.grant()
        self.act(self.a, "settings", version=0, **dict(SETTINGS, **more))

    def shelf(self, key=None):
        found = self.ask(self.p, "shelves")["items"]
        return found if key is None else found[key]

    def batch(self, key, lot):
        return self.shelf(key)["batches"].get(shop.batch_id(lot))

    def saved(self):
        """Every record of this clinic, read the way the records export does."""
        root, code = self.store.root, self.store.code
        if not hasattr(root, "docs"):
            return dict(records(root, code))
        # The simulator keeps each clinic under the test's own root.
        inside = root.docs.document(code).collection("records")
        return dict(records(SimpleNamespace(docs=inside)))

    def supplier(self):
        return self.act(
            self.p,
            "supplier",
            name="Example Distributors",
            address="2 Example Road",
            licence="EX-20B-9",
            phone="",
            gstin="",
            days=30,
        )["id"]

    def line(self, key, lot="L-1", **more):
        row = dict(
            item=key,
            lot=lot,
            expiry=month(400),
            packs=10,
            free=0,
            size=10,
            cost=5000,
            rate=5,
            mrp=10000,
        )
        return dict(row, **more)

    def fill(self, *lines, **more):
        return self.act(self.p, "receive", opening=True, lines=list(lines), **more)

    def till(self):
        return self.act(self.p, "open-till", till="Pharmacy", opening=50000)["id"]

    def sale(self, status=200, **fields):
        row = dict(
            basis="none",
            name="Walk-in person",
            method="Cash",
            confirmed=True,
            discount=0,
        )
        return self.act(self.p, "sell", status, **dict(row, **fields))

    def take(self, key, lot, units, **more):
        return dict(item=key, batch=shop.batch_id(lot), units=units, **more)

    def sign(self, *rx):
        saved = self.write(
            "save",
            previousDraft="",
            complaint="Fever",
            tests=[],
            orderDetails=[],
            rx=[
                dict(id=x, dose="1", route="Oral", timing="", duration="5 days",
                     quantity="10", directions="")
                for x in rx
            ],
        )  # fmt: skip
        return self.write(
            "sign",
            previousDraft=saved["draft"],
            draft=saved["draft"],
            reviewed=True,
            manual=True,
        )["documentId"]

    def listed(self, *names):
        """Add medicines to the clinic's own list, which doctors prescribe from."""
        for n, name in enumerate(names):
            self.care(
                self.a, "catalogue-change", kind="medicines", revision=n, name=name
            )
        found = self.ask(self.p, "medicines")["items"]
        return [next(x["id"] for x in found if x["name"] == n) for n in names]

    def test_access_and_settings(self):
        self.ask(self.desk, "home", 403)
        self.ask(self.cash, "home", 403)
        self.assertEqual(self.ask(self.p, "home")["sites"], {})
        self.ask(self.p, "desk", 403)
        self.grant()
        self.assertEqual(list(self.ask(self.p, "home")["sites"]), [self.site])
        # The pharmacist's access does not open laboratory work or accounts.
        self.api(self.p, "orders", 403, read=True)
        self.api(self.p, "accounts", 403, read=True)
        desk = self.ask(self.p, "desk")
        self.assertEqual((desk["ready"], desk["till"]), (False, None))
        self.act(self.p, "add-items", 409, items=[medicine("Example")])
        self.act(self.p, "settings", 403, version=0, **SETTINGS)
        wrong = dict(SETTINGS, gstin="27ABCDE1234F1Z1")
        self.act(self.a, "settings", 422, version=0, **wrong)
        none = dict(SETTINGS, tax="Not registered")
        self.act(self.a, "settings", 422, version=0, **none)
        self.act(self.a, "settings", version=0, **dict(none, gstin=""))
        self.act(self.a, "settings", 409, version=0, **dict(none, gstin=""))
        self.act(
            self.a, "settings", 422, version=1, **dict(none, gstin="", prefix="P1")
        )
        found = self.ask(self.finance, "desk")
        self.assertEqual(found["rights"], ["approve", "pay", "read"])
        self.assertNotIn("numbers", found["settings"])
        for person in (self.a, self.finance):
            self.act(person, "sell", 403)
            self.act(person, "add-items", 403)
            self.ask(person, "search", 403, phone="9000000110")
        self.act(self.p, "unknown", 422)
        self.grant("")
        self.ask(self.p, "desk", 403)

    def test_medicine_list(self):
        self.open()
        added = self.act(
            self.p, "add-items", items=[medicine("Example 500"), medicine("Other")]
        )
        self.assertEqual([x["id"] for x in added["items"]], [0, 1])
        for wrong in (
            dict(schedule="Schedule X"),
            dict(size=0),
            dict(rate=41),
            dict(barcode="12"),
            dict(reorder=5, target=1),
            dict(loose=None),
        ):
            self.act(self.p, "add-items", 422, items=[medicine("New", **wrong)])
        self.act(self.p, "add-items", 409, items=[medicine("EXAMPLE-500")])
        self.act(
            self.p,
            "add-items",
            409,
            items=[medicine("New"), medicine("new ")],
        )
        self.assertEqual(len(self.shelf()), 2)
        code = dict(barcode="8901234567890")
        x = self.shelf(1)
        self.act(
            self.p, "amend", id=1, version=x["version"], **medicine("Other", **code)
        )
        self.act(self.p, "amend", 409, id=1, version=x["version"], **medicine("Other"))
        self.act(self.p, "add-items", 409, items=[medicine("Third", **code)])
        self.act(self.p, "amend", id=1, version=x["version"] + 1, active=False)
        self.act(self.p, "add-items", items=[medicine("Third", **code)])
        back = dict(id=1, version=x["version"] + 2, active=True)
        self.act(self.p, "amend", 409, **back)
        # A long list fills several shelves.
        self.act(self.p, "add-items", items=[medicine(f"Item {n}") for n in range(70)])
        self.assertEqual([x["id"] for x in self.shelf()], list(range(73)))

    def test_ordering_and_deliveries(self):
        self.open()
        self.act(
            self.p, "add-items", items=[medicine("Example 500"), medicine("Syrup")]
        )
        s = self.supplier()
        order = dict(supplier=s, lines=[dict(item=0, packs=10, cost=5000)])
        small = self.act(self.p, "order", **order)
        self.assertEqual(small["status"], "Approved")
        self.assertEqual(self.shelf(0)["ordered"], 100)
        big = self.act(
            self.p,
            "order",
            supplier=s,
            lines=[dict(item=0, packs=30, cost=5000), dict(item=1, packs=1, cost=100)],
        )
        self.assertEqual(big["status"], "Waiting for approval")
        self.assertEqual(self.shelf(0)["ordered"], 100)
        for person in (self.a, self.finance):
            work = person.get(opd.BASE + "v2/actions").json()["items"]
            self.assertIn(big["id"], [x["id"] for x in work if x["kind"] == "counter"])
        decide = dict(id=big["id"], revision=1, approve=True)
        self.act(self.p, "decide", 403, **decide)
        self.act(self.a, "decide", 422, **dict(decide, approve=False))
        self.act(self.a, "decide", **decide)
        self.act(self.finance, "decide", 409, **decide)
        self.assertEqual(self.shelf(0)["ordered"], 400)

        bill = dict(
            supplier=s,
            order=big["id"],
            number="INV 7",
            date=str(opd.today().date()),
            total=84000,
        )
        two = [
            self.line(0, "L-1", packs=10, free=1),
            self.line(1, "S1", packs=3, size=1, cost=10000, mrp=15000),
        ]
        self.act(self.p, "receive", 422, **dict(bill, total=80000), lines=two)
        for wrong in (
            dict(expiry=month(-60)),
            dict(expiry=month(40)),
            dict(cost=9900, mrp=10000),
            dict(lot="--"),
            dict(expiry="2027"),
        ):
            self.act(self.p, "receive", 422, **bill, lines=[self.line(0, **wrong)])
        self.act(self.p, "receive", 422, **bill, lines=[two[0], self.line(0, "l1")])
        receipt = self.act(self.p, "receive", **bill, lines=two)["id"]
        x, b = self.shelf(0), self.batch(0, "L-1")
        # GST is claimed back, so the stock is valued without it. Free packs count.
        self.assertEqual((b["units"], b["value"], x["ordered"]), (110, 50000, 300))
        self.assertEqual(self.shelf(1)["ordered"], 0)
        self.act(self.p, "receive", 409, **dict(bill, number="inv-7"), lines=two)
        self.act(
            self.p,
            "receive",
            409,
            **dict(bill, number="INV 8", total=52500),
            lines=[self.line(0, "L 1", mrp=9900)],
        )
        found = self.ask(self.a, "buying")
        self.assertEqual(found["suppliers"][0]["owed"], 84000)
        status = {x["id"]: x["status"] for x in found["orders"]}
        self.assertEqual(status[big["id"]], "Part received")
        self.assertEqual(self.ask(self.a, "receipt", id=receipt)["licence"], "EX-20B-9")
        o = self.ask(self.p, "order", id=big["id"])
        self.act(self.p, "close-order", id=o["id"], revision=o["revision"], note="Ends")
        self.assertEqual(self.shelf(0)["ordered"], 100)

        pay = dict(
            supplier=s,
            version=1,
            amount=34000,
            method="UPI",
            reference="TEST-1",
            date=str(opd.today().date()),
            confirmed=True,
        )
        self.act(self.p, "pay", 403, **pay)
        self.act(self.finance, "pay", 422, **dict(pay, amount=84001))
        self.act(self.finance, "pay", **pay)
        # Stock goes back only after it has been set aside.
        rows = [self.take(0, "L-1", 100)]
        self.act(self.p, "send-back", 409, supplier=s, credit=60000, rows=rows)
        self.act(self.p, "aside", reason="Recalled", rows=rows)
        self.act(self.p, "send-back", supplier=s, credit=60000, rows=rows)
        found = self.ask(self.a, "supplier", supplier=s)
        self.assertEqual(
            [(x["kind"], x["amount"], x["owed"]) for x in found["items"]],
            [
                ("Sent back", -60000, 0),
                ("Payment", -34000, 50000),
                ("Delivery", 84000, 84000),
            ],
        )
        self.assertEqual(found["supplier"]["credit"], 10000)
        self.assertEqual(self.batch(0, "L-1")["units"], 10)
        # The credit comes off the next bill.
        self.act(
            self.p,
            "receive",
            supplier=s,
            number="INV 9",
            date=bill["date"],
            total=52500,
            lines=[self.line(0, "L-2")],
        )
        found = self.ask(self.a, "supplier", supplier=s)["supplier"]
        self.assertEqual((found["owed"], found["credit"]), (42500, 0))
        totals = self.ask(self.a, "month", month=str(opd.today().date())[:7])
        self.assertEqual(
            [totals[k] for k in ("deliveries", "bought", "paid", "returned")],
            [2, 136500, 34000, 60000],
        )

    def test_stock_checks(self):
        self.open()
        self.act(self.p, "add-items", items=[medicine("Example 500")])
        self.fill(self.line(0, "L-1"), self.line(0, "L-2", expiry=month(200)))
        one = self.take(0, "L-1", 30)
        where = dict(item=0, batch=one["batch"])
        self.act(self.p, "count", 409, **where, expected=99, counted=95, reason="Count")
        self.act(
            self.p, "count", 422, **where, expected=100, counted=100, reason="Count"
        )
        self.act(self.p, "count", **where, expected=100, counted=90, reason="Count")
        self.assertEqual(self.batch(0, "L-1")["value"], 45000)
        self.act(self.p, "aside", 422, reason="Other", rows=[one])
        self.act(self.p, "aside", 409, reason="Damaged", rows=[dict(one, batch="x")])
        self.act(self.p, "aside", reason="Damaged", rows=[one])
        b = self.batch(0, "L-1")
        self.assertEqual((b["units"], b["aside"], b["value"]), (60, 30, 45000))
        self.act(self.p, "destroy", 409, **where, units=31, reason="Broken strips")
        self.act(self.p, "destroy", **where, units=20, reason="Broken strips")
        self.act(self.p, "restore", **where, units=10, reason="Checked, sound")
        b = self.batch(0, "L-1")
        self.assertEqual((b["units"], b["aside"], b["value"]), (70, 0, 35000))
        self.act(self.p, "reprice", **where, mrp=9000, reason="Price cut")
        self.act(self.a, "count", 403, **where, expected=70, counted=1, reason="Count")
        moves = self.ask(self.a, "trace", item=0, lot="l1")["moves"]
        self.assertEqual(
            [x["kind"] for x in moves],
            [
                "MRP changed",
                "Back on sale",
                "Destroyed",
                "Set aside",
                "Counted",
                "Opening stock",
            ],
        )
        lost = self.ask(self.a, "month", month=str(opd.today().date())[:7])["lost"]
        self.assertEqual(lost, 15000)
        self.assertFalse(self.ask(self.p, "trace", item=0, lot="NONE")["found"])
        # History stays readable after it moves to older records.
        with patch.object(stock, "RECENT", 3):
            for n in range(4):
                self.act(
                    self.p,
                    "count",
                    **where,
                    expected=70 + n,
                    counted=71 + n,
                    reason="C",
                )
        found = self.ask(self.p, "trace", item=0, lot="L-1")
        self.assertEqual((len(found["moves"]), found["older"] > 0), (10, True))
        self.assertEqual(found["moves"][-1]["kind"], "Opening stock")

    def test_sale_without_prescription(self):
        self.open()
        strong = medicine("Strong", schedule=shop.H1)
        whole = medicine("Whole packs", loose=False)
        self.act(self.p, "add-items", items=[medicine("Example 500"), strong, whole])
        self.fill(*[self.line(n, "L-1") for n in range(3)])
        lines = [self.take(0, "L-1", 4)]
        self.sale(409, lines=lines, total=4000)
        self.till()
        self.act(self.p, "open-till", 409, till="Second", opening=0)
        self.sale(409, lines=lines, total=3999)
        self.sale(422, lines=lines, total=4000, confirmed=False)
        self.sale(422, lines=lines, total=4000, method="UPI")
        self.sale(422, lines=lines, total=3200, discount=20)
        self.sale(422, lines=lines * 2, total=8000)
        self.sale(409, lines=[self.take(0, "L-1", 101)], total=101000)
        self.sale(422, lines=[self.take(2, "L-1", 4)], total=4000)
        self.sale(409, lines=[self.take(1, "L-1", 4)], total=4000)
        paid = dict(method="UPI", reference="test-22")
        done = self.sale(lines=lines, total=3600, discount=10, **paid)
        self.sale(409, lines=lines, total=3600, discount=10, **paid)
        self.assertEqual(done["items"][0]["batches"], self.shelf(0)["batches"])
        self.assertRegex(done["number"], r"^PH/\d\d-\d\d/000001$")
        c = self.ask(self.a, "sale", number=done["number"].lower())
        self.assertEqual(
            [c[k] for k in ("gross", "discount", "total", "amount", "name")],
            [4000, 400, 3600, 3600, "Walk-in person"],
        )
        self.assertEqual(c["tax"], {"5": {"taxable": 3429, "tax": 171}})
        self.assertEqual(self.batch(0, "L-1")["units"], 96)
        till = self.ask(self.p, "desk")["till"]
        self.assertEqual((till["receipts"], till["cash"]), (3600, 0))
        day = self.store.run(lambda get, put: get("money-" + self.day))
        self.assertEqual(day["pharmacy"], {"sales": 3600, "refunds": 0})
        self.assertEqual((day["billed"], day["captured"]), (3600, 3600))

        # Expired stock cannot be sold, whatever the screen asks for.
        def spoil(get, put):
            key = shop.address(self.site, 0)
            page = get(key)
            for b in page["0"]["batches"].values():
                b["expiry"] = "2020-01-31"
            put(key, page)

        self.store.run(spoil)
        self.sale(409, lines=lines, total=4000)
        self.act(self.p, "aside", reason="Expired", rows=[self.take(0, "L-1", 96)])
        self.act(
            self.p,
            "restore",
            409,
            item=0,
            batch=shop.batch_id("L-1"),
            units=1,
            reason="No",
        )
        # Closing with a difference needs a reason, and someone else to approve it.
        self.act(
            self.p, "close-till", 422, version=till["version"], counted=49000, reason=""
        )
        self.act(
            self.p,
            "close-till",
            version=till["version"],
            counted=49000,
            reason="Short by ten rupees",
        )
        waiting = self.ask(self.a, "desk")["differences"]
        self.assertEqual(
            [
                [x[k] for k in ("expected", "counted", "variance", "reason")]
                for x in waiting
            ],
            [[50000, 49000, -1000, "Short by ten rupees"]],
        )
        work = self.a.get(opd.BASE + "v2/actions").json()["items"]
        self.assertIn("Approve a till difference", [x["title"] for x in work])
        row = dict(shift=waiting[0]["id"], version=waiting[0]["version"], reason="Seen")
        self.act(self.p, "approve-till", 403, **row)

        # Later tills must not push it out of sight.
        def busy(get, put):
            key = "shifts-" + self.site
            head, page = get(key), get(key + "-0")
            for n in range(common.PAGE - len(page)):
                page[f"x{n}"] = {"id": f"x{n}", "state": "Closed"}
            put(key + "-0", page)
            put(key + "-1", {"y": {"id": "y", "state": "Closed"}})
            put(key, dict(head, size=common.PAGE + 1))

        self.store.run(busy)
        self.assertEqual(len(self.ask(self.a, "desk")["differences"]), 1)

        # A manager cannot use this page to approve a cashier's billing till.
        def billing(desk):
            def change(get, put):
                key = "shift-" + row["shift"]
                put(key, dict(get(key), desk=desk))

            self.store.run(change)

        billing("Billing")
        self.act(self.a, "approve-till", 403, **row)
        billing("Pharmacy")
        self.act(self.a, "approve-till", **row)
        self.assertEqual(self.ask(self.a, "desk")["differences"], [])
        self.till()

    def test_prescription_sale_and_return(self):
        self.open()
        known = self.listed("Example 500", "Example 250")
        self.act(
            self.p,
            "add-items",
            items=[
                medicine("Example 500", medicine=known[0], schedule=shop.H1),
                medicine("Unlinked 250", schedule=shop.H),
                medicine("Balm", unit="tube", size=1),
            ],
        )
        self.fill(
            self.line(0, "L-1"),
            self.line(1, "L-1"),
            self.line(2, "L-1", size=1, packs=5, cost=4000, mrp=6050),
        )
        key = self.sign(*known)
        work = self.p.get(opd.BASE + "v2/actions").json()["items"]
        self.assertEqual(
            [(x["kind"], x["title"]) for x in work], [("counter", "Fill prescriptions")]
        )
        queue = self.ask(self.p, "queue")["items"]
        self.assertEqual(
            [(x["id"], x["count"], x["state"]) for x in queue], [(key, 2, "Waiting")]
        )
        person = self.ask(self.p, "search", phone="9000000110")["items"][0]
        self.assertEqual(person["id"], self.pid)
        self.assertNotIn("phone", person)
        found = self.ask(self.p, "prescriptions", patient=self.pid)
        self.assertEqual(found["prescriptions"][0]["id"], key)
        self.assertEqual(len(found["prescriptions"][0]["lines"]), 2)
        self.assertNotIn("Fever", json.dumps(found))
        self.till()

        sale = dict(
            basis="clinic",
            patient=self.pid,
            prescription=key,
            address="3 Example Road",
            lines=[self.take(0, "L-1", 6, line=0, more=True)],
            total=6000,
        )
        self.sale(422, **dict(sale, address=""))
        self.sale(409, **dict(sale, lines=[self.take(0, "L-1", 6)]))
        done = self.sale(**sale)
        self.assertEqual(self.ask(self.p, "queue")["items"][0]["state"], "Part given")
        rest = [
            self.take(0, "L-1", 4, line=0),
            self.take(1, "L-1", 5, line=1),
            self.take(2, "L-1", 1),
        ]
        again = dict(sale, lines=rest, total=15000)
        self.sale(422, **again)
        rest[1]["agreed"] = "Dr. Example"
        second = self.sale(**again)
        self.assertEqual(self.ask(self.p, "queue")["items"][0]["state"], "Given")
        more = dict(sale, lines=[self.take(0, "L-1", 1, line=0)], total=1000)
        self.sale(422, **more)
        self.sale(**more, repeat="Repeat once after 5 days")
        register = self.ask(self.a, "h1", month=self.day[:7])["items"]
        self.assertEqual([x["units"] for x in register], [1, 4, 6])
        self.assertEqual(register[0]["address"], "3 Example Road")
        sold = self.ask(self.p, "trace", item=0, lot="L-1")["moves"]
        self.assertEqual(sold[0]["who"], "Test person")
        self.assertEqual(sold[0]["phone"][-10:], "9000000110")

        # The bill is on the chart and in the patient's portal, without costs.
        timeline = self.care(self.a, "view", patient=self.pid)["chart"]["timeline"]
        bills = [x for x in timeline if x["kind"] == counter.BILL]
        self.assertEqual((len(bills), bills[0]["released"]), (3, True))
        doc = self.care(self.a, "document", patient=self.pid, id=bills[0]["id"])
        self.assertNotIn('"cost"', json.dumps(doc))

        # A bill of 150.50 was rounded down to 150. A full return gives back 150.
        c = self.ask(self.p, "sale", id=second["id"])
        self.assertEqual((c["total"], c["amount"]), (15050, 15000))
        refund = dict(id=c["id"], revision=1, reason="Did not need", method="Cash")
        part = dict(refund, confirmed=True, lines=[dict(line=0, units=2)], total=1993)
        self.act(self.p, "refund", 409, **dict(part, total=2000))
        self.act(self.p, "refund", **part)
        self.act(self.p, "refund", 409, **part)
        b = self.batch(0, "L-1")
        self.assertEqual((b["units"], b["aside"]), (89, 2))
        rest = [
            dict(line=0, units=2, resell=True),
            dict(line=1, units=5),
            dict(line=2, units=1),
        ]
        last = dict(part, revision=2, lines=rest, total=13007)
        self.act(self.p, "refund", 409, **dict(last, lines=[dict(line=0, units=3)]))
        self.act(self.p, "refund", **last)
        c = self.ask(self.p, "sale", id=second["id"])
        self.assertEqual((c["refunded"], len(c["credits"])), (15000, 2))
        totals = self.ask(self.a, "month", month=self.day[:7])
        self.assertEqual(
            [totals[k] for k in ("bills", "sales", "refunds", "refunded")],
            [3, 22000, 2, 15000],
        )
        self.assertEqual(totals["methods"], {"Cash": 7000})
        self.assertEqual(
            totals["tax"]["5"]["taxable"] + totals["tax"]["5"]["tax"], 7000
        )
        till = self.ask(self.p, "desk")["till"]
        self.assertEqual(till["cash"], 7000)

        def older(get, put):
            row = get("shop-sale-" + done["id"])
            row["at"] = str(opd.today().date() - timedelta(days=8)) + row["at"][10:]
            put("shop-sale-" + done["id"], row)

        self.store.run(older)
        late = dict(part, id=done["id"], lines=[dict(line=0, units=6)], total=6000)
        self.act(self.p, "refund", 409, **late)

    def test_cancelled_and_outside_prescriptions(self):
        self.open()
        known = self.listed("Example 500")
        self.act(
            self.p,
            "add-items",
            items=[medicine("Example 500", medicine=known[0], schedule=shop.H)],
        )
        self.fill(self.line(0, "L-1"))
        key = self.sign(*known)
        self.till()
        sale = dict(
            basis="clinic",
            patient=self.pid,
            prescription=key,
            address="3 Example Road",
            lines=[self.take(0, "L-1", 5, line=0)],
            total=5000,
        )
        self.sale(**sale)
        done = self.write("correct", id=key, reason="Wrong medicine")
        self.assertTrue(done["supplied"])
        self.assertEqual(
            self.ask(self.p, "queue")["items"][0]["state"], "Cancelled by the doctor"
        )
        self.sale(409, **dict(sale, repeat="Once more"))
        plain = dict(lines=[self.take(0, "L-1", 5)], total=5000, name="")
        self.sale(409, **plain)
        outside = dict(
            basis="outside",
            name="Another person",
            phone="9000000120",
            address="4 Example Road",
            doctor="Dr. Outside",
            doctorAddress="5 Example Road",
            doctorNumber="",
            written=self.day,
            lines=[self.take(0, "L-1", 5)],
            total=5000,
        )
        self.sale(422, **dict(outside, doctor=""))
        self.sale(422, **dict(outside, address=""))
        number = self.sale(**outside)["number"]
        c = self.ask(self.p, "sale", number=number)
        self.assertEqual(c["prescriber"]["name"], "Dr. Outside")
        self.assertEqual(c["patient"], "")

    def test_leaving_clinic_gets_its_records(self):
        self.open()
        self.act(self.p, "add-items", items=[medicine("Strong", schedule=shop.H1)])
        self.act(
            self.p,
            "receive",
            supplier=self.supplier(),
            number="INV 1",
            date=self.day,
            total=52500,
            lines=[self.line(0, "L-1")],
        )
        self.till()
        done = self.sale(
            basis="outside",
            name="=Another person",
            address="4 Example Road",
            doctor="Dr. Outside",
            doctorAddress="5 Example Road",
            written=self.day,
            lines=[self.take(0, "L-1", 5)],
            total=5000,
        )
        self.act(
            self.p,
            "refund",
            id=done["id"],
            revision=1,
            reason="Changed mind",
            method="Cash",
            confirmed=True,
            lines=[dict(line=0, units=2)],
            total=2000,
        )
        rows = self.saved()
        with TemporaryDirectory() as temp:
            folder = Folder(Path(temp) / "export")
            pharmacy(rows, folder)
            found = {}
            for name in folder.counts:
                text = (folder.root / f"{name}.csv").read_text("utf-8-sig")
                found[name] = list(csv.DictReader(text.splitlines()))
        self.assertEqual(
            [
                [x[k] for k in ("Type", "Patient", "Quantity", "Amount")]
                for x in found["pharmacy-bills"]
            ],
            [
                ["Bill", "'=Another person", "5", "50.00"],
                ["Return", "'=Another person", "2", "20.00"],
            ],
        )
        self.assertEqual(
            [
                (x["Quantity"], x["Doctor"], x["Batch"])
                for x in found["schedule-h1-register"]
            ],
            [("5", "Dr. Outside", "L-1"), ("'-2", "Dr. Outside", "L-1")],
        )
        stocked = found["pharmacy-stock"][0]
        self.assertEqual((stocked["For sale"], stocked["Set aside"]), ("95", "2"))
        bought = found["pharmacy-purchases"][0]
        self.assertEqual(
            (bought["Licence"], bought["Cost with GST"]), ("EX-20B-9", "525.00")
        )

    def test_demo_opens_ready_to_use(self):
        for _ in range(2):
            seed_pharmacy(opd.fx.main.store)
        desk = self.ask(self.p, "desk")
        self.assertTrue(desk["ready"])
        found = self.ask(self.p, "shelves")["items"]
        self.assertEqual([x["name"] for x in found], [x[0] for x in MEDICINES])
        self.assertTrue(found[0]["medicine"])
        self.assertEqual(len(self.ask(self.p, "buying")["suppliers"]), 2)
        self.till()
        batch = next(iter(found[0]["batches"]))
        done = self.sale(
            name="", lines=[dict(item=0, batch=batch, units=10)], total=2400
        )
        c = self.ask(self.p, "sale", id=done["id"])
        self.assertEqual((c["name"], c["tax"]), ("Counter sale", {}))

    def test_switched_off(self):
        self.open()
        self.act(self.p, "add-items", items=[medicine("Example 500")])
        self.fill(self.line(0, "L-1"))
        self.till()
        done = self.sale(lines=[self.take(0, "L-1", 10)], total=10000)
        with patch.dict("os.environ", DISABLED_FEATURES="pharmacy.counter"):
            self.assertFalse(self.ask(self.p, "desk")["enabled"])
            self.sale(403, lines=[self.take(0, "L-1", 10)], total=10000)
            # Work already started can still be finished.
            self.act(
                self.p,
                "refund",
                id=done["id"],
                revision=1,
                reason="Changed mind",
                method="Cash",
                confirmed=True,
                lines=[dict(line=0, units=10)],
                total=10000,
            )


if __name__ == "__main__":
    unittest.main()
