"""Implant register: recording, recall search, scan warnings and the patient's card."""

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from backend.operations import alerts
from backend.safety import implants
from tests import test_library, test_wards
from tests import test_operations as ops
from tests import test_outpatient as opd


def item(**more):
    row = dict(
        product="Example knee joint",
        maker="Example Medical Ltd",
        model="K-200",
        lot="LOT-0042",
        serial="",
        expiry="2099-01-31",
        body="Knee",
        side="Left",
        date=str(opd.today().date()),
        surgeon="Dr. Example",
        mri="MR conditional",
        note="",
    )
    return dict(row, **more)


class Implants(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    api = ops.Operations.api
    setUp = ops.Operations.setUp
    chart = test_library.Library.chart

    def ask(self, c, action, status=200, **fields):
        return self.send(c, "v2/implants/read", action, status, **fields)

    def act(self, c, action, status=200, **fields):
        return self.send(c, "v2/implants", action, status, **fields)

    def send(self, c, path, action, status, **fields):
        fields.setdefault("facility", self.site)
        return self.post(
            c, path, status, request_id=str(uuid4()), action=action, data=fields
        )

    def test_register_and_recall(self):
        visit = dict(encounter=self.t["record"])
        nurse = self.login(phone="9000000077")
        self.act(self.desk, "add", 403, **visit, **item())
        self.act(nurse, "add", 403, **visit, **item())
        for wrong in (
            dict(lot="", serial=""),
            dict(expiry="2020-01-01"),
            dict(date=str(opd.today().date() + timedelta(days=1))),
            dict(mri="Fine"),
            dict(side="Middle"),
        ):
            self.act(self.b, "add", 422, **visit, **item(**wrong))
        key = self.act(self.b, "add", **visit, **item())["id"]
        self.act(self.b, "add", **visit, **item(serial="S 1", lot="", mri="MR safe"))
        self.act(self.b, "add", 409, **visit, **item(serial="s-1", lot=""))

        chart = self.chart()
        self.assertEqual({x["id"] for x in chart["implants"]} & {key}, {key})
        self.assertNotIn("note", chart["implants"][0])
        # The scan warning names the implant, and only while it is in place.
        self.assertIn(
            "Example knee joint (MR conditional)",
            chart["orderAlerts"]["risks"]["implant"][1],
        )

        recall = dict(maker="example medical LTD.", by="lot")
        for person in (self.desk, nurse):
            self.ask(person, "recall", 403, **recall, value="lot0042")
            self.ask(person, "list", 403)
            self.ask(person, "detail", 403, id=key)
        found = self.ask(self.b, "recall", **recall, value="lot 0042")["items"]
        self.assertEqual([x["id"] for x in found], [key])
        self.assertTrue(found[0]["phone"])
        self.assertEqual(
            self.ask(self.b, "recall", **recall, value="LOT-0043")["items"], []
        )
        self.ask(self.b, "recall", 422, **recall, value="--")
        models = dict(recall, by="model", value="k200")
        self.assertEqual(len(self.ask(self.b, "recall", **models)["items"]), 2)

        def step(action, status=200, c=None, **fields):
            entry = self.ask(self.b, "detail", id=key)
            return self.act(
                c or self.b,
                action,
                status,
                id=key,
                revision=entry["revision"],
                **fields,
            )

        step("correct", 422, reason="Typing", **item())
        step("correct", reason="Typing", **item(lot="LOT-0043"))
        old = self.ask(self.b, "recall", **recall, value="LOT-0042")["items"]
        new = self.ask(self.b, "recall", **recall, value="LOT-0043")["items"]
        self.assertEqual((old, [x["id"] for x in new]), ([], [key]))
        self.assertIn(
            "LOT-0042", self.ask(self.b, "detail", id=key)["events"][-1]["note"]
        )
        step("told", reason="Called and booked a review")
        self.act(self.b, "told", 409, id=key, revision=1, reason="Again")
        step("removed", 422, on="2020-01-01", reason="Pain")
        step("removed", on=str(opd.today().date()), reason="Pain")
        step("removed", 409, on=str(opd.today().date()), reason="Pain")
        chart = self.chart()
        self.assertNotIn("implant", chart["orderAlerts"]["risks"])
        self.assertEqual(
            {x["status"] for x in chart["implants"]}, {"In place", "Removed"}
        )
        step("mistake", reason="Wrong patient")
        self.assertEqual(len(self.chart()["implants"]), 1)
        self.assertEqual(self.ask(self.b, "detail", id=key)["actions"], [])

    def test_letter_and_scan_warning_text(self):
        self.assertEqual(implants.caution({}), "")
        row = dict(item(), status="In place", id="1")
        p = dict(implants={str(n): dict(row, product=f"P{n}") for n in range(5)})
        self.assertTrue(implants.caution(p).endswith("and 2 more"))
        p["risks"] = dict(implant=dict(at="2026-01-01", by="X"))
        self.assertIn("On record", alerts.risks(p, opd.today())["implant"])
        self.assertIn("Example Medical Ltd, Knee, Left", implants.brief(p))

    def test_portal_card(self):
        self.act(self.b, "add", encounter=self.t["record"], **item(note="Staff only"))
        p = self.store.run(lambda get, put: get("patient-" + self.pid))
        from backend.clinical.records import Batch
        from backend.clinical.service import patient_view

        def view(scope):
            person = dict(id="0" * 32, role="Patient", scope=scope, name="Example")
            return self.store.run(lambda get, put: patient_view(Batch(get), p, person))

        self.assertEqual(view("Patient")["implants"][0]["lot"], "LOT-0042")
        self.assertNotIn("Staff only", str(view("Patient")["implants"]))
        for scope in ("Billing", "Scheduling"):
            self.assertNotIn("implants", view(scope))


class WardImplants(test_wards.Wards):
    locals().update({k: None for k in dir(test_wards.Wards) if k.startswith("test_")})

    def test_ward_team_records(self):
        stay = self.admit(1)
        site = self.read(self.n, "home")["facility"]

        def add(c, status=200):
            data = dict(item(), facility=site, stay=stay["id"])
            data["date"] = str(self.now.date())
            return self.post(
                c,
                "v2/implants",
                status,
                action="add",
                data=data,
                request_id=str(uuid4()),
            )

        with patch.object(opd.fx.main, "today", lambda: self.now):
            add(self.relief, 403)
            add(self.n)
        patient = self.detail(stay)["patient"]
        self.assertEqual(patient["implants"][0]["product"], "Example knee joint")
        seen = self.read(self.desk, "detail", ward=self.east, id=stay["id"])
        self.assertNotIn("implants", seen["patient"])


if __name__ == "__main__":
    unittest.main()
