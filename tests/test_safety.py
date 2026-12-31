"""Order warnings, police cases, incidents, patient feedback and the screen lock."""

import json
import unittest
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.auth.staff import staff_key
from backend.clinical.records import Batch
from backend.operations import alerts
from tests import test_outpatient as opd
from tests import test_transfers

LEGAL = ("inform", "record", "identify", "injuries")
PASSWORD = "demo-visit-only"


class Safety(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    setUp = test_transfers.Transfers.setUp
    primary = test_transfers.Transfers.primary
    manager = test_transfers.Transfers.manager
    visit = test_transfers.Transfers.visit
    titles = test_transfers.Transfers.titles

    def api(self, c, action, status=200, read=False, **fields):
        return self.post(
            c,
            "v2/safety" + ("/read" if read else ""),
            status,
            request_id=str(uuid4()),
            action=action,
            data=dict(facility=self.site, **fields),
        )

    def step(self, c, key, action, status=200, **fields):
        row = self.api(self.b, "detail", read=True, id=key) if action in LEGAL else None
        row = row or self.api(self.a, "detail", read=True, id=key)
        return self.api(c, action, status, id=key, revision=row["revision"], **fields)

    def ago(self, **delta):
        return (opd.today() - timedelta(**delta)).strftime("%Y-%m-%dT%H:%M")

    def test_repeated_and_unsafe_tests(self):
        now = opd.today()
        pid = self.visit()["patient"]

        def attempt(items, patient=None):
            def run(get, put):
                tx = Batch(get)
                p = patient or tx.get("patient-" + pid)
                alerts.review(tx, p, items, now)
                rows = [
                    dict(
                        id=uuid4().hex,
                        patient=pid,
                        name=x["name"],
                        ordered=now.isoformat(),
                        requestedBy="Dr. Example",
                    )
                    for x in items
                ]
                alerts.note(tx, rows, now)
                tx.flush(put)
                return rows

            return self.store.run(run)

        blood = dict(name="Complete blood count", category="Laboratory")
        (row,) = attempt([dict(blood)])
        with self.assertRaisesRegex(Exception, "already ordered"):
            attempt([dict(blood)])
        with self.assertRaisesRegex(Exception, "already ordered"):
            attempt([dict(blood, name="COMPLETE BLOOD COUNT", repeat="Because")])
        (again,) = attempt([dict(blood, repeat=alerts.REPEATS[0])])

        def cancel(get, put):
            tx = Batch(get)
            for r in (row, again):
                alerts.forget(tx, r)
            tx.flush(put)

        self.store.run(cancel)
        attempt([dict(blood)])

        # History text counts, unless it says the patient does not have it.
        scan = dict(name="MRI brain", category="Imaging")
        safe = dict(id=pid, profile=dict(history="No pacemaker. Not pregnant."))
        self.assertEqual(alerts.risks(safe, now), {})
        attempt([dict(scan)], safe)
        risky = dict(id=pid, profile=dict(history="Pacemaker since 2020"))
        spine = dict(scan, name="MRI spine")
        with self.assertRaisesRegex(Exception, "pacemaker"):
            attempt([dict(spine)], risky)
        attempt([dict(spine, precaution="MRI-safe device, checked card")], risky)
        attempt([dict(scan, name="Ultrasound abdomen")], risky)

        # What the doctor writes in the same visit counts too.
        new = dict(id=pid, profile={})
        notes = dict(history="Pacemaker fitted last year")
        self.assertEqual(list(alerts.risks(new, now, notes)), ["implant"])
        notes = dict(history="Denies pacemaker or metal implant")
        self.assertEqual(alerts.risks(new, now, notes), {})

        # An answer at the scan desk reaches the next order, and a pregnancy expires.
        p = dict(id=pid, profile={})
        alerts.remember(
            p, dict(pregnancy="Yes", contrast="Not sure"), dict(name="A"), now
        )
        self.assertEqual(list(alerts.risks(p, now)), ["pregnancy"])
        self.assertEqual(alerts.concerns("Chest X-ray", "Imaging"), ["pregnancy"])
        self.assertEqual(alerts.risks(p, now + timedelta(days=300)), {})
        alerts.remember(p, dict(pregnancy="No"), dict(name="A"), now)
        self.assertEqual(alerts.risks(p, now), {})

    def test_screen_uses_the_same_rules(self):
        shared = json.loads(
            Path(__file__).with_name("order_rules.json").read_text("utf-8")
        )
        for key in ("rules", "labels", "hints", "denial"):
            self.assertEqual(shared[key], getattr(alerts, key.upper()), key)
        self.assertEqual(shared["notes"], list(alerts.NOTES))
        for case in shared["cases"]:
            with self.subTest(case["name"], draft=case["draft"]):
                known = alerts.risks({}, opd.today(), case["draft"])
                found = [
                    k
                    for k in alerts.concerns(case["name"], case["category"])
                    if k in known
                ]
                self.assertEqual(found, case["expected"])

    def test_police_case(self):
        ticket = self.visit()
        pid = ticket["patient"]
        case = dict(kind="legal", category="Road accident", broughtBy="Ambulance 108")
        self.api(self.desk, "report", 422, **case)
        self.api(self.desk, "report", 422, **case, about="Man", injuries="Cut")
        self.api(self.desk, "report", 409, **case, patientId=pid, identity="000000")
        key = self.api(self.desk, "report", **case, about="Man, about 30")["id"]
        self.assertIn("Inform the police about a case", self.titles(self.b))
        self.step(self.desk, key, "injuries", 403, injuries="Cut")
        self.step(self.b, key, "injuries", injuries="Cut on the left arm")
        seen = self.api(self.desk, "detail", read=True, id=key)
        self.assertNotIn("left arm", str(seen))
        self.step(self.b, key, "injuries", injuries="Cut on the left forearm")
        self.assertIn("left arm", str(self.api(self.b, "detail", read=True, id=key)))
        self.step(self.desk, key, "identify", patientId=pid, identity=pid[-6:])
        chart = self.b.get(opd.BASE + "v2/encounters/" + ticket["record"]).json()[
            "chart"
        ]
        self.assertEqual(chart["legal"], [seen["number"]])
        # A doctor picks one of their own visits instead of searching by phone.
        options = self.api(self.b, "visits", read=True)["items"]
        self.assertEqual([x["value"] for x in options], [ticket["record"]])
        self.api(self.desk, "visits", 403, read=True)
        for junk in ("0" * 32, 7, "open-legal-" + self.site):
            self.api(self.b, "list", read=True, kind="legal", id=junk)
            self.api(
                self.b, "detail", 404 if junk == "0" * 32 else 422, read=True, id=junk
            )
        own = dict(case, encounter=ticket["record"])
        self.api(self.desk, "report", 403, **own)
        second = self.api(self.b, "report", **own)["id"]
        self.step(self.b, second, "close", reason="Opened twice")
        told = dict(station="Central station", reference="GD 12")
        self.step(self.desk, key, "inform", 422, at=self.ago(days=-1), **told)
        self.step(self.desk, key, "inform", at=self.ago(minutes=5), **told)
        self.assertNotIn("Inform the police about a case", self.titles(self.b))
        self.step(
            self.desk, key, "record", what="Injury certificate issued", text="No. 4"
        )
        self.step(self.desk, key, "close", 403, reason="Done")
        self.step(self.b, key, "close", reason="Discharged, police told")
        row = self.api(self.b, "history", read=True, kind="legal")["items"][0]
        self.assertEqual(row["status"], "Closed")

    def test_incident(self):
        nurse = self.login(phone="9000000077")
        fall = dict(
            kind="incident",
            category="Fall",
            harm="Serious harm",
            happened=self.ago(hours=1),
            place="Ward corridor",
            text="Slipped on a wet floor",
        )
        self.api(nurse, "report", 422, **dict(fall, harm="Some"))
        key = self.api(nurse, "report", **fall)["id"]
        for person in (nurse, self.desk, self.b):
            self.api(person, "list", 403, read=True, kind="incident")
            self.api(person, "detail", 403, read=True, id=key)
        self.assertIn("Review an incident", self.titles(self.a))
        self.step(self.a, key, "take")
        self.step(self.a, key, "close", 422, cause="No sign")
        self.step(self.a, key, "close", cause="No sign", prevention="Wet floor signs")
        self.assertEqual(
            self.api(self.a, "list", read=True, kind="incident")["items"], []
        )

    def test_feedback(self):
        pid = self.visit()["patient"]
        portal = self.portal(pid)

        def send(status=200, **fields):
            p = self.post(
                portal, "portal", action="view", request_id=str(uuid4()), data={}
            )["chart"]
            return self.post(
                portal,
                "portal",
                status,
                action="feedback",
                request_id=str(uuid4()),
                version=p["version"],
                data=dict(facility=self.site, **fields),
            )

        note = dict(type="Complaint", area="Waiting time", text="Waited two hours")
        send(422, **dict(note, rating=6))
        send(422, **dict(note, area="Parking"))
        send(rating=2, contact=True, **note)
        self.api(self.b, "list", 403, read=True, kind="feedback")
        listed = self.api(self.a, "list", read=True, kind="feedback")
        (row,) = listed["items"]
        self.assertEqual(listed["scores"][0]["average"], 2.0)
        self.assertIn("Answer patient feedback", self.titles(self.a))
        self.step(self.a, row["id"], "close", 422)
        self.step(self.a, row["id"], "close", reply="Sorry. We added a second desk.")
        view = self.post(
            portal, "portal", action="view", request_id=str(uuid4()), data={}
        )["chart"]
        (own,) = view["feedback"]
        self.assertEqual(
            (own["status"], own["reply"]), ("Closed", "Sorry. We added a second desk.")
        )
        for _ in range(5):
            send(**note)
        send(409, **note)
        self.api(self.desk, "report", kind="feedback", **note)

    def portal(self, pid):
        secret = uuid4().hex
        chart = self.store.run(lambda get, put: get("patient-" + pid))
        account = self.post(
            self.a,
            "care",
            action="grant",
            request_id=str(uuid4()),
            patient=pid,
            version=chart["version"],
            data=dict(
                name="Test person",
                scope="Patient",
                expires=str(opd.today().date() + timedelta(days=30)),
                evidence="Identity card",
                verified=True,
                secret=secret,
            ),
        )["account"]
        c = TestClient(opd.fx.main.app, headers=opd.fx.H)
        r = c.post(
            opd.BASE + "portal/login",
            json=dict(account=account, password="a" * 20, invite=secret),
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def test_screen_lock(self):
        own = self.login(phone="9000000088")
        self.assertEqual(self.board(own)["staff"]["role"], "Doctor")
        self.post(own, "lock")
        self.post(own, "lock")
        self.assertEqual(own.get(opd.BASE + "v2/actions").status_code, 423)
        self.api(own, "home", 423, read=True)
        # The same person keeps working on another device.
        self.titles(self.b)
        self.post(own, "unlock", 403, password="wrong password here")
        self.assertEqual(own.get(opd.BASE + "v2/actions").status_code, 423)
        self.post(own, "unlock", password=PASSWORD)
        self.titles(own)
        self.post(own, "lock")
        for _ in range(5):
            self.post(own, "unlock", 403, password="wrong password here")
        self.post(own, "unlock", 403, password=PASSWORD)
        self.post(own, "logout")
        self.post(own, "unlock", 401, password=PASSWORD)
        user = self.store.run(lambda get, put: get(staff_key("9000000088")))
        self.assertEqual(len(user["failures"]), 5)


if __name__ == "__main__":
    unittest.main()
