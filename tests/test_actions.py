"""Action snapshots use fictional patients and scoped operational accounts."""

import unittest
from uuid import uuid4

from tests import test_operations as ops
from tests import test_outpatient as opd


class Pending(unittest.TestCase):
    login = ops.Operations.login
    post = ops.Operations.post
    board = ops.Operations.board
    command = ops.Operations.command
    order = ops.Operations.order
    setUp = ops.Operations.setUp
    api = ops.Operations.api

    def inbox(self, client):
        r = client.get(opd.BASE + "v2/actions")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["items"]

    def test_independent_finance_actions(self):
        from backend.actions.projections import finance

        titles = []

        def add(kind, key, title, *args, **kwargs):
            titles.append(title)

        actor = dict(id="a", role="Finance supervisor")
        row = dict(
            id="shift",
            operator="b",
            countedBy="a",
            state="Variance",
            day="2026-01-02",
            name="Case",
            till="One",
        )
        finance(actor, "shifts", [row], add)
        self.assertEqual(titles, [])
        finance(dict(actor, id="c"), "shifts", [row], add)
        self.assertEqual(titles, ["Review till variance"])
        totals = dict(id="patient", name="Case", needsPricing=1, unbilled=0, due=0)
        finance(dict(actor, role="Cashier"), "accounts", [totals], add)
        self.assertEqual(len(titles), 1)
        finance(actor, "accounts", [totals], add)
        self.assertEqual(titles[-1], "Review pricing")

    def test_settled_pages_reopen(self):
        from backend.actions.projections import page
        from backend.operations.common import PAGE, publish

        class Memory(dict):
            put = dict.__setitem__

        tx = Memory()
        key = "shifts-site"

        def save(row, state):
            publish(tx, key, row, dict(id=row["id"], state=state))

        first = {"id": "first"}
        save(first, "Open")
        for i in range(PAGE):
            save(dict(id=str(i)), "Closed")
        self.assertEqual(page(tx, key, 10)[1], 0)
        save(first, "Closed")
        self.assertEqual(page(tx, key, 10)[1], -1)
        save(first, "Open")
        self.assertEqual(page(tx, key, 10)[1], 0)
        self.assertEqual(len(page(tx, key, 0)[0]), PAGE)

    def test_overdue_referral_reassignment(self):
        from backend.clinical.records import Batch
        from backend.clinical.referrals import save

        previous = uuid4().hex
        uid = uuid4().hex
        sender = self.board(self.b)["staff"]["id"]

        def seed(get, put):
            tx = Batch(get)
            save(
                tx,
                dict(
                    id=uid,
                    source=self.t["record"],
                    sender=sender,
                    patient=self.pid,
                    name="Test person",
                    to=uuid4().hex,
                    receiver=previous,
                    recipient="Former clinician",
                    status="Pending",
                    due=self.day,
                    facility=self.site,
                ),
            )
            tx.flush(put)

        self.store.run(seed)
        self.assertTrue(any(x["id"] == uid for x in self.inbox(self.b)))
        choices = self.b.get(opd.BASE + "v2/referrals").json()["items"][0][
            "alternatives"
        ]
        target = next(x for x in choices if x["value"] == self.first)
        fields = dict(
            to=self.first,
            provider=target["provider"],
            previous=previous,
            reason="Coverage change",
        )

        def move(c, key, status=200):
            return self.post(
                c,
                "v2/referrals/" + uid,
                status,
                request_id=str(key),
                action="reassign",
                data=fields,
            )

        move(self.a, uuid4(), 403)
        key = uuid4()
        move(self.b, key)
        move(self.b, key)
        move(self.b, uuid4(), 409)
        self.assertTrue(any(x["id"] == uid for x in self.inbox(self.a)))
        self.assertNotIn(
            uid, self.store.run(lambda get, put: get("referrals-" + previous))
        )
        self.assertEqual(
            self.store.run(lambda get, put: get("referral-transfer-" + key.hex))[
                "reason"
            ],
            "Coverage change",
        )

    def test_hospital_history(self):
        self.order(["Example"], [])
        self.command(self.b, "finish", self.second, 2, id=self.t["record"])
        t = self.command(
            self.desk,
            "walkin",
            self.first,
            name="Test person",
            phone="9000000110",
            chart=self.pid,
        )
        self.assertEqual(t["patient"], self.pid)

        def read(c, status=200, **kw):
            return self.post(
                c,
                "v2/history/read",
                status,
                request_id=str(uuid4()),
                action="document" if "document" in kw else "timeline",
                data=dict(source="queue", lane=self.first, id=t["record"], **kw),
            )

        chart = read(self.a)
        visit = next(m for m in chart["timeline"] if m["kind"] == "Visit")
        self.assertEqual(read(self.a, document=visit["id"])["subject"]["id"], self.pid)
        self.assertFalse(any(m["kind"] == "Invoice" for m in chart["timeline"]))
        read(self.b, 403)
        read(self.desk, 403)
        read(self.a, 403, patient="wrong")

    def test_roles(self):
        self.assertEqual(
            opd.fx.TestClient(opd.fx.main.app).get(opd.BASE + "v2/actions").status_code,
            401,
        )
        lab, scan = self.order(
            ["Lab A", "Scan B"], [dict(name="Scan B", category="Imaging")]
        )
        for client, expected in [
            (self.lab, [lab]),
            (self.scan, [scan]),
            (self.desk, []),
            (self.finance, []),
            (self.cash, []),
            (self.verify, []),
            (self.a, []),
            (self.b, []),
            (self.login(phone="9000000077"), []),
            (self.login(phone="9000000066"), []),
        ]:
            self.assertEqual(
                [r["id"] for r in self.inbox(client) if r["kind"] == "order"], expected
            )
        self.assertEqual(
            self.desk.get(
                opd.BASE + "v2/actions?source=orders-" + self.site
            ).status_code,
            403,
        )
        self.command(self.b, "finish", self.second, 2, id=self.t["record"])
        self.assertTrue(any(r["kind"] == "account" for r in self.inbox(self.cash)))

    def test_cover_and_closure(self):
        (order,) = self.order(["Example"], [])

        def step(c, a, **d):
            rev = self.api(c, "order", read=True, id=order)["revision"]
            return self.api(c, a, id=order, revision=rev, **d)

        def tasks(c):
            return [r for r in self.inbox(c) if r["id"] == order]

        step(self.lab, "accept", queue="A")
        for action in ["collect", "receive", "perform"]:
            step(
                self.lab,
                action,
                accession="X1",
                identity=self.pid[-6:].upper(),
                patient=self.pid,
            )
        step(
            self.lab,
            "report",
            narrative="Private example",
            observations=[],
            urgent=True,
        )
        self.assertTrue(tasks(self.verify)[0]["urgent"])
        step(self.verify, "verify")
        self.assertNotIn("Private example", str(tasks(self.b)))
        self.assertEqual(tasks(self.a), [])
        receiver = self.board(self.a)["staff"]["id"]
        step(
            self.b,
            "offer-cover",
            cover=receiver,
            through=self.day,
            reason="Shift change",
        )
        self.assertIn("awaiting", tasks(self.b)[0]["title"])
        self.assertIn("Accept", tasks(self.a)[0]["title"])
        step(self.a, "decline-cover", reason="Unavailable")
        self.assertFalse(tasks(self.a))
        offer = step(
            self.b,
            "offer-cover",
            cover=receiver,
            through=self.day,
            reason="Available now",
        )
        key = str(uuid4())
        for _ in range(2):
            self.api(
                self.a, "accept-cover", id=order, revision=offer["revision"], key=key
            )
        self.api(self.b, "acknowledge", 409, id=order, revision=offer["revision"])
        self.assertFalse(tasks(self.b))
        step(self.a, "acknowledge")
        step(
            self.a,
            "follow-up",
            outcome="Further action",
            followDue=self.day,
            followUp="Internal",
            patientStep="Call the clinic",
        )
        self.assertTrue(any(x["due"] == self.day for x in tasks(self.a)))
        step(self.a, "release")
        self.assertEqual(len(tasks(self.a)), 1)
        step(self.a, "complete-follow-up", reason="Completed")
        self.assertFalse(tasks(self.a))
        self.assertFalse(tasks(self.b))
