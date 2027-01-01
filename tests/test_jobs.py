"""One person, several jobs: a clinic run by one doctor, and managers at the desk."""

import unittest
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.auth import jobs
from backend.auth.staff import provision, staff_key
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.storage import LocalStore
from backend.scheduling.queue import today
from tests import test_operations as ops
from tests import test_outpatient as opd
from tests import test_records as fx

ME = "9000000601"


class Alone(unittest.TestCase):
    """A new clinic with a single general doctor and nobody else."""

    def setUp(self):
        self.store = fx.main.store = LocalStore(
            fx.workspace.name + "/" + uuid4().hex + ".sqlite3"
        )
        self.day = str(today().date())
        self.me = self.hire(ME, "Doctor", directoryScope="*")
        shown = self.me.get("/api/v2/directory").json()
        self.site = shown["primary"]
        duty = next(x for x in shown["items"] if x["kind"] == "assignment")
        names = {x["id"]: x["name"] for x in shown["items"] if "name" in x}
        self.assertEqual(
            [names[duty[k]] for k in ("room", "service")], ["Room 1", "Consultation"]
        )
        # Until the clinic is set up, the desk sends the doctor to the settings.
        r = self.me.get("/api/board")
        self.assertEqual((r.status_code, r.headers["X-Workspace"]), (403, "directory"))
        self.send("v2/directory", "initialize", revision=0, preview=shown["preview"])
        # Any hour and weekday, so the checks do not depend on the clock.
        always = dict(opens="00:00", closes="23:45", weekdays=list(range(7)))
        keep = {k: v for k, v in duty.items() if k not in ("state", "practitionerName")}
        self.send("v2/directory", "save", revision=1, item=dict(keep, **always))
        r = self.me.post("/api/v2/directory/outpatient", json=dict(revision=2))
        self.assertEqual(r.status_code, 200, r.text)
        self.lane = self.board()["lane"]

    def hire(self, number, role, **fields):
        provision(
            self.store, number, "Dr. Only" if number == ME else role, role, fx.PASS
        )

        def save(get, put):
            key, team = staff_key(number), get("org-staff")
            put(key, dict(get(key), **fields))
            team[number].update(fields)
            put("org-staff", team)

        self.store.run(save)
        c = TestClient(fx.main.app, headers=fx.H)
        r = c.post("/api/login", json=dict(phone=number, password=fx.PASS))
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def send(self, path, action, status=200, client=None, desk="", **body):
        r = (client or self.me).post(
            "/api/" + path,
            json=dict(action=action, request_id=str(uuid4()), **body),
            headers={"X-Clinic-Desk": desk},
        )
        self.assertEqual(r.status_code, status, f"{action}: {r.text}")
        return r.json()

    def board(self, client=None):
        r = (client or self.me).get("/api/board")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def command(self, action, status=200, client=None, **fields):
        shown = self.board(client)
        return self.send(
            "command",
            action,
            status,
            client,
            day=self.day,
            assignment=self.lane,
            directoryRevision=shown["directoryRevision"],
            version=shown["version"],
            **fields,
        )

    def work(self, action, status=200, desk="billing", read=False, **fields):
        return self.send(
            "v2/operations" + ("/read" if read else ""),
            action,
            status,
            desk=desk,
            data=dict(facility=self.site, **fields),
        )

    def care(self, action, status=200, patient="", **fields):
        return self.send(
            "care", action, status, patient=patient, version=-1, data=fields
        )

    def give(self, job, status=200, days=30, **fields):
        until = str(today().date() + timedelta(days=days)) if days else ""
        plan = self.store.run(lambda get, put: get(DIRECTORY_KEY))
        mine = self.store.run(lambda get, put: get(staff_key(ME)))["id"]
        return self.work(
            "grant",
            status,
            desk="",
            **dict(user=mine, job=job, through=until, revision=plan["revision"]),
            **fields,
        )

    def pending(self):
        return self.me.get("/api/v2/actions").json()

    def sign(self, visit, patient, **fields):
        path = f"v2/encounters/{visit}"
        chart = self.me.get("/api/" + path).json()["chart"]

        def step(action, status=200, **data):
            return self.send(
                path + "/actions",
                action,
                status,
                patient=patient,
                version=chart["version"],
                data=data,
            )

        draft = step("save", previousDraft="", complaint="Cough", **fields)["draft"]
        final = dict(previousDraft=draft, draft=draft, reviewed=True)
        # Nobody else can record the number, so the doctor enters it once.
        step("sign", 403, **final)
        step("sign", 422, **final, registration="none")
        signed = step("sign", **final, registration="KMC 1")
        self.assertEqual(signed["registration"], "KMC 1")
        team = self.store.run(lambda get, put: get("org-staff"))
        self.assertEqual(team[ME]["registration"], "KMC 1")
        return signed

    def test_one_doctor_runs_the_whole_clinic(self):
        shown = self.board()
        self.assertEqual(
            (shown["staff"]["role"], shown["staff"]["post"]), ("Reception", "Doctor")
        )
        self.assertTrue(shown["lanes"][0]["canStart"])
        # The doctor switches billing on, prices the visit and opens the till.
        plan = self.store.run(lambda get, put: get(DIRECTORY_KEY))
        self.assertEqual(self.work("home", read=True)["off"], [self.site])
        self.work("activate", approved=True, version=plan["revision"])
        home = self.work("home", read=True)
        self.assertEqual((home["desk"], list(home["sites"])), ("billing", [self.site]))
        self.assertEqual(home["off"], [])
        # Then registers, books, sees and bills a patient without anyone's help.
        made = self.send(
            "registration",
            "create",
            patient="",
            version=-1,
            data=dict(name="New Person", phone="9000000611", gender="Female"),
        )
        self.assertTrue(made["patient"])
        ticket = self.command("walkin", name="Lone Patient", phone="9000000610")
        pid = ticket["patient"]
        titles = [x["title"] for x in self.pending()["items"]]
        self.assertEqual(titles.count("Review queue"), 1)
        self.command("start", id=ticket["record"])
        signed = self.sign(ticket["record"], pid)
        self.command("finish", id=ticket["record"])
        chart = self.care("view", patient=pid)["chart"]
        self.assertIn("Visit", [x["kind"] for x in chart["timeline"]])
        self.assertNotIn("actor", chart["timeline"][0])
        self.care("document", patient=pid, id=signed["documentId"])
        self.care("home", day=self.day)
        self.care("kpis", kind="overview", start=self.day, end=self.day)
        till = self.work("open", till="Desk", opening=0)["id"]
        account = self.work("account", read=True, patient=pid)
        self.assertEqual(len(account["charges"]), 1)
        # Cash that does not match is approved by the only person there is.
        shift = self.work("till", read=True, id=till)["shift"]
        self.work(
            "close", shift=till, version=shift["version"], counted=500, reason="Found"
        )
        self.assertIn(
            "Review till variance", [x["title"] for x in self.pending()["items"]]
        )
        shift = self.work("till", read=True, id=till)["shift"]
        args = dict(shift=till, version=shift["version"], reason="Counted twice")
        partner = self.hire("9000000602", "Facility admin", directoryScope="*")
        self.work("approve", 403, **args)
        self.assertTrue(self.board(partner)["lanes"])
        self.dismiss("9000000602")
        self.work("approve", **args)
        self.assertTrue(
            self.store.run(lambda get, put: get("shift-" + till))["approvedAlone"]
        )

    def dismiss(self, number):
        def save(get, put):
            team = get("org-staff")
            team[number]["enabled"] = False
            put("org-staff", team)

        self.store.run(save)

    def test_one_doctor_also_runs_the_tests_and_sells_medicines(self):
        plan = self.store.run(lambda get, put: get(DIRECTORY_KEY))
        self.work("activate", approved=True, version=plan["revision"])
        home = self.send("v2/pharmacy/read", "home", desk="pharmacy", data={})
        self.assertEqual(home["staff"]["role"], "Doctor")
        for job in ("Lab operator", "Result verifier", "Pharmacist"):
            self.give(job)
        home = self.send("v2/pharmacy/read", "home", desk="pharmacy", data={})
        self.assertEqual(home["staff"]["role"], "Pharmacist")
        self.assertEqual(
            [
                x["job"]
                for x in self.work("home", desk="diagnostics", read=True)["desks"]
            ],
            ["Doctor", "Lab operator", "Result verifier"],
        )
        ticket = self.command("walkin", name="Lone Patient", phone="9000000610")
        pid = ticket["patient"]
        self.command("start", id=ticket["record"])
        (order,) = self.sign(
            ticket["record"], pid, tests=["Complete blood count"], orderDetails=[]
        )["orders"]

        def step(action, desk="laboratory", status=200, **fields):
            row = self.work("order", desk=desk, read=True, id=order)
            return self.work(
                action, status, desk=desk, id=order, revision=row["revision"], **fields
            )

        who = dict(identity=pid[-6:].upper(), patient=pid, accession="A1")
        # As the treating doctor, only the doctor's own steps are offered.
        step("accept", "", 403, queue="Lab")
        step("accept", queue="Lab")
        for action in ("collect", "receive", "perform"):
            step(action, **who)
        step("report", narrative="Normal", observations=[])
        # A second verifier would have to check it. Alone, the doctor does.
        other = self.hire("9000000603", "Result verifier")
        self.cover("9000000603")
        step("verify", "results", 403)
        self.dismiss("9000000603")
        step("verify", "results")
        self.assertIsNotNone(other)
        chart = self.care("view", patient=pid)["chart"]
        self.assertIn("Result", [x["kind"] for x in chart["timeline"]])
        # A second doctor's records stay with that doctor.
        self.hire("9000000604", "Doctor")
        rows = [x["kind"] for x in self.care("view", patient=pid)["chart"]["timeline"]]
        self.assertIn("Visit", rows)
        self.give("Pharmacist", days=0)
        home = self.send("v2/pharmacy/read", "home", desk="pharmacy", data={})
        self.assertEqual(home["staff"]["role"], "Doctor")

    def cover(self, number):
        def save(get, put):
            plan = get(DIRECTORY_KEY)
            uid = get(staff_key(number))["id"]
            plan["operations"][self.site]["grants"][uid] = self.day
            put(DIRECTORY_KEY, plan)

        self.store.run(save)


class Managers(unittest.TestCase):
    """A clinic with a full team, run by a manager who treats nobody."""

    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    act = opd.Outpatient.act
    order = ops.Operations.order
    api = ops.Operations.api

    def setUp(self):
        ops.Operations.setUp(self)
        provision(
            self.store,
            "9000000701",
            "Meera Manager",
            "Facility admin",
            "demo-visit-only",
        )
        self.boss = self.login(phone="9000000701")

    def limit(self, scope):
        def save(get, put):
            key = staff_key("9000000701")
            put(key, dict(get(key), directoryScope=scope))

        self.store.run(save)

    def at(self, desk):
        self.boss.headers["X-Clinic-Desk"] = desk
        return self.boss

    def grant(self, number, job, status=200, days=5, client=None):
        until = str(today().date() + timedelta(days=days)) if days else ""
        plan, uid = self.store.run(
            lambda get, put: (get(DIRECTORY_KEY), get(staff_key(number))["id"])
        )
        return self.api(
            client or self.boss,
            "grant",
            status,
            user=uid,
            job=job,
            through=until,
            revision=plan["revision"],
        )

    def test_manager_has_every_option_except_clinical_notes(self):
        shown = self.board(self.boss)
        self.assertEqual(len(shown["lanes"]), len(self.board(self.desk)["lanes"]))
        self.assertFalse(any(x["canStart"] for x in shown["lanes"]))
        other = self.command(
            self.boss, "walkin", self.first, name="Second", phone="9000000111"
        )
        self.command(self.boss, "start", self.first, 1, 403, id=other["record"])
        visit = "v2/encounters/" + self.t["record"]
        self.assertEqual(self.boss.get(opd.BASE + visit).status_code, 403)
        self.order(["Complete blood count"], [])
        self.command(self.b, "finish", self.second, 2, id=self.t["record"])
        chart = self.act(self.boss, "view", patient=self.pid)["chart"]
        doctor = self.act(self.a, "view", patient=self.pid)["chart"]
        self.assertIn("Visit", [x["kind"] for x in doctor["timeline"]])
        self.assertNotIn("Visit", [x["kind"] for x in chart["timeline"]])
        self.assertNotIn("profile", chart)
        uid = next(x["id"] for x in doctor["timeline"] if x["kind"] == "Visit")
        self.act(self.boss, "document", 403, patient=self.pid, id=uid)
        self.act(self.boss, "home")
        self.act(self.boss, "kpis", kind="overview", start=self.day, end=self.day)
        ledger = self.act(self.boss, "home", day=self.day)["report"]
        close = dict(
            day=self.day,
            count=len(ledger["entries"]),
            opening=0,
            counted=ledger["cash"],
            chargeRevision=ledger["reconciliation"]["revision"],
            followUp="Check tomorrow",
        )
        self.act(self.desk, "close-day", 403, **close)
        self.act(self.boss, "close-day", **close)
        for path in ("bookings", "transfers", "safety", "pharmacy", "housekeeping"):
            self.post(
                self.boss,
                f"v2/{path}/read",
                action="home",
                data={},
                request_id=str(uuid4()),
            )
        self.at("billing")
        self.assertEqual(self.api(self.boss, "home", read=True)["desk"], "billing")
        self.api(self.boss, "accounts", read=True, page=-1)
        self.api(self.boss, "account", read=True, patient=self.pid)
        # Asking for a desk that is not theirs changes nothing.
        self.at("laboratory")
        self.api(self.boss, "orders", 403, read=True, page=-1)
        self.at("")
        self.assertEqual(
            self.store.run(lambda get, put: get("access-" + self.pid)["recent"][0])[
                "job"
            ],
            "Finance supervisor",
        )

    def test_manager_list_leaves_covered_work_out(self):
        def titles():
            items = self.boss.get(opd.BASE + "v2/actions").json()["items"]
            return {x["title"] for x in items}

        self.command(self.desk, "walkin", self.first, name="Two", phone="9000000111")
        self.assertNotIn("Manage queue", titles())

        def leave(get, put):
            team = get("org-staff")
            for a in team.values():
                if a["role"] == "Reception":
                    a["enabled"] = False
            put("org-staff", team)

        self.store.run(leave)
        self.assertIn("Manage queue", titles())

    def test_manager_of_one_facility_stays_there(self):
        self.limit(self.site)
        mine = self.board(self.boss)
        self.assertTrue(all(x["facility"] == self.site for x in mine["lanes"]))
        self.act(self.boss, "home", 403)
        # Reception works for every facility, so this manager cannot give it.
        self.grant("9000000077", "Reception", 403)
        self.grant("9000000077", "Cashier")
        self.limit("0" * 32)
        self.assertEqual(self.board(self.boss)["lanes"], [])
        self.command(
            self.boss, "walkin", self.first, 0, 403, name="Two", phone="9000000111"
        )

    def test_extra_work_until_a_date(self):
        self.api(self.desk, "accounts", 403, read=True, page=-1)
        self.grant("9000000001", "Cashier")
        self.desk.headers["X-Clinic-Desk"] = "billing"
        self.api(self.desk, "accounts", read=True, page=-1)
        self.assertEqual(
            self.api(self.desk, "home", read=True)["staff"]["jobs"],
            {"Cashier": {self.site: str(today().date() + timedelta(days=5))}},
        )
        people = self.api(self.boss, "grants", read=True)["people"].values()
        self.assertNotIn("Housekeeping", {x["role"] for x in people})
        self.assertTrue(any(x["jobs"].get("Cashier") for x in people))
        # A nurse covers the front desk as well.
        nurse = self.login(phone="9000000077")
        self.assertEqual(nurse.get(opd.BASE + "board").status_code, 403)
        self.grant("9000000077", "Reception")
        self.assertEqual(self.board(nurse)["staff"]["post"], "Nurse")
        self.grant("9000000077", "Reception", days=0)
        self.grant("9000000077", "Reception", 409, days=0)
        self.assertEqual(nurse.get(opd.BASE + "board").status_code, 403)
        self.grant("9000000067", "Cashier", 409)
        self.grant("9000000001", "Doctor", 409)
        # Results are clinical: a manager cannot open them to themselves.
        self.grant("9000000701", "Result verifier", 403)
        self.grant("9000000701", "Pharmacist")
        self.grant("9000000001", "Pharmacist", 409, days=-1)
        self.grant("9000000001", "Pharmacist", 403, client=self.desk)

        def expire(get, put):
            key = staff_key("9000000001")
            put(key, dict(get(key), jobs={"Cashier": {self.site: "2020-01-01"}}))

        self.store.run(expire)
        self.api(self.desk, "accounts", 403, read=True, page=-1)

    def test_rules(self):
        day = self.day
        doctor = dict(id="d", role="Doctor", directoryScope="*")
        self.assertEqual(jobs.front(doctor, day)["where"], ["*"])
        self.assertIs(jobs.act_as(doctor, ("Pharmacist",), day), doctor)
        held = dict(id="n", role="Nurse", jobs={"Reception": {"s": day}})
        self.assertEqual(jobs.front(held, day)["where"], ["*"])
        late = dict(id="n", role="Nurse", jobs={"Reception": {"s": "2020-01-01"}})
        self.assertIs(jobs.front(late, day), late)
        self.assertTrue(jobs.beside(doctor, day)["front"])


if __name__ == "__main__":
    unittest.main()
