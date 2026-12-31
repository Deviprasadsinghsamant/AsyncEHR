"""Phase 9, using only disposable clinics and synthetic tasks."""

import unittest
from datetime import timedelta
from uuid import uuid4

from backend.scheduling.queue import today
from tests import test_operations as ops
from tests import test_outpatient as opd


class Workflow(unittest.TestCase):
    login = ops.Operations.login
    post = ops.Operations.post
    board = ops.Operations.board
    command = ops.Operations.command
    setUp = ops.Operations.setUp
    act = opd.Outpatient.act
    order = ops.Operations.order
    api = ops.Operations.api

    def test_visit_reminder_once_on_signing(self):
        path = "v2/encounters/" + self.t["record"]
        version = self.b.get(opd.BASE + path).json()["chart"]["version"]

        def write(action, request_id, **data):
            return self.post(
                self.b,
                path + "/actions",
                action=action,
                patient=self.pid,
                version=version,
                request_id=request_id,
                data=data,
            )

        draft = write(
            "save",
            str(uuid4()),
            previousDraft="",
            complaint="Example",
            followUp="Check progress",
        )["draft"]
        request_id = str(uuid4())
        for _ in range(2):
            result = write(
                "sign",
                request_id,
                draft=draft,
                previousDraft=draft,
                reviewed=True,
                recallDue=self.day,
            )
        rows = [x for x in self.read(self.b)["items"] if x["title"] == "Recall"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], result["recall"])
        self.assertEqual(
            self.detail(self.b, result["recall"])["text"], "Check progress"
        )
        self.detail(self.desk, result["recall"], 403)

    def test_expired_clinical_cover(self):
        from backend.operations.diagnostics import handed_over

        doc = {"id": "original"}
        row = dict(acceptedCover=True, cover="second", through=self.day)
        self.assertTrue(handed_over(row, doc, today(), {"second": "Substitute"}))
        self.assertFalse(handed_over(row, doc, today(), {}))
        self.assertFalse(
            handed_over(row, doc, today() + timedelta(days=1), {"second": "Substitute"})
        )

    def test_corrected_result_keeps_original_follow_up(self):
        (order,) = self.order(["Synthetic"], [])

        def step(client, action, **fields):
            rev = self.api(client, "order", read=True, id=order)["revision"]
            return self.api(client, action, id=order, revision=rev, **fields)

        step(self.lab, "accept", queue="Desk")
        for action in ["collect", "receive", "perform"]:
            step(
                self.lab,
                action,
                accession="QA",
                identity=self.pid[-6:].upper(),
                patient=self.pid,
            )
        step(self.lab, "report", narrative="Version one", observations=[], urgent=True)
        step(self.verify, "verify")
        step(self.b, "acknowledge")
        step(
            self.b,
            "follow-up",
            outcome="Further action",
            followDue=self.day,
            followUp="Call",
        )
        self.assertTrue(
            any(
                r["title"] == "Record direct contact"
                for r in self.read(self.verify)["items"]
            )
        )
        step(self.verify, "contact", reason="Confirmed")
        step(
            self.lab,
            "correct",
            narrative="Version two",
            reason="Amendment",
            observations=[],
        )
        step(self.verify, "verify")
        doc = self.api(self.b, "order", read=True, id=order)
        self.assertTrue(doc["reviewDue"])
        self.assertEqual(doc["chase"], self.day)
        self.assertEqual(doc["review"], "Pending")
        self.assertEqual(doc["priorReviews"][0]["followDue"], self.day)
        step(self.b, "acknowledge")
        step(
            self.b,
            "follow-up",
            outcome="Further action",
            followDue=str(today().date() + timedelta(days=1)),
            followUp="Recheck",
        )
        self.assertEqual(
            self.api(self.b, "order", read=True, id=order)["chase"], self.day
        )

    def test_overdue_escalation_and_daily_digest(self):
        from unittest.mock import patch

        from backend.actions.escalation import recipients
        from backend.clinical.records import Batch
        from backend.notifications import reminders

        with (
            patch(
                "backend.notifications.delivery.config", return_value={"key": "demo"}
            ),
            patch("backend.notifications.delivery.send", return_value="sent") as send,
        ):
            self.post(self.desk, "push", enabled=True, device="desk", token=uuid4().hex)
            key = self.send("Refill", service=self.board(self.b)["lanes"][0]["service"])

            def overdue(get, put):
                box = get("inbox")
                next(x for x in box["items"] if x["id"] == key)["due"] = "2020-01-01"
                put("inbox", box)

            self.store.run(overdue)
            now = today()
            expected = self.store.run(lambda get, put: recipients(Batch(get), now))
            self.assertIn(self.read(self.desk)["actor"], expected)
            item = self.detail(self.desk, key)
            self.assertTrue(item["escalated"])
            self.assertNotIn("text", item)
            self.assertFalse(item["actions"])
            reminders.dispatch(self.store, now)
            reminders.dispatch(self.store, now + timedelta(seconds=5))
            self.assertEqual(send.call_count, 1)
            self.assertNotIn("responder", str(send.call_args))

    def send(self, kind, **data):
        if not hasattr(self, "portal"):
            self.portal = self.login(account="demo-patient")
        chart = self.act(self.portal, "view")["chart"]
        self.assertTrue(chart["requestSites"])
        self.act(
            self.portal,
            "request",
            version=chart["version"],
            kind=kind,
            text="Only the responder",
            facility=self.site,
            **data,
        )
        return self.act(self.portal, "view")["chart"]["requests"][0]["id"]

    def read(self, c):
        r = c.get(opd.BASE + "v2/actions")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def detail(self, c, key, status=200):
        r = c.get(opd.BASE + "v2/actions/request/" + key)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def change(self, c, action, status=200, request_id=None, **d):
        return self.post(
            c,
            "v2/actions",
            status,
            action=action,
            request_id=request_id or str(uuid4()),
            data=d,
        )

    def test_routing_without_dentist_and_replay(self):
        key = self.send("Refill", service=self.board(self.b)["lanes"][0]["service"])
        self.detail(self.desk, key, 403)
        self.detail(self.cash, key, 403)
        self.detail(self.a, key, 403)
        self.assertNotIn("Only the responder", str(self.read(self.b)))
        item = self.detail(self.b, key)
        self.assertEqual(item["text"], "Only the responder")
        receipt = str(uuid4())
        for _ in range(2):
            self.change(
                self.b,
                "acknowledge",
                id=key,
                revision=1,
                reply="Seen",
                request_id=receipt,
            )
        self.change(self.b, "close", 409, id=key, revision=1, reply="Stale")
        self.change(self.b, "close", id=key, revision=2, reply="Please book a visit")
        reply = self.act(self.portal, "view")["chart"]["requests"][0]
        self.assertEqual(reply["state"], "Closed")
        self.assertNotIn("assigned", reply)
        self.assertFalse(any(x["id"] == key for x in self.read(self.b)["items"]))

    def test_team_ownership_transfer_and_away(self):
        key = self.send("Billing correction")
        self.detail(self.b, key, 403)
        first = self.detail(self.cash, key)
        self.assertNotIn("text", first)
        self.change(self.cash, "claim", id=key, revision=1)
        self.change(self.finance, "claim", 403, id=key, revision=1)
        target = self.read(self.finance)["actor"]
        self.change(
            self.cash,
            "offer",
            id=key,
            revision=2,
            to=target,
            through=self.day,
            reason="Shift",
        )
        self.assertIn("close", self.detail(self.cash, key)["actions"])
        self.assertIn("accept", self.detail(self.finance, key)["actions"])
        self.change(self.finance, "accept", id=key, revision=3)
        self.detail(self.cash, key, 403)
        self.change(self.finance, "availability", through=self.day, revision=0)
        self.assertIn("close", self.detail(self.cash, key)["actions"])
        self.detail(self.finance, key, 403)
        self.change(self.cash, "close", id=key, revision=4, reply="Completed")
        self.assertNotIn(
            "Shift", str(self.act(self.portal, "view")["chart"]["requests"])
        )

    def test_scheduling_and_recovery(self):
        key = self.send("Cancel")
        self.assertIn("acknowledge", self.detail(self.desk, key)["actions"])
        self.detail(self.b, key, 403)
        self.change(
            self.desk, "close", id=key, revision=1, reply="Appointment unchanged"
        )
        issue = uuid4().hex

        def add(get, put):
            box = get("inbox")
            box["deliveryIssues"] = [
                dict(
                    id=issue,
                    reason="Device expired",
                    at=today().isoformat(),
                    target=self.pid,
                )
            ]
            put("inbox", box)

        self.store.run(add)
        self.assertTrue(
            any(r["kind"] == "delivery" for r in self.read(self.desk)["items"])
        )
        self.change(self.cash, "recover", 403, id=issue, reason="Wrong role")
        self.change(self.desk, "recover", id=issue, reason="Confirmed by phone")
        self.assertTrue(
            self.store.run(lambda get, put: get("delivery-resolution-" + issue))
        )

    def test_old_pages_and_deadline_pin(self):
        from backend.actions.deadlines import priority
        from backend.actions.projections import orders, page
        from backend.clinical.records import Batch
        from backend.operations.diagnostics import save

        tx = Batch(lambda k: None)
        now = today()
        actor = dict(id="a", name="Example", role="Doctor")
        base = dict(
            id="first",
            label="demo",
            name="test",
            category="Laboratory",
            destination="In-house",
            priority="Routine",
            status="Final",
            review="Pending",
            requester="a",
            requestedBy="Example",
            revision=0,
            facility="A",
            urgent=False,
            cover="",
            through="",
            released=False,
        )
        key = "orders-A"
        row = dict(base, urgent=True)
        save(tx, row, actor, now, "verify")
        for i in range(96):
            other = dict(base, id=str(i), requester="b")
            save(tx, other, actor, now, "verify")
        self.assertEqual(other["reviewDue"], (now + timedelta(days=1)).isoformat())
        head = tx.get(key)
        head.pop("deadlines")
        self.assertEqual(priority(tx, key, now)[1], 2)
        self.assertEqual(priority(tx, key, now)[1], 0)
        row.update(review="Action recorded", chase=self.day, released=True)
        save(tx, row, actor, now, "follow-up")
        items = []

        def add(*args, **kwargs):
            items.append(args[2])

        orders(tx, actor, "A", now, page(tx, key, 100)[0], add, True)
        self.assertEqual(items, ["Complete follow-up"])
        row.pop("chase")
        row["contact"] = {"by": "Verifier"}
        save(tx, row, actor, now, "complete-follow-up")
        self.assertFalse(tx.get("critical-A"))
        self.assertFalse(priority(tx, key, now)[0])
