"""Patients coming from and going to other hospitals, including a second clinic."""

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from backend import demo_outpatient
from backend.demo_outpatient import CODE, seed_parallel
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import scope
from tests import test_outpatient as opd

OTHER = "org-000000000003"
LETTER = dict(
    need="Heart specialist review",
    reason="Chest pain with ECG changes",
    condition="Stable, pulse 88",
    treatment="Aspirin given",
    allergies="None known",
)
AGREED = dict(by="Patient", explained=True)


class Transfers(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.addCleanup(setattr, opd.fx.main, "DEMO", opd.fx.main.DEMO)
        opd.fx.main.DEMO = True
        self.root = opd.fx.main.store
        self.site = self.primary(self.store)
        self.manager(self.store)

    def primary(self, store):
        return store.run(lambda get, put: get(DIRECTORY_KEY)["primary"])

    def manager(self, store):
        def grant(get, put):
            team = get("org-staff")
            team["9000000000"]["directoryScope"] = "*"
            put("org-staff", team)

        store.run(grant)

    def api(self, c, action, status=200, read=False, site=None, key=None, **fields):
        return self.post(
            c,
            "v2/transfers" + ("/read" if read else ""),
            status,
            request_id=key or str(uuid4()),
            action=action,
            data=dict(facility=site or self.site, **fields),
        )

    def step(self, c, case, action, status=200, site=None, **fields):
        row = self.api(c, "detail", read=True, id=case, site=site)
        return self.api(
            c, action, status, id=case, revision=row["revision"], site=site, **fields
        )

    def visit(self, name="Test person", phone="9000000130"):
        ticket = self.command(
            self.desk,
            "walkin",
            self.second,
            self.board(self.desk, self.second)["version"],
            name=name,
            phone=phone,
        )
        self.command(
            self.b,
            "start",
            self.second,
            self.board(self.desk, self.second)["version"],
            id=ticket["record"],
        )
        return ticket

    def titles(self, c):
        r = c.get(opd.BASE + "v2/actions")
        self.assertEqual(r.status_code, 200, r.text)
        return [x["title"] for x in r.json()["items"]]

    def kinds(self, pid, store=None):
        p = (store or self.store).run(lambda get, put: get("patient-" + pid))
        return [m["kind"] for m in p["timeline"]]

    def test_incoming_patient(self):
        call = dict(
            kind="Transfer",
            urgency="Urgent",
            hospital=dict(name="City Hospital", city="Pune", phone="0201234567"),
            patient=dict(name="Asha Example", phone="9000000140", about="Woman, 54"),
            letter=None,
        )
        call.pop("letter")
        self.api(self.desk, "log", 422, **call)
        case = self.api(self.desk, "log", **call, **LETTER)["id"]
        self.assertIn("Answer a patient transfer request", self.titles(self.b))
        # Reception cannot accept a patient on a doctor's behalf.
        doctor = self.board(self.b)["staff"]["id"]
        yes = dict(place="Outpatient", doctor=doctor, note="Bring the ECG")
        self.step(self.desk, case, "accept", 403, **yes)
        self.step(self.b, case, "accept", 409, **dict(yes, doctor="0" * 32))
        self.step(self.b, case, "accept", **yes)
        self.assertIn("Patient expected from another hospital", self.titles(self.desk))
        arrived = dict(new=dict(name="Asha Example", phone="9000000140", age=54))
        self.step(self.b, case, "arrive", 403, lane=self.second, **arrived)
        self.step(self.desk, case, "arrive", lane=self.second, **arrived)
        row = self.api(self.desk, "detail", read=True, id=case)
        waiting = self.board(self.b)["active"]
        self.assertEqual([t["name"] for t in waiting], ["Asha Example"])
        self.assertTrue(waiting[0]["priority"])
        self.assertEqual(self.kinds(row["patient"]), ["Referral received"])
        self.step(self.desk, case, "reply", 403, summary="Seen")
        self.assertIn("Reply to the referring hospital", self.titles(self.b))
        self.step(self.b, case, "reply", summary="Seen and treated", advice="Rest")
        self.assertEqual(
            self.kinds(row["patient"]), ["Referral reply", "Referral received"]
        )
        self.assertEqual(self.api(self.desk, "list", read=True)["items"], [])
        self.assertEqual(
            self.api(self.desk, "history", read=True)["items"][0]["status"], "Completed"
        )
        # The hospital's details are remembered for next time.
        saved = self.api(self.desk, "options", read=True)["hospitals"]
        self.assertEqual(saved[0]["name"], "City Hospital")

    def test_outgoing_patient(self):
        ticket = self.visit()

        def police(get, put):
            p = get("patient-" + ticket["patient"])
            put("patient-" + p["id"], dict(p, legal={"a" * 32: "MLC-TEST01"}))

        self.store.run(police)
        letter = dict(
            dict(LETTER, allergies="", pending="Blood culture"),
            to="outside",
            kind="Transfer",
            urgency="Urgent",
            encounter=ticket["record"],
            hospital=dict(name="Heart Institute"),
        )
        self.api(self.desk, "send", 403, consent=AGREED, **letter)
        for junk in ("0" * 32, 7, "open-" + self.site):
            self.api(self.b, "list", read=True, id=junk)
            self.api(
                self.b, "detail", 404 if junk == "0" * 32 else 422, read=True, id=junk
            )
        self.api(self.b, "prefill", read=True, encounter=ticket["record"])
        log = self.store.run(lambda get, put: get("access-" + ticket["patient"]))
        self.assertEqual(log["recent"][0]["action"], "transfers-prefill")
        self.api(self.a, "send", 403, consent=AGREED, **letter)
        self.api(self.b, "send", 422, **letter)
        self.api(self.b, "send", 422, consent=dict(by="Relative"), **letter)
        key = str(uuid4())
        case = self.api(self.b, "send", key=key, consent=AGREED, **letter)["id"]
        self.assertEqual(
            self.api(self.b, "send", key=key, consent=AGREED, **letter)["id"], case
        )
        self.assertEqual(self.kinds(ticket["patient"]), ["Transfer letter"])
        go = dict(
            travel=dict(
                mode="Ambulance with a nurse", escort="Nurse Rao", condition="Stable"
            ),
            handover=True,
        )
        # An urgent patient waits for the other hospital's answer.
        self.step(self.b, case, "leave", 403, **go)
        self.step(self.desk, case, "refused", reason="No bed")
        self.assertIn("Transfer · Declined", self.titles(self.b))
        self.step(
            self.b,
            case,
            "redirect",
            to="outside",
            hospital=dict(name="Metro Hospital"),
        )
        row = self.api(self.b, "detail", read=True, id=case)
        self.assertEqual(
            (row["hospital"], row["status"]), ("Metro Hospital", "Requested")
        )
        self.step(self.desk, case, "accepted", name="Dr. Sen, emergency desk")
        self.step(self.b, case, "leave", 422, **dict(go, handover=False))
        self.step(self.b, case, "leave", **go)
        self.step(self.desk, case, "reached", name="Nurse Iyer")
        self.step(
            self.b,
            case,
            "outcome",
            summary="Stent placed",
            review="Follow up in a week",
        )
        self.assertEqual(
            self.kinds(ticket["patient"]),
            ["Referral outcome", "Transfer letter", "Transfer letter"],
        )
        letter = self.api(self.desk, "letter", read=True, id=case)["content"]
        self.assertEqual(letter["hospital"], "Metro Hospital")
        # Nothing the next hospital needs may be missing from the printed letter.
        self.assertEqual(letter["awaited"], "Blood culture")
        self.assertEqual(letter["policeCase"], "MLC-TEST01")
        self.assertEqual(letter["allergies"], "Not recorded")
        self.assertNotIn("pending", letter)

    def test_emergency_leaves_without_an_answer(self):
        ticket = self.visit()
        case = self.api(
            self.b,
            "send",
            to="outside",
            kind="Transfer",
            urgency="Emergency",
            encounter=ticket["record"],
            hospital=dict(name="Trauma Centre"),
            consent=dict(by="Emergency, no one available", explained=True),
            **LETTER,
        )["id"]
        go = dict(
            travel=dict(mode="Ambulance", escort="Paramedic", condition="Critical"),
            handover=True,
        )
        self.step(self.b, case, "leave", 422, **go)
        self.step(self.b, case, "leave", reason="Life at risk", **go)
        row = self.api(self.b, "detail", read=True, id=case)
        self.assertIn("Left before acceptance", row["events"][-1]["note"])

    def test_between_branches(self):
        def branch(get, put):
            plan = get(DIRECTORY_KEY)
            source = plan["items"][self.site]
            plan["items"]["b" * 32] = dict(source, id="b" * 32, name="North Branch")
            put(DIRECTORY_KEY, plan)

        self.store.run(branch)
        ticket = self.visit()
        case = self.api(
            self.b,
            "send",
            to="site",
            branch="b" * 32,
            kind="Referral",
            urgency="Routine",
            encounter=ticket["record"],
            consent=AGREED,
            **LETTER,
        )["id"]
        rows = self.store.run(lambda get, put: get("transfers-open-" + "b" * 32))
        (peer,) = rows.values()
        self.assertEqual((peer["direction"], peer["label"]), ("In", "Test person"))
        # Staff of one branch cannot answer for the other.
        self.api(self.b, "detail", 404, read=True, id=peer["id"])
        self.step(self.b, case, "cancel", reason="Patient chose to stay")
        rows = self.store.run(lambda get, put: get("transfers-open-" + "b" * 32))
        self.assertEqual(rows, {})

    def second_clinic(self):
        with patch.object(demo_outpatient, "CODE", OTHER):
            seed_parallel(self.root)
        store = scope(self.root, OTHER)
        self.manager(store)
        return store, self.primary(store)

    def test_between_linked_clinics(self):
        away, there = self.second_clinic()

        def use(code):
            return patch.object(opd, "BASE", f"/c/{code}/api/")

        with use(OTHER):
            manager, reception, doctor = [
                self.login(phone=n) for n in ("9000000000", "9000000001", "9000000088")
            ]
            receiver = self.board(doctor)
            self.api(reception, "link-offer", 403, site=there)
            code = self.api(manager, "link-offer", site=there)["code"]
            self.api(manager, "link-join", 409, site=there, code=code)
        self.api(self.desk, "link-join", 403, code=code)
        self.api(self.a, "link-join", 409, code=code[:-1] + "0")
        self.api(self.a, "link-join", 409, code="org-0000000000ff." + "A" * 12)
        ticket = self.visit()
        send = dict(
            to="clinic",
            clinic=OTHER,
            kind="Transfer",
            urgency="Urgent",
            encounter=ticket["record"],
            consent=AGREED,
            **LETTER,
        )
        self.api(self.b, "send", 409, **send)
        self.api(self.a, "link-join", code=code)
        self.api(self.a, "link-join", 409, code=code)
        case = self.api(self.b, "send", **send)["id"]
        with use(OTHER):
            (row,) = self.api(doctor, "list", read=True, site=there)["items"]
            detail = self.api(doctor, "detail", read=True, id=row["id"], site=there)
            self.assertEqual(detail["letter"]["reason"], LETTER["reason"])
            # The sending clinic's chart number and staff list are not shared.
            self.assertNotIn(ticket["patient"], str(detail))
            self.api(doctor, "detail", 404, read=True, id=case, site=there)
            self.step(
                doctor,
                row["id"],
                "accept",
                site=there,
                place="Outpatient",
                doctor=receiver["staff"]["id"],
            )
        sent = self.api(self.b, "detail", read=True, id=case)
        self.assertEqual(sent["status"], "Accepted")
        self.assertNotIn("accepted", sent["actions"])
        self.step(
            self.b,
            case,
            "leave",
            handover=True,
            travel=dict(mode="Own vehicle", condition="Stable"),
        )
        with use(OTHER):
            self.step(
                reception,
                row["id"],
                "arrive",
                site=there,
                lane=receiver["lane"],
                new=dict(name="Test person", phone="9000000130", age=40),
            )
            self.assertEqual(self.board(doctor)["active"][0]["name"], "Test person")
            self.step(
                doctor, row["id"], "reply", site=there, summary="Treated", advice="Rest"
            )
            person = self.api(doctor, "detail", read=True, id=row["id"], site=there)
            self.assertNotEqual(person["patient"], ticket["patient"])
        self.assertIn("Review the other hospital's reply", self.titles(self.b))
        self.step(self.b, case, "review", review="Seen")
        self.assertEqual(self.kinds(ticket["patient"])[0], "Referral outcome")
        # Ending the link stops new letters at once, on both sides.
        with use(OTHER):
            self.api(manager, "link-end", site=there, code=CODE)
        self.api(self.b, "send", 409, **send)
        items = self.api(self.a, "links", read=True)["items"]
        self.assertEqual(items[0]["state"], "Ended")
        self.assertIsNotNone(away)

    def test_no_show_and_access(self):
        call = dict(
            kind="Referral",
            urgency="Routine",
            hospital=dict(name="City Hospital"),
            patient=dict(name="", about="Man, about 60"),
            expected=str(opd.today().date() + timedelta(days=1)) + "T10:00",
            **LETTER,
        )
        nurse = self.login(phone="9000000077")
        self.api(nurse, "home", 403, read=True)
        self.api(nurse, "log", 403, **call)
        case = self.api(self.desk, "log", **call)["id"]
        row = self.api(self.desk, "list", read=True)["items"][0]
        self.assertEqual(row["label"], "Name not known")
        doctor = self.board(self.b)["staff"]["id"]
        self.step(self.b, case, "accept", place="Emergency", doctor=doctor)
        self.step(self.desk, case, "absent", reason="Went elsewhere")
        self.assertEqual(self.api(self.desk, "list", read=True)["items"], [])
        self.step(self.desk, case, "arrive", 403)


if __name__ == "__main__":
    unittest.main()
