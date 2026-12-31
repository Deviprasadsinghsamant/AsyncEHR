"""Owner-only operational records remain separate from clinical care."""

import unittest
from datetime import date
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.admin.invoices import financial_year
from backend.admin.owner import bootstrap
from backend.scheduling.queue import today
from tests import test_records as fx


class Business(unittest.TestCase):
    def test_isolation_and_receipts(self):
        case = fx.RecordTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        bootstrap(fx.main.store, "9000000077", "Owner", fx.PASS)
        owner = TestClient(fx.main.app, headers=fx.H)
        self.assertEqual(
            owner.post(
                "/api/admin/login", json={"phone": "9000000077", "password": fx.PASS}
            ).status_code,
            200,
        )
        code = owner.post(
            "/api/admin", json={"action": "create", "name": "Fictional clinic"}
        ).json()["selected"]
        base = {"clinic": code, "month": str(today().date())[:7]}

        def command(action, status=200, **fields):
            r = owner.post(
                "/api/admin", json={**base, "action": "ops-" + action, **fields}
            )
            self.assertEqual(r.status_code, status, r.text)
            return r.json()

        self.assertEqual(
            case.staff.post(
                "/api/admin", json={**base, "action": "ops-read"}
            ).status_code,
            401,
        )
        command("read", 404, clinic="org-" + 12 * "f")
        self.assertEqual(command("read")["revision"], 0)

        def write(action, v, status=200, **data):
            return command(
                action,
                status,
                revision=v,
                request_id=uuid4().hex,
                data={"reference": "ABC-001", **data},
            )

        write("check", 0, step=command("read")["steps"][0], complete=True)
        write("open", 0, 409, category="Billing", severity="High")
        write("open", 1, category="Billing", severity="High")
        ticket = next(iter(command("read")["open"]))
        write("resolve", 2, id=ticket)
        args = {
            "revision": 3,
            "data": {"amount": 9900, "reference": "SUB-01", "due": str(today().date())},
            "request_id": uuid4().hex,
        }
        command("issue", **args)
        command("issue", **args)
        target = command("read")["invoice"]["id"]
        write("payment", 4, 422, id=target, amount=990)
        write("payment", 4, id=target, amount=9900)
        write("reverse", 5, id=target)
        write("payment", 6, 409, id=target, amount=9900)
        self.assertIsNone(command("read", clinic="asyncbros")["invoice"])
        self.assertEqual(command("read")["invoice"]["status"], "Outstanding")

        # Invoices are printable once both sides are known, with GST only if registered.
        write("void", 6, id=target)
        ours = dict(
            name="Example Software",
            address="1 Example Road\nPune 411001",
            state="27",
            service="Clinic software",
            upi="example@bank",
            profileRevision=0,
        )
        write("profile", 7, 422, **{**ours, "gstin": "27AAPFU0939F1ZW"})
        write("profile", 7, 422, **{**ours, "gstin": "27AAPFU0939F1ZV"})
        write("profile", 7, 422, **{**ours, "upi": "not a upi id"})
        taxed = dict(ours, gstin="27aapfu0939f1zv", sac="998314", rate=18)
        write("profile", 7, 422, **{**taxed, "state": "29"})
        write("profile", 7, **taxed)
        write("profile", 8, 409, **taxed)
        bill = dict(amount=99999, due=str(today().date()))
        write("issue", 8, 422, **bill)
        limit = dict(bill, amount=100000000)
        near = dict(name="Fictional clinic", address="2 Example Road", state="27")
        write("customer", 8, **near)
        write("issue", 9, 422, **limit)
        write("issue", 9, **bill)
        first = command("read")["invoice"]
        self.assertEqual(
            first["tax"], dict(price=99999, rate=18, cgst=9000, sgst=9000, igst=0)
        )
        self.assertEqual(first["amount"], 117999)
        write("payment", 10, 422, id=first["id"], amount=99999)
        write("void", 10, id=first["id"])
        write("customer", 11, **{**near, "state": "29"})
        write("issue", 12, **bill)
        second = command("read")["invoice"]
        self.assertEqual((second["tax"]["cgst"], second["tax"]["igst"]), (0, 18000))
        self.assertEqual(second["buyer"]["stateName"], "Karnataka")
        # One unbroken series, short enough for a GST invoice.
        serials = [int(b["number"].rpartition("/")[2]) for b in (first, second)]
        self.assertEqual(serials, [2, 3])
        self.assertLessEqual(len(second["number"]), 16)
        # Changing our details later leaves the sent invoice alone.
        write("profile", 13, **{**ours, "name": "New name", "profileRevision": 1})
        after = command("read")
        self.assertEqual(after["invoice"]["seller"]["name"], "Example Software")
        self.assertEqual(after["profile"]["gstin"], "")

    def test_invoice_year(self):
        self.assertEqual(financial_year(date(2027, 3, 31)), "26-27")
        self.assertEqual(financial_year(date(2027, 4, 1)), "27-28")
