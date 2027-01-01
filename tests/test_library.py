"""Diagnosis codes, order sets and reports of notifiable diseases."""

import json
import unittest
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from backend.clinical import library
from backend.clinical.records import Batch
from backend.safety import diseases
from tests import test_operations as ops
from tests import test_outpatient as opd

RULES = Path(__file__).with_name("disease_rules.json")


class Library(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    api = ops.Operations.api
    setUp = ops.Operations.setUp

    def lists(self, c=None, action="lists", status=200, **fields):
        return self.post(
            c or self.b,
            "v2/library/read",
            status,
            request_id=str(uuid4()),
            action=action,
            data=fields,
        )

    def change(self, action, status=200, c=None, **fields):
        fields.setdefault("revision", self.lists()["revision"])
        return self.post(
            c or self.b,
            "v2/library",
            status,
            request_id=str(uuid4()),
            action=action,
            data=fields,
        )

    def safety(self, c, action, status=200, read=False, **fields):
        return self.post(
            c,
            "v2/safety" + ("/read" if read else ""),
            status,
            request_id=str(uuid4()),
            action=action,
            data=dict(facility=self.site, **fields),
        )

    def chart(self):
        path = opd.BASE + "v2/encounters/" + self.t["record"]
        return self.b.get(path).json()["chart"]

    def write(self, action, status=200, **fields):
        return self.post(
            self.b,
            "v2/encounters/" + self.t["record"] + "/actions",
            status,
            action=action,
            data=fields,
            patient=self.pid,
            version=self.chart()["version"],
            request_id=str(uuid4()),
        )

    def sign(self, diagnoses, status=200):
        saved = self.write(
            "save",
            status,
            previousDraft="",
            complaint="Fever",
            tests=[],
            orderDetails=[],
            diagnoses=diagnoses,
        )
        if status != 200:
            return saved
        draft = saved["draft"]
        return self.write("sign", previousDraft=draft, draft=draft, reviewed=True)

    def again(self):
        """The same patient comes back for another visit."""

        def step(client, action, **fields):
            version = self.board(self.desk, self.second)["version"]
            return self.command(client, action, self.second, version, **fields)

        person = self.store.run(lambda get, put: get("patient-" + self.pid))
        step(self.b, "finish", id=self.t["record"])
        self.t = step(
            self.desk,
            "walkin",
            name=person["name"],
            phone=person["phone"],
            chart=self.pid,
        )
        step(self.b, "start", id=self.t["record"])

    def test_code_list(self):
        self.lists(self.desk, status=403)
        self.change("add", 403, self.desk, system="ICD-10", code="I10", name="X")
        self.change("add", 422, system="ICD-10", code="fever", name="Fever")
        self.change("add", system="ICD-10", code="i10", name="Essential  hypertension")
        self.change(
            "add", 409, system="ICD-10", code="I10", name="Essential hypertension"
        )
        rows = [
            dict(code="I10", name="High blood pressure"),
            dict(code="E119", name="Type 2 diabetes mellitus"),
        ]
        bad = self.change(
            "import", 422, system="ICD-10", rows=[*rows, dict(code="?", name="x")]
        )
        self.assertIn("Line 3", bad["detail"])
        self.change("import", 422, system="ICD-10", rows=[*rows, rows[0]])
        done = self.change("import", system="ICD-10", rows=rows)
        self.assertEqual((done["added"], done["changed"]), (1, 1))
        listed = {x["code"]: x for x in self.lists()["diagnoses"]}
        self.assertEqual(set(listed), {"I10", "E11.9"})
        self.assertEqual(listed["I10"]["name"], "High blood pressure")
        link = "http://id.who.int/icd/release/11/mms/119724091"
        self.change("add", 422, system="ICD-10", code="I11", name="X", link=link)
        self.change(
            "add", 422, system="ICD-11", code="5A11", name="X", link="http://x.example"
        )
        self.change(
            "add", system="ICD-11", code="5A11", name="Type 2 diabetes", link=link
        )
        self.change("remove", 409, id=listed["I10"]["id"], revision=0)
        self.change("remove", id=listed["I10"]["id"])
        self.sign([dict(id=listed["I10"]["id"])], 409)

    def test_order_set(self):
        self.write(
            "catalogue-change",
            kind="medicines",
            revision=self.lists()["revision"],
            name="Example medication",
        )
        (medicine,) = self.lists()["medicines"]
        fields = dict(
            name="Fever, first visit",
            tests=[dict(name="Complete blood count", category="Laboratory")],
            medicines=[medicine["id"]],
            advice="Drink plenty of fluids.",
            basis="Clinic policy",
        )
        self.change("set", 422, **fields)
        self.change(
            "set", 422, **dict(fields, tests=[], medicines=[], advice=""), verified=True
        )
        key = self.change("set", **fields, verified=True)["id"]
        self.change("set", 409, **fields, verified=True)
        self.change("set", id=key, **dict(fields, name="Fever"), verified=True)
        (item,) = self.lists()["sets"]
        self.assertEqual((item["name"], item["medicines"]), ("Fever", [medicine["id"]]))
        # The visit gets the same list with the clinic catalogue.
        catalog = self.write("catalogue")
        self.assertEqual(catalog["sets"], [item])
        self.change("remove-set", id=key)
        self.assertEqual(self.lists()["sets"], [])

    def test_signed_diagnosis_opens_one_report(self):
        self.change("add", system="ICD-10", code="A90", name="Dengue fever")
        (code,) = self.lists()["diagnoses"]
        self.sign(
            [dict(id=code["id"]), dict(name="dengue Fever"), dict(name="Dengue fever")],
            422,
        )
        self.sign([dict(name="A", main=True), dict(name="B", main=True)], 422)
        signed = self.sign(
            [
                dict(
                    id=code["id"], certainty="Suspected", main=True, name="Typed over"
                ),
                dict(name="Acute gastroenteritis"),
                dict(name="History of tuberculosis"),
            ]
        )
        ((report),) = signed["reports"]
        self.assertEqual(report["name"], "Dengue")
        chart = self.chart()
        self.assertEqual(
            {(x["code"], x["name"]) for x in chart["coded"]},
            {
                ("A90", "Dengue fever"),
                ("", "Acute gastroenteritis"),
                ("", "History of tuberculosis"),
            },
        )
        visit = next(x for x in chart["timeline"] if x["kind"] == "Visit")
        note = self.write("document", id=visit["id"])["content"]
        self.assertEqual(note["diagnoses"][0]["name"], "Dengue fever")
        # The patient's copy does not carry the codes.
        copy = next(x for x in chart["timeline"] if x["kind"] == "Summary")
        self.assertNotIn("diagnoses", self.write("document", id=copy["id"])["content"])

        self.safety(self.desk, "list", 403, read=True, kind="disease")
        listed = self.safety(self.b, "list", read=True, kind="disease")
        (row,) = listed["items"]
        self.assertEqual((row["status"], row["certainty"]), ("To report", "Suspected"))
        self.assertEqual(
            {
                x["name"]: (x["cases"], x["confirmed"])
                for x in listed["weeks"][0]["rows"]
            },
            {"Dengue": (1, 0), "Acute diarrhoeal disease": (1, 1)},
        )
        actions = self.b.get(opd.BASE + "v2/actions").json()["items"]
        self.assertIn(
            "Report a disease to the health department", [x["title"] for x in actions]
        )

        def step(action, status=200, **fields):
            entry = self.safety(self.b, "detail", read=True, id=row["id"])
            return self.safety(
                self.b,
                action,
                status,
                id=row["id"],
                revision=entry["revision"],
                **fields,
            )

        at = opd.today().strftime("%Y-%m-%dT%H:%M")
        step("reported", 422, to="District office", at="2099-01-01T10:00")
        step("reported", to="District office", reference="R1", at=at)
        self.assertEqual(
            self.safety(self.b, "list", read=True, kind="disease")["items"], []
        )

        # A follow-up visit does not count again, but a confirmed result is sent again.
        self.again()
        self.assertNotIn(
            "reports", self.sign([dict(id=code["id"], certainty="Suspected")])
        )
        self.again()
        self.assertEqual(
            self.sign([dict(id=code["id"])])["reports"][0]["id"], row["id"]
        )
        listed = self.safety(self.b, "list", read=True, kind="disease")
        self.assertEqual(listed["items"][0]["status"], "To report")
        week = {x["name"]: x for x in listed["weeks"][0]["rows"]}
        self.assertEqual((week["Dengue"]["cases"], week["Dengue"]["confirmed"]), (1, 1))
        step("not-needed", reason="Already sent by the laboratory")

        fields = dict(kind="disease", certainty="Confirmed", text="Lab slip")
        self.safety(
            self.desk,
            "report",
            403,
            category="Dengue",
            encounter=self.t["record"],
            **fields,
        )
        self.safety(
            self.b,
            "report",
            422,
            category="Pneumonia",
            encounter=self.t["record"],
            **fields,
        )
        self.safety(
            self.b,
            "report",
            422,
            category="Dengue",
            encounter=self.t["record"],
            **fields,
        )
        self.safety(
            self.b, "report", category="Malaria", encounter=self.t["record"], **fields
        )

        found = self.lists(action="counts", facility=self.site, month=self.day[:7])[
            "items"
        ]
        self.assertEqual(
            (found[0]["code"], found[0]["total"], found[0]["suspected"]), ("A90", 3, 2)
        )
        self.lists(self.desk, "counts", 403, facility=self.site, month=self.day[:7])

    def test_new_case_after_a_month(self):
        now = opd.today()
        actor = dict(id="0" * 32, name="Dr. Example")
        item = dict(
            name="Malaria", code="", system="", certainty="Confirmed", main=False
        )

        def visit(day):
            def run(get, put):
                tx = Batch(get)
                p = tx.get("patient-" + self.pid)
                opened = library.signed(tx, p, [dict(item)], self.site, actor, day)
                tx.put("patient-" + self.pid, p)
                tx.flush(put)
                return len(opened)

            return self.store.run(run)

        self.assertEqual(
            [visit(now + timedelta(days=n)) for n in (0, 20, 40)], [1, 0, 1]
        )

    def test_screen_uses_the_same_rules(self):
        shared = json.loads(RULES.read_text("utf-8"))
        self.assertEqual(shared["rules"], json.loads(json.dumps(diseases.hints())))
        for case in shared["cases"]:
            with self.subTest(case["name"]):
                self.assertEqual(diseases.matches(case), case["expected"])


if __name__ == "__main__":
    unittest.main()
