"""Phase 4 critical paths with isolated, fictional clinic data."""

import unittest
from uuid import uuid4

from backend.facilities.directory import DIRECTORY_KEY
from tests import test_outpatient as opd


class ClinicalPhase(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    act = opd.Outpatient.act

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.addCleanup(setattr, opd.fx.main, "DEMO", opd.fx.main.DEMO)
        opd.fx.main.DEMO = True
        self.nurse = self.login(phone="9000000077")

    def get(self, client, path, status=200):
        res = client.get(opd.BASE + "v2/" + path)
        self.assertEqual(res.status_code, status, res.text)
        return res.json()

    def test_nursing(self):
        def enable(get, put):
            plan = get(DIRECTORY_KEY)
            plan["items"][plan["items"][self.second]["service"]]["intake"] = True
            put(DIRECTORY_KEY, plan)

        self.store.run(enable)
        t = self.command(
            self.desk, "walkin", self.second, name="Example Person", phone="9000000102"
        )
        uid = t["record"]
        path = "intakes/" + uid
        self.get(self.desk, path, 403)
        self.get(self.a, path, 403)
        m = self.get(self.nurse, path)
        self.assertEqual(m["status"], "Intake")

        def record(client, action, status=200, **extra):
            data = {k: m[k] for k in ("revision", "patient", "ticketRevision")}
            data.update(extra)
            return self.post(
                client,
                "v2/" + path + "/observations",
                status,
                data=data,
                action=action,
                request_id=str(uuid4()),
            )

        pulse = dict(code="Pulse", value=80)
        record(self.nurse, "record", 422, values=[pulse])
        pulse.update(unit="beats/min")
        record(self.nurse, "record", 409, patient=uuid4().hex, values=[pulse])
        record(self.nurse, "record", values=[pulse])
        m = self.get(self.nurse, path)
        record(
            self.nurse,
            "ready",
            values=[
                dict(
                    pulse,
                    value=81,
                    correction="Recording error",
                    supersedes=m["values"][0]["id"],
                    flag=True,
                )
            ],
        )
        m = self.get(self.nurse, path)
        self.assertEqual(len(m["values"]), 2)
        record(self.nurse, "acknowledge", 403)
        self.command(
            self.b, "start", self.second, self.board(self.b)["version"], 409, id=uid
        )
        record(self.b, "acknowledge")
        self.command(
            self.b, "start", self.second, self.board(self.b)["version"], id=uid
        )
        chart = self.get(self.b, "encounters/" + uid)["chart"]
        self.assertEqual(chart["observations"], m["values"])
        self.assertFalse(chart["pending"])

        def expire(get, put):
            plan = get(DIRECTORY_KEY)
            for coverage in plan["nurses"].values():
                coverage["through"] = "2001-01-01"
            put(DIRECTORY_KEY, plan)

        self.store.run(expire)
        self.get(self.nurse, path, 403)
        self.get(self.nurse, "encounters/" + uid, 403)

    def test_revision_and_reconciliation(self):
        from backend.clinical.records import record_key

        t = self.command(
            self.desk, "walkin", self.first, name="Example Chart", phone="9000000104"
        )
        uid = t["record"]
        self.command(self.a, "start", self.first, 1, id=uid)
        chart = self.get(self.a, "encounters/" + uid)["chart"]
        service = self.board(self.a)["active"][0]["service"]
        self.post(
            self.a,
            "v2/clinical-config",
            action="publish",
            request_id=str(uuid4()),
            data=dict(service=service, revision=1, voice=False, testsFirst=True),
        )
        self.assertEqual(
            self.get(self.a, "encounters/" + uid)["chart"]["form"], chart["form"]
        )

        def update(get, put):
            plan = get(DIRECTORY_KEY)
            self.assertEqual(plan["forms"][service]["revision"], 2)
            key = record_key(t["patient"])
            p = get(key)
            p["profile"]["allergies"] = "Example change"
            p["version"] += 1
            put(key, p)

        self.store.run(update)
        args = dict(patient=t["patient"], entry=uid)
        chart = self.act(self.a, "view", **args)["chart"]
        self.assertTrue(chart["profileChanged"])
        args.update(version=chart["version"], previousDraft="", templateRevision=1)
        saved = self.act(self.a, "save", complaint="Example", **args)
        args["previousDraft"] = saved["draft"]
        self.act(self.a, "sign", 409, draft=saved["draft"], reviewed=True, **args)
        saved = self.act(
            self.a,
            "save",
            complaint="Example",
            profileResolution="reviewed",
            allergies="Example change",
            **args,
        )
        args["previousDraft"] = saved["draft"]
        signed = self.act(self.a, "sign", draft=saved["draft"], reviewed=True, **args)
        self.assertEqual(
            self.act(self.a, "document", patient=t["patient"], id=signed["documentId"])[
                "content"
            ]["formRevision"],
            1,
        )

    def test_general(self):
        t = self.command(
            self.desk, "walkin", self.second, name="Example Visit", phone="9000000103"
        )
        uid = t["record"]
        self.command(self.b, "start", self.second, 1, id=uid)
        path = "encounters/" + uid
        chart = self.get(self.b, path)["chart"]
        self.assertEqual(chart["form"]["kind"], "general")
        self.assertNotIn("teeth", chart["form"]["pages"])

        def act(action, status=200, key=None, **data):
            return self.post(
                self.b,
                "v2/" + path + "/actions",
                status,
                patient=t["patient"],
                version=chart["version"],
                action=action,
                request_id=key or str(uuid4()),
                data=data,
            )

        options = dict(
            patient=t["patient"],
            version=chart["version"],
            draft={"entry": uid, "complaint": "Example"},
        )
        self.assertEqual(
            self.b.post(
                opd.BASE + "clinical-options",
                headers={"X-Encounter": uid},
                json=options,
            ).status_code,
            403,
        )
        act("catalogue-change", kind="medicines", revision=0, name="Example medication")
        medicine = act("catalogue")["medicines"][0]
        data = dict(
            rx=[{"id": medicine["id"], "directions": "Example directions"}],
            complaint="Example",
            previousDraft="",
            templateRevision=1,
            patientFields=["complaint"],
            assessment="Private",
            specialtyFields={"systemsExam": "Example exam"},
            tests=["Example test"],
            referral=dict(
                to=self.first,
                reason="Example reason",
                request="Assessment",
                due=self.day,
            ),
            estimate=[dict(name="Example estimate", amount=200)],
        )
        act("save", 422, **dict(data, specialtyFields={"unknown": "x"}))
        saved = act("save", **data)
        act("save", 409, **data)
        self.assertEqual(
            self.b.post(
                opd.BASE + "clinical-options",
                headers={"X-Encounter": uid},
                json=options,
            ).status_code,
            409,
        )
        key = str(uuid4())

        def sign():
            return act(
                "sign",
                draft=saved["draft"],
                previousDraft=saved["draft"],
                reviewed=True,
                manual=True,
                key=key,
            )

        result = sign()
        self.assertEqual(result, sign())
        chart = act("view")["chart"]
        self.assertTrue(chart["signed"])
        self.assertIn(result["documentId"], chart["documents"])
        doc = act("document", id=result["documentId"])
        self.assertEqual(doc["kind"], "Prescription")
        self.assertEqual(doc["content"]["rx"][0]["medicine"]["id"], medicine["id"])
        self.assertNotIn("assessment", doc["content"])
        self.assertNotIn("specialtyFields", doc["content"])
        act("release", id=result["documentId"], release=True)
        row = self.get(self.a, "referrals")["items"][0]
        self.post(
            self.a,
            "v2/referrals/" + row["id"],
            action="accept",
            data={},
            request_id=str(uuid4()),
        )
        self.assertEqual(self.board(self.a)["active"][0]["patient"], t["patient"])
