"""Non-network notification delivery and patient report authorization."""

from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from backend import main
from backend.notifications import reminders
from backend.scheduling.queue import day_key, today


class NotificationTests(TestCase):
    def setUp(self):
        from tests import test_records

        case = test_records.RecordTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.c = case
        config = patch(
            "backend.notifications.delivery.config", return_value={"key": "fictional"}
        )
        config.start()
        self.addCleanup(config.stop)
        self.send = patch(
            "backend.notifications.delivery.send", return_value="sent"
        ).start()
        self.addCleanup(patch.stopall)
        self.now = today()
        self.token = "demo-token-" + uuid4().hex

    def enable(self, portal=False):
        c = self.c
        res = (c.portal if portal else c.staff).post(
            "/api/push",
            json={
                "portal": portal,
                "token": self.token,
                "device": "local",
                "enabled": True,
            },
        )
        self.assertEqual(res.status_code, 200)

    def run_job(self, delta=0):
        return reminders.dispatch(main.store, self.now + timedelta(minutes=delta))

    def test_patient_consent_retries_and_revocation(self):
        grant = self.c.invite()
        self.enable(True)
        self.c.op(
            "request-report", dict(label="Never send this label", due=self.c.date)
        )
        self.send.side_effect = ["retry", "sent"]
        self.assertEqual(self.run_job(1)["retry"], 1)
        self.assertEqual(self.run_job(2)["processed"], 0)
        self.assertEqual(self.run_job(6)["processed"], 1)
        self.send.assert_called_with(self.token, "portal", "update")
        self.c.view()
        self.c.op("request-report", dict(label="Test", due=self.c.date))
        self.c.view()
        self.c.op("revoke", dict(id=grant))
        self.assertEqual(self.run_job(10)["processed"], 0)

    def test_appointment_dedupe_and_expiry(self):
        self.enable()
        starts = self.now + timedelta(minutes=12)
        visit = dict(id="test", status="Scheduled", time=starts.strftime("%H:%M"))
        main.store.run(
            lambda get, put: put(day_key(starts.date()), {"appointments": [visit]})
        )
        self.run_job()
        self.run_job(5)
        self.run_job(20)
        self.send.assert_called_once_with(self.token, "care", "reminder")

    def test_invalid_and_disabled_endpoint(self):
        self.assertEqual(self.c.staff.post("/internal/reminders").status_code, 403)
        self.enable()
        self.c.invite()
        self.c.op("request", dict(kind="New visit", text="Example"), portal=True)
        self.send.return_value = "invalid"
        self.run_job(1)
        self.assertFalse(main.store.run(lambda get, put: get(reminders.DEVICES)))
        issue = self.c.op("home")["deliveryIssues"][0]
        self.c.op("review-delivery", dict(id=issue["id"]))
        self.assertFalse(self.c.op("home")["deliveryIssues"])

    def test_quiet_hours(self):
        self.c.invite()
        r = self.c.portal.post(
            "/api/push",
            json=dict(
                portal=True, enabled=True, device="local", token=self.token, quiet=True
            ),
        )
        self.assertEqual(r.status_code, 200)
        from backend.clinical.records import Batch

        night = self.now.replace(hour=23)

        def write(get, put):
            tx = Batch(get)
            reminders.notify(tx, self.c.pid, "update", night)
            tx.flush(put)

        main.store.run(write)
        self.assertEqual(reminders.dispatch(main.store, night)["processed"], 0)
        box = main.store.run(lambda get, put: get(reminders.BOX))
        self.assertEqual(next(iter(box.values()))["attempt"], 0)
