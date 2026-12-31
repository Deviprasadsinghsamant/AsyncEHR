"""Phase 11 critical journeys using isolated tenants and fictional records."""

import unittest
from uuid import uuid4

from tests import test_clinical_phase as phase
from tests import test_outpatient as opd
from tests import test_records as records


class Summary(unittest.TestCase):
    setUp = phase.ClinicalPhase.setUp
    login = opd.Outpatient.login
    command = opd.Outpatient.command
    post = opd.Outpatient.post
    act = opd.Outpatient.act
    board = opd.Outpatient.board
    get = phase.ClinicalPhase.get

    def start(self, person):
        ticket = self.command(
            self.desk,
            "walkin",
            self.second,
            self.board(self.b)["version"],
            name=person["name"],
            phone=person["phone"],
            chart=person["id"],
        )
        self.command(
            self.b, "start", self.second, ticket["version"], id=ticket["record"]
        )
        self.uid = ticket["record"]
        self.path = "encounters/" + self.uid
        self.chart = self.get(self.b, self.path)["chart"]

    def note(self, action, status=200, key=None, **d):
        d.setdefault("previousDraft", "")
        return self.post(
            self.b,
            "v2/" + self.path + "/actions",
            status,
            patient=self.chart["id"],
            version=self.chart["version"],
            action=action,
            request_id=key or str(uuid4()),
            data=d,
        )

    def sign(self, **data):
        saved = self.note("save", complaint="Example", **data)
        key = str(uuid4())
        d = {"draft": saved["draft"], "previousDraft": saved["draft"], "reviewed": True}
        done = self.note("sign", key=key, **d)
        self.assertEqual(self.note("sign", key=key, **d), done)
        self.chart = self.note("view")["chart"]
        return done

    def test_doctor_manages_portal_access(self):
        self.portal = self.login(account="demo-patient")
        person = self.act(self.portal, "view")["chart"]
        self.start(person)
        details = dict(
            name=person["name"],
            scope="Patient",
            expires=str(records.today().date() + records.timedelta(days=30)),
            evidence="Photo ID checked in person",
            secret="c" * 32,
        )
        self.note("grant", 422, **details)
        self.assertEqual(self.note("view")["chart"]["grants"], self.chart["grants"])
        account = self.note("grant", verified=True, **details)["account"]

        guest = records.TestClient(records.main.app, headers=records.H)
        self.post(
            guest,
            "portal/login",
            account=account,
            invite=details["secret"],
            password=records.PASS,
        )
        self.portal = guest
        self.assertEqual(self.act(guest, "view")["chart"]["id"], person["id"])

        self.chart = self.note("view")["chart"]
        issued = next(g for g in self.chart["grants"] if g["account"] == account)
        self.note("revoke", id=issued["id"])
        self.act(guest, "view", 401)
        self.assertIn("revoke", {r["action"] for r in self.note("access")["recent"]})

        # Changing the verified mobile still belongs to the dentist's full chart.
        self.chart = self.note("view")["chart"]
        self.note(
            "change-contact", 403, phone="9000000177", reason="Example", verified=True
        )
        # Reception and doctors without this visit cannot use the same actions.
        for c in (self.desk, self.a):
            self.post(
                c,
                "v2/" + self.path + "/actions",
                403,
                patient=person["id"],
                version=self.chart["version"],
                action="grant",
                request_id=str(uuid4()),
                data=dict(details, verified=True),
            )

    def test_followup(self):
        self.portal = self.login(account="demo-patient")

        def portal():
            return self.act(self.portal, "view")["chart"]

        person = portal()
        self.start(person)
        self.assertIn("intervalChanges", self.chart["form"]["fields"])
        private = "Private team detail"
        plan = {
            "revision": 0,
            "problem": "Example",
            "goal": private,
            "due": self.day,
            "teamTask": "Check progress",
        }
        self.note("save", 422, carePlan={**plan, "task": "fake"})
        self.note("save", 422, instructions={"unexpected": "private"})
        before = portal()["overview"]
        self.assertEqual(before["queue"]["tickets"][0]["status"], "In consultation")
        action = self.sign(
            assessment=private,
            reviewVisit=True,
            patientFields=["complaint"],
            specialtyFields={"intervalChanges": private},
            carePlan=plan,
            instructions={
                "nextStep": "Call the clinic",
                "nextStepHi": "क्लिनिक को फ़ोन करें",
                "reviewDate": self.day,
            },
        )
        self.assertEqual(action["planRevision"], 1)
        self.assertTrue(action["planTask"])
        self.assertEqual(before.get("visit"), portal()["overview"].get("visit"))
        self.note("release", id=action["documentId"], release=True)
        shared = portal()
        self.assertNotIn(private, str(shared))
        self.assertEqual(
            shared["overview"]["visit"]["instructions"]["nextStepHi"],
            "क्लिनिक को फ़ोन करें",
        )
        self.chart = self.note("view")["chart"]
        self.note("release", id=action["documentId"], release=False)
        self.assertEqual(before.get("visit"), portal()["overview"].get("visit"))
        self.command(
            self.b, "finish", self.second, self.board(self.b)["version"], id=self.uid
        )
        self.start(person)
        self.assertEqual(self.chart["carePlan"]["goal"], private)
        self.note("save", 409, carePlan=plan)
        done = self.sign(
            carePlan={
                **plan,
                "revision": 1,
                "progress": "Second review",
                "carryReminder": True,
            }
        )
        self.assertEqual(done["planTask"], action["planTask"])
        self.assertEqual(done["planRevision"], 2)
        items = self.store.run(lambda get, put: get("inbox")["items"])
        self.assertEqual(
            len([x for x in items if x.get("id") == action["planTask"]]), 1
        )


class SharedPhone(unittest.TestCase):
    def test_restricted_access(self):
        c = records.RecordTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        c.op("save", {"complaint": "Example", "instructions": {"goalHi": "उदाहरण"}})
        saved = c.view()["draft"]["id"]
        doc = c.op("sign", {"reviewed": True, "draft": saved})["documentId"]
        c.view()
        c.op("release", {"id": doc, "release": True})
        c.view()
        for scope in ("Family", "Scheduling", "Billing"):
            grant = c.invite(scope)
            chart = c.view(portal=True)
            self.assertEqual("visit" in chart["overview"], scope == "Family")
            self.assertNotIn("queue", chart["overview"])
            self.assertNotIn("carePlan", chart)
            c.op("revoke", {"id": grant})
            c.op("view", status=401, portal=True)
            c.op("document", {"id": doc}, 401, portal=True)
            c.view()
