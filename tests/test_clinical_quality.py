"""Critical Phase 15 boundaries. Fictional data only, no speech provider."""

from datetime import timedelta
from unittest import TestCase
from uuid import uuid4

from backend.facilities.directory import DIRECTORY_KEY
from backend.scheduling.queue import today
from tests import test_outpatient as opd

PATH = "v2/clinical-quality"


class ClinicalQuality(TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.plan = self.store.run(lambda get, put: get(DIRECTORY_KEY))
        self.service = self.plan["items"][self.second]["service"]
        self.doctor = self.plan["items"][self.second]["practitioner"]
        self.dental = self.plan["items"][self.first]["service"]

    def read(self, who, status=200, service=None, **query):
        r = who.get(
            opd.BASE + PATH + ("/report" if "start" in query else ""),
            params=dict(service=service or self.service, **query),
        )
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def send(self, who, view, action, status=200, rid=None, **data):
        return self.post(
            who,
            PATH,
            status,
            request_id=rid or str(uuid4()),
            action=action,
            data=dict(
                service=view["service"],
                stamp=view["stamp"],
                revision=view["form"]["revision"],
                **data,
            ),
        )

    def appoint(self, through=""):
        v = self.read(self.a)
        self.assertIn(self.doctor, v["candidates"])
        self.send(self.a, v, "assign", lead=self.doctor, through=through)
        return self.read(self.b)

    def test_lead_and_immutable_revision(self):
        self.read(self.desk, 403)
        self.read(self.b, 403)
        v = self.read(self.a)
        self.send(self.a, v, "review", 403, decision="Approved", issues=[])
        self.send(
            self.a,
            v,
            "assign",
            422,
            lead=self.plan["items"][self.first]["practitioner"],
            through="",
        )
        lead = self.appoint()
        self.send(self.a, v, "assign", 409, lead="", through="")
        self.assertTrue(lead["canReview"])
        self.assertFalse(lead["canManage"])
        self.read(self.b, 403, service=self.dental)
        self.send(self.b, lead, "assign", 403, lead="", through="")
        self.send(self.b, lead, "review", 422, decision="Changes requested", issues=[])
        self.send(
            self.b, lead, "review", decision="Changes requested", issues=["Summary"]
        )
        self.send(self.b, lead, "review", 409, decision="Approved", issues=[])
        self.assertEqual(self.read(self.a)["decision"]["issues"], ["Summary"])
        # A new publication cannot inherit a lead's decision.
        dental = self.read(self.a, service=self.dental)
        self.send(
            self.a, dental, "assign", lead=next(iter(dental["candidates"])), through=""
        )
        old = self.read(self.a, service=self.dental)
        self.send(self.a, old, "review", decision="Approved", issues=[])
        self.post(
            self.a,
            "v2/clinical-config",
            action="publish",
            request_id=str(uuid4()),
            data={
                "service": self.dental,
                "revision": 1,
                "voice": False,
                "testsFirst": True,
            },
        )
        self.assertIsNone(self.read(self.a, service=self.dental)["decision"])
        self.assertEqual(
            self.read(self.a, service=self.dental, revision=1)["decision"]["form"],
            old["form"],
        )
        self.send(self.a, old, "review", 409, decision="Approved", issues=[])

    def test_scoring_privacy_and_withdrawal(self):
        v = self.appoint()
        counts = {
            "sample": 1,
            "language": "Hindi",
            "matched": 5,
            "omitted": 1,
            "incorrect": 2,
            "confirmed": True,
        }
        self.send(self.b, v, "score", 403, **counts)
        v = self.appoint(self.day)
        self.send(self.b, v, "score", 422, **counts, transcript="never save")
        self.send(self.b, v, "score", 422, **dict(counts, confirmed=False))
        self.send(self.b, v, "score", 422, **dict(counts, omitted=-1))
        self.send(self.b, v, "score", 422, **dict(counts, language="free text"))
        rid = str(uuid4())
        for _ in range(2):
            self.send(self.b, v, "score", rid=rid, **counts)
        self.send(self.b, v, "score", 409, **counts)
        self.send(
            self.b,
            v,
            "score",
            **dict(counts, sample=2, language="English", matched=0, omitted=0),
        )
        q = {"start": self.day, "end": self.day, "revision": 1}
        self.read(self.desk, 403, **q)
        report = self.read(self.a, **q)["totals"]
        self.assertEqual(
            report["Hindi"], {"samples": 1, "matched": 5, "omitted": 1, "incorrect": 2}
        )
        self.assertEqual(report["English"]["incorrect"], 2)
        self.read(
            self.b, 422, **dict(q, start=str(today().date() - timedelta(days=31)))
        )
        self.send(self.b, v, "withdraw", sample=1)
        self.send(self.b, v, "withdraw", 409, sample=1)
        self.assertNotIn("Hindi", self.read(self.b, **q)["totals"])
        self.send(self.a, self.read(self.a), "assign", lead="", through="")
        self.read(self.b, 403, **q)
        self.send(self.b, v, "score", 403, rid=rid, **counts)

    def test_expiry_and_duty(self):
        v = self.read(self.a)
        self.send(
            self.a,
            v,
            "assign",
            422,
            lead=self.doctor,
            through=str(today().date() - timedelta(days=1)),
        )
        self.send(
            self.a,
            v,
            "assign",
            422,
            lead=self.doctor,
            through=str(today().date() + timedelta(days=90)),
        )
        self.appoint(self.day)

        def disable(get, put):
            plan = get(DIRECTORY_KEY)
            plan["items"][self.second]["active"] = False
            put(DIRECTORY_KEY, plan)

        self.store.run(disable)
        self.read(self.b, 403)
        self.assertFalse(self.read(self.a)["authorised"])
