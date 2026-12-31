"""Critical service reconciliation and migration checks using synthetic tenants."""

import unittest
from copy import copy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from backend.infrastructure.storage import CloudStore
from operations import recovery
from operations.handover import handover
from tests import test_operations as ops
from tests import test_outpatient as opd
from tests import test_registration as reg
from tests.test_offline import reopen, saved


class Finance(unittest.TestCase):
    setUp = ops.Operations.setUp
    login = ops.Operations.login
    post = ops.Operations.post
    board = ops.Operations.board
    command = ops.Operations.command
    api = ops.Operations.api
    order = ops.Operations.order
    act = opd.Outpatient.act

    def test_paged_and_closed(self):
        tests = ["Fictional " + str(i) for i in range(13)]
        ids = self.order(tests, [{"name": tests[-1], "destination": "External"}])
        last = self.api(self.finance, "reconciliation", read=True, day=self.day, page=1)
        self.assertEqual(len(last["items"]), 1)
        self.assertEqual(last["items"][0]["state"], "External")
        self.assertFalse(last["items"][0]["issue"])

        def ledger():
            return self.act(self.a, "home")["report"]

        report = ledger()
        data = {
            "day": self.day,
            "count": len(report["entries"]),
            "opening": 0,
            "counted": 0,
            "shiftRevision": report.get("shiftRevision", 0),
        }
        self.act(self.a, "close-day", 409, **data)
        note = "Finance will review tomorrow"
        self.act(
            self.a,
            "close-day",
            **data,
            chargeRevision=report["reconciliation"]["revision"],
            followUp=note,
        )
        self.api(
            self.b, "cancel", id=ids[0], revision=1, reason="Cancelled after cash close"
        )
        current = ledger()
        self.assertEqual(current["close"]["reconciliation"]["followUp"], note)
        self.assertGreater(
            current["reconciliation"]["revision"], report["reconciliation"]["revision"]
        )

        def drop_pointer(get, put):
            key = "order-" + ids[0]
            order = get(key)
            order.pop("financeSlot")
            put(key, order)

        self.store.run(drop_pointer)
        audit = self.api(self.cash, "order-coverage", read=True)
        self.assertEqual(audit["checked"], 13)
        self.assertEqual([x["id"] for x in audit["exceptions"]], [ids[0]])

    def snapshot(self):
        store = copy(self.store.root)
        if isinstance(store, CloudStore):
            store.docs = store.ref((opd.CODE, "live")).parent
        scope = "test/" + opd.CODE
        password = uuid4().hex
        # Small pages prove that a clinic is read across several requests.
        with patch.object(recovery, "PAGE", 7):
            blob = saved(store, scope, password)
        with TemporaryDirectory() as folder:
            counts = handover(
                BytesIO(blob), scope, password, Path(folder) / "handover"
            )
        self.assertGreater(counts["visits"], 0)
        self.assertGreater(counts["orders"], 0)
        return reopen(blob, scope, password)

    def test_review(self):
        def read():
            return self.api(
                self.finance, "reconciliation", read=True, day=self.day, page=0
            )

        def account():
            return self.api(self.finance, "account", read=True, patient=self.pid)

        lab, other = self.order(["Complete blood count", "Other"], [])
        self.api(self.lab, "reconciliation", 403, read=True, day=self.day)
        original = read()
        self.assertEqual(original["totals"]["states"], {"Pending": 2})
        self.api(self.b, "cancel", id=other, revision=1, reason="Not required")
        self.command(self.b, "finish", self.second, 2, id=self.t["record"])
        self.api(self.lab, "accept", id=lab, revision=1, queue="Lab A")
        for i, action in enumerate(("collect", "receive", "perform"), 2):
            self.api(
                self.lab,
                action,
                id=lab,
                revision=i,
                accession="A1",
                patient=self.pid,
                identity=self.pid[-6:].upper(),
            )
        review = {
            "day": self.day,
            "page": 0,
            "stamp": original["stamp"],
            "reason": "Finance to invoice today",
        }
        self.api(self.cash, "review-charges", 403, **review)
        self.api(self.finance, "review-charges", 409, **review)
        review["stamp"] = read()["stamp"]
        key = str(uuid4())
        saved = self.api(self.finance, "review-charges", key=key, **review)
        self.assertEqual(
            self.api(self.finance, "review-charges", key=key, **review), saved
        )
        self.assertEqual(read()["totals"]["reviewed"], 1)
        shift = self.api(self.finance, "open", opening=0, till="Main")["id"]
        line = next(
            k for k, v in account()["charges"].items() if v["category"] == "Laboratory"
        )
        self.api(
            self.finance,
            "price",
            patient=self.pid,
            version=account()["version"],
            shift=shift,
            line=line,
            mode="Waived",
            reason="Authorised exemption",
        )
        self.assertEqual(read()["totals"]["reviewed"], 0)
        self.api(
            self.finance,
            "invoice",
            lines=list(account()["charges"]),
            shift=shift,
            version=account()["version"],
            patient=self.pid,
        )
        result = read()
        self.assertEqual(
            result["totals"]["states"], {"Billed": 1, "Waived": 1, "Cancelled": 1}
        )
        self.assertFalse(any(x["issue"] for x in result["items"]), result["items"])
        history = self.api(self.cash, "charge-history", read=True, day=self.day)["days"]
        self.assertEqual(len(history), 14)
        self.assertEqual(history[0]["unreviewed"], 1)
        self.api(
            self.finance, "review-charges", day=self.day, page=0, stamp=result["stamp"]
        )
        check = self.snapshot()
        self.assertTrue(check["compared"])
        self.assertEqual(check["controls"]["reviewed_pages"], 1)
        self.assertEqual(check["controls"]["charges"], 2)
        self.assertEqual(check["controls"]["invoice_paise"], result["totals"]["billed"])

        def duplicate(get, put):
            name = "account-" + self.site + "-" + self.pid
            data = get(name)
            data["charges"][uuid4().hex] = get("source-Laboratory-" + lab)["original"]
            put(name, data)

        self.store.run(duplicate)
        self.assertIn("Duplicate charge", [x["issue"] for x in read()["items"]])
        with self.assertRaises(ValueError):
            self.snapshot()


class Migration(unittest.TestCase):
    setUp = reg.Registration.setUp
    login = reg.Registration.login
    board = reg.Registration.board
    post = reg.Registration.post
    command = reg.Registration.command
    op = reg.Registration.op

    def test_staging(self):
        phone = "9000000190"
        source = {
            "source": "Example",
            "rows": [{"name": "Fiction", "phone": phone, "external_id": "001"}],
        }
        sig = self.op("preview", client=self.a, **source)["signature"]
        batch = self.op("stage", client=self.a, **source, picks=["new"], signature=sig)
        report = self.op("rehearse", client=self.a, **batch, signature=sig)
        self.assertEqual(report["created"], 1)
        self.assertFalse(self.op("lookup", phone=phone)["people"])
        self.op("discard", client=self.a, **batch)
        receipt = self.op("import-history", client=self.a)["items"][0]
        self.assertTrue(receipt["rehearsed"] and receipt["result"]["discarded"])
        self.assertFalse(self.op("lookup", phone=phone)["people"])
        data = {
            "steps": [
                "team",
                "fields",
                "migration",
                "rehearsal",
                "downtime",
                "restore",
            ],
            "fields": [],
            "revision": 0,
        }
        self.op("configure", 409, self.a, **data)
        self.op(
            "configure",
            client=self.a,
            **data,
            restore={"matched": True, "records": 10, "recoveryMs": 950},
        )
        self.assertIn("completedAt", self.op("home", client=self.a)["config"])
