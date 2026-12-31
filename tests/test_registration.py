"""Critical phase 10 checks with synthetic tenant data only."""

import unittest
from uuid import uuid4

from tests import test_outpatient as opd


class Registration(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    setUp = opd.Outpatient.setUp
    phone = "9000000217"

    def op(self, action, status=200, client=None, request_id=None, **data):
        return self.post(
            client or self.desk,
            "registration",
            status,
            action=action,
            data=data,
            request_id=request_id or str(uuid4()),
        )

    def test_family_card_duplicate(self):
        self.op("lookup", 403, self.b, phone=self.phone)
        who = self.op("create", name="Test Parent", phone=self.phone)
        self.op("issue", **who, version=0)
        p = self.op("profile", **who)
        self.assertEqual(self.op("lookup", card=p["card"])["people"][0]["id"], p["id"])
        self.op("issue", **who, version=1)
        self.op("lookup", 404, card=p["card"])
        child = self.op(
            "create",
            name="Example Child",
            phone=self.phone,
            relative=p["id"],
            relativeVersion=2,
            relation="Parent",
        )
        self.assertEqual(self.op("profile", **who)["family"][0]["relation"], "Child")
        self.command(
            self.desk,
            "walkin",
            self.first,
            status=409,
            name=p["name"],
            phone=self.phone,
        )
        self.op("create", 409, name="Example Child", phone=self.phone)
        dupe = self.op("create", name="Example Child", phone=self.phone, distinct=True)
        pair = dict(**dupe, other=child["patient"], reason="Verified separately")
        self.op("duplicate", version=0, otherVersion=1, **pair)
        self.command(
            self.desk,
            "walkin",
            self.first,
            status=409,
            name="Example Child",
            phone=self.phone,
            chart=dupe["patient"],
        )
        self.op("undo", version=1, otherVersion=2, **pair)
        self.assertNotIn("duplicateOf", self.op("profile", **dupe))
        latest = self.op("profile", **who)
        self.assertEqual(
            self.command(
                self.desk,
                "walkin",
                self.first,
                name=p["name"],
                phone=self.phone,
                chart=p["id"],
                registration={"card": latest["card"]},
            )["patient"],
            p["id"],
        )

    def test_fields_and_outage(self):
        self.op("configure", 403, revision=0)
        self.op(
            "configure",
            client=self.a,
            revision=0,
            fields=[
                {
                    "kind": "choice",
                    "choices": ["A", "B"],
                    "label": "Group",
                    "required": True,
                }
            ],
        )
        self.op("configure", 409, self.a, revision=0)
        who = {"phone": self.phone, "name": "Sample Intake"}
        self.command(self.desk, "walkin", self.first, status=409, **who)
        slip = {"reference": "OUT-123", "time": self.day + "T00:00"}
        fields = {"revision": 1, "fields": ["B"], "outage": slip}
        done = self.command(self.desk, "walkin", self.first, **who, registration=fields)
        self.assertEqual(
            self.op("profile", patient=done["patient"])["fields"][0]["value"], "B"
        )
        self.command(
            self.desk,
            "walkin",
            self.second,
            status=409,
            name="Other",
            phone="9000000219",
            registration=fields,
        )
        self.assertFalse(self.op("lookup", phone="9000000219")["people"])
        self.assertTrue(
            self.board(self.desk, self.first)["active"][0]["arrived"].startswith(
                slip["time"]
            )
        )
        row = self.op("outages")["rows"][0]
        self.assertEqual(row["ticket"], done["record"])
        self.assertTrue(row["time"].startswith(slip["time"]))
        review = {
            "reference": row["reference"],
            "revision": 1,
            "identity": done["patient"][-6:],
            "state": "Verified",
            "reason": "Matched",
        }
        self.op("review-slip", 403, **review)
        self.op("review-slip", client=self.a, **review)
        self.assertFalse(self.op("outages")["rows"])

    def test_portal_and_corrected_slip(self):
        self.portal = self.login(account="demo-patient")

        def view():
            return opd.Outpatient.act(self, self.portal, "view")["chart"]

        p = view()
        self.op("issue", patient=p["id"], version=p["version"])
        card = view()["card"]
        self.assertEqual(self.op("lookup", card=card)["people"][0]["id"], p["id"])
        data = {
            "reference": "PAPER-021",
            "time": self.day + "T00:00",
            "note": "Reception",
            "patient": p["id"],
        }
        self.op("record", **data)
        review = {
            "reference": data["reference"],
            "revision": 1,
            "state": "Returned",
            "identity": p["id"][-6:],
            "reason": "Check service",
        }
        self.op("review-slip", client=self.a, **review)
        self.op("record", 409, self.a, **data)
        data["note"] = "Consultation"
        self.op("record", **data)
        self.op("review-slip", 409, self.a, **review)
        review.update(state="Verified", revision=3)
        self.op("review-slip", client=self.a, **review)
        self.op("record", 409, **data)
        self.op("revoke", patient=p["id"], version=view()["version"])
        self.assertFalse(view()["card"])
        self.op("lookup", 404, card=card)

    def test_migration(self):
        source = {
            "source": "Prior records",
            "rows": [
                {
                    "external_id": "001",
                    "name": "Test Patient",
                    "phone": self.phone,
                    "summary": "Fictional record",
                    "visit_date": self.day,
                },
                {"external_id": "002", "name": "", "phone": ""},
                {
                    "external_id": "003",
                    "name": "New Patient",
                    "phone": "9000000272",
                    "dob": "2001-01-01",
                },
            ],
        }
        self.op("preview", 403, **source)

        def migration(action, status=200, **data):
            return self.op(action, status, self.a, **data)

        preview = migration("preview", **source)
        self.assertEqual(
            [x["status"] for x in preview["rows"]], ["new", "invalid", "new"]
        )
        self.assertFalse(self.op("lookup", phone=self.phone)["people"])
        staged = migration(
            "stage",
            **source,
            picks=["new", "skip", "new"],
            signature=preview["signature"],
        )
        who = self.op("create", phone=self.phone, name="Test Patient")
        migration("commit", 409, **staged, signature=preview["signature"])
        migration("discard", **staged)
        preview = migration("preview", **source)
        staged = migration(
            "stage",
            **source,
            picks=[who["patient"], "skip", "new"],
            signature=preview["signature"],
        )
        report = migration("resume", **staged)
        commit = dict(**staged, signature=report["signature"], request_id=str(uuid4()))
        result = migration("commit", **commit)
        self.assertEqual(
            result, {"created": 1, "linked": 1, "skipped": 1, "summaries": 1}
        )
        new = self.op("lookup", phone="9000000272")["people"]
        self.assertEqual(len(new), 1)
        self.assertEqual(
            self.op("profile", patient=new[0]["id"])["source"], source["source"]
        )
        self.assertEqual(migration("commit", **commit), result)
        self.assertEqual(
            migration("preview", **source)["rows"][0]["status"], "imported"
        )
