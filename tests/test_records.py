import base64
import io
import os
import tempfile
import unittest
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from backend.auth.staff import provision
from backend.clinical.records import FDI
from backend.infrastructure.storage import LocalStore
from backend.scheduling.queue import today

os.environ.pop("FIRESTORE_PROJECT", None)
os.environ.pop("LOCAL_DEMO", None)
workspace = tempfile.TemporaryDirectory()
os.environ["LOCAL_DB"] = workspace.name + "/test.sqlite3"
from backend import main

H = {"X-Clinic": "1"}
PASS = "private-fictional-only"


class RecordTests(unittest.TestCase):
    def setUp(self):
        main.store = LocalStore(workspace.name + "/" + uuid4().hex + ".sqlite3")
        main.DEMO = True
        self.addCleanup(setattr, main, "DEMO", False)
        self.staff = TestClient(main.app, headers=H)
        self.portal = TestClient(main.app, headers=H)
        self.person = dict(
            name="Test Patient", phone="9000000000", dob="1990-01-01", verified=True
        )
        self.date = str(today().date() + timedelta(days=3))
        self.version = -1
        self.pid = ""
        self.login("Dentist")
        self.pid = self.op("register", self.person)["patient"]
        self.view()

    def login(self, role):
        number = "9000000021" if role == "Dentist" else "9000000022"
        provision(main.store, number, "Test " + role, role, PASS)
        self.assertEqual(
            self.staff.post(
                "/api/login", json=dict(phone=number, password=PASS)
            ).status_code,
            200,
        )

    def op(self, action, data=None, status=200, portal=False, version=None):
        payload = dict(
            action=action,
            data=data or {},
            patient=self.pid,
            request_id=str(uuid4()),
            version=self.version if version is None else version,
        )
        if portal:
            r = self.portal.post("/api/portal", json=payload)
        else:
            r = self.staff.post("/api/care", json=payload)
        self.assertEqual(r.status_code, status, (action, r.text[:400]))
        return r.json()

    def view(self, portal=False):
        chart = self.op("view", portal=portal)["chart"]
        self.version = chart["version"]
        return chart

    def doc(self, kind):
        meta = next(m for m in self.view()["timeline"] if m["kind"] == kind)
        return self.op("document", dict(id=meta["id"]))

    def invite(self, scope="Patient"):
        secret = uuid4().hex
        acc = self.op(
            "grant",
            dict(
                name="Owner",
                scope=scope,
                evidence="Verified",
                verified=True,
                secret=secret,
                expires=self.date,
            ),
        )["account"]
        body = dict(account=acc, password=PASS, invite=secret)
        self.assertEqual(
            self.portal.post("/api/portal/login", json=body).status_code, 200
        )
        self.assertEqual(
            self.portal.post("/api/portal/login", json=body).status_code, 403
        )
        return self.view()["grants"][-1]["id"]

    def test_requested_report(self):
        self.invite()
        self.op("request", dict(text="Example", kind="Reschedule"), portal=True)
        task = self.op("home")["inbox"][0]
        self.op("resolve", dict(id=task["id"], state="Closed", reply="Confirmed"))
        self.view()
        path = "/api/portal/reports/"

        def upload(key, raw):
            return self.portal.post(
                path + key, content=raw, headers={"Content-Type": "application/pdf"}
            )

        raw = io.BytesIO()
        Image.new("RGB", (100, 100), "red").save(raw, "PDF")
        self.assertEqual(upload(uuid4().hex, raw.getvalue()).status_code, 409)
        self.op("request", dict(kind="Report received", text="fake"), 422, True)
        key = self.op("request-report", dict(label="Test report", due=self.date))[
            "request"
        ]
        self.assertEqual(self.view(True)["reports"][0]["id"], key)
        self.assertEqual(upload(key, b"bad").status_code, 422)
        self.assertEqual(upload(key, raw.getvalue()).status_code, 200)
        self.assertEqual(upload(key, raw.getvalue()).status_code, 200)
        self.assertEqual(upload(key, b"different").status_code, 409)
        doc = self.doc("Report")
        self.assertEqual(len(doc["pages"]), 1)
        self.assertTrue(base64.b64decode(doc["pages"][0]).startswith(b"\xff\xd8"))
        self.op("document", dict(id=doc["id"]), 403, True)
        self.op("review-report", dict(id=key, decision="Reviewed", reply="Thanks"))
        self.assertEqual(self.view(True)["reports"][0]["reply"], "Thanks")
        self.assertFalse(self.op("home")["inbox"])

    def test_report_scope_and_cancel(self):
        self.invite("Family")
        key = self.op("request-report", dict(label="Report", due=self.date))["request"]
        self.assertNotIn("reports", self.view(True))
        path = "/api/portal/reports/" + key
        kwargs = dict(content=b"bad", headers={"Content-Type": "image/png"})
        self.assertEqual(self.portal.post(path, **kwargs).status_code, 403)
        self.invite()
        self.op("cancel-report", dict(id=key))
        self.assertEqual(self.portal.post(path, **kwargs).status_code, 409)
        self.assertEqual(self.staff.post(path, **kwargs).status_code, 401)
        self.login("Reception")
        self.view()
        self.op("request-report", dict(label="Test", due=self.date), 403)
        self.assertNotIn("reports", self.view())

    def test_report_wrong_patient_and_expiry(self):
        self.invite()
        key = self.op("request-report", dict(label="Report", due=self.date))["request"]
        path = "/api/portal/reports/" + key
        raw = io.BytesIO()
        Image.new("RGB", (50, 50), "blue").save(raw, "PNG")
        kwargs = dict(content=raw.getvalue(), headers={"Content-Type": "image/png"})

        # Simulate a past deadline while keeping a valid login.
        def expire(get, put):
            p = get("patient-" + self.pid)
            p["reports"][0]["due"] = str(today().date() - timedelta(days=1))
            put("patient-" + self.pid, p)

        main.store.run(expire)
        self.assertEqual(self.portal.post(path, **kwargs).status_code, 409)
        self.pid = self.op("register", dict(self.person, name="Other"))["patient"]
        self.view()
        other = self.op("request-report", dict(label="Report", due=self.date))[
            "request"
        ]
        self.assertEqual(
            self.portal.post("/api/portal/reports/" + other, **kwargs).status_code, 409
        )
        self.view()
        self.invite()
        self.assertEqual(
            self.portal.post("/api/portal/reports/" + other, **kwargs).status_code, 200
        )

    def draft(self):
        med = dict(
            name="Demo",
            ingredient="Fiction",
            strength="Example",
            form="Test",
            route="Sample route",
        )
        self.op("catalogue-change", dict(kind="medicines", revision=0, **med))
        c = self.op("catalogue", version=-1)
        line = dict(
            id=c["medicines"][0]["id"],
            dose="a",
            route="b",
            timing="c",
            duration="d",
            quantity="e",
            directions="Not for use",
        )
        teeth = [dict(tooth=t, surface="Whole", finding="Test") for t in FDI]
        self.op(
            "save",
            dict(
                teeth=teeth,
                rx=[line],
                current="Reviewed",
                allergies="Reviewed",
                history="Private note",
                complaint="Example",
                assessment="Test only",
            ),
        )
        return dict(draft=self.view()["draft"]["id"], manual=True, reviewed=True)

    def test_chart_release_and_revoke(self):
        sign = self.draft()
        self.op("sign", {**sign, "manual": False}, 422)
        main.DEMO = False
        self.op("sign", sign, 403)
        main.DEMO = True
        self.op("sign", sign)
        self.op("sign", sign, 409)
        self.assertEqual(len(self.view()["findings"]), 32)
        rx = self.doc("Prescription")
        visit = self.doc("Visit")
        grant = self.invite()
        self.assertEqual(self.view(True)["timeline"], [])
        self.op("release", dict(id=visit["id"], release=True), 403)
        self.op("document", dict(id=visit["id"]), 403, True)
        self.op("release", dict(id=rx["id"], release=True))
        self.assertEqual(len(self.view(True)["timeline"]), 1)
        self.op("correct", dict(id=rx["id"], reason="test"))
        self.assertEqual(
            self.op("document", dict(id=rx["id"]), portal=True)["status"], "Cancelled"
        )
        self.view()
        self.op("revoke", dict(id=grant))
        self.op("view", status=401, portal=True)

    def test_catalogue_retirement(self):
        sign = self.draft()
        med = self.op("catalogue", version=-1)["medicines"][0]
        self.op(
            "catalogue-change", dict(revision=1, kind="medicines", retire=med["id"])
        )
        self.op("sign", sign, 409)
        self.assertTrue(self.view()["draft"])

    def test_billing(self):
        self.op(
            "catalogue-change",
            dict(kind="procedures", name="Example", price=120000, revision=0),
        )
        item = self.op("catalogue", version=-1)["procedures"][0]
        lines = [
            dict(id=item["id"], price=item["price"], qty=1, discount=10000, site=16)
        ]
        self.op("quote", dict(lines=lines, expires=self.date))
        q = self.doc("Quote")
        self.assertEqual(q["content"]["total"], 110000)
        detail = dict(id=q["id"], selected=[0], evidence="Client confirmed")
        self.op("invoice", detail, 409)
        self.op("accept", detail)
        self.view()
        self.op("invoice", detail)
        inv = self.doc("Invoice")
        self.op("invoice", detail, 409)
        pay = dict(
            id=inv["id"], method="UPI", reference="test", amount=60000, confirmed=True
        )
        self.op("pay", pay)
        receipt = self.doc("Receipt")
        self.op("pay", {**pay, "amount": 10000}, 409)
        self.op("refund", dict(id=receipt["id"], amount=10000, reason="returned"))
        self.assertEqual(self.doc("Invoice")["balance"], 60000)
        self.op("credit", dict(id=inv["id"], amount=10000, reason="rebate"))
        self.assertEqual(self.doc("Invoice")["balance"], 50000)
        report = self.op("home")["report"]
        self.assertEqual((report["captured"], report["refunded"]), (60000, 10000))

    def test_requests_and_appointment(self):
        self.invite()
        self.op("book", dict(day=self.date, time="12:00", duration=30, visit="Test"))
        appt = self.view(True)["appointments"][0]
        self.op("request", dict(text="Please move", kind="Reschedule"), portal=True)
        task = self.op("home")["inbox"][0]
        self.op("resolve", dict(id=task["id"], state="Closed", reply="Confirmed"))
        self.assertEqual(self.view(True)["requests"][0]["reply"], "Confirmed")
        version = self.staff.get("/api/board").json()["version"]
        r = self.staff.post(
            "/api/command",
            json=dict(
                day=self.date,
                action="move",
                version=version,
                request_id=str(uuid4()),
                id=appt["id"],
                time="14:00",
            ),
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.view(True)["appointments"][0]["time"], "14:00")
        self.op("personal", dict(text="Personal history"), portal=True)
        self.assertNotIn("Personal history", str(self.view()))

    def test_attachments_and_roles(self):
        self.op("image", dict(image="invalid", caption="Bad"), 422)
        buf = io.BytesIO()
        Image.new("RGB", (2, 2)).save(buf, "PNG")
        self.op(
            "image",
            dict(image=base64.b64encode(buf.getvalue()).decode(), caption="Test"),
        )
        image = self.doc("Image")
        self.invite("Scheduling")
        self.op("release", dict(id=image["id"], release=True))
        self.op("document", dict(id=image["id"]), 403, True)
        self.login("Reception")
        self.assertNotIn("profile", self.view())
        self.op("save", {}, 403)
        self.op("document", dict(id=image["id"]), 403)

    def test_duplicate_family(self):
        self.op("register", self.person, 409)
        other = self.op("register", {**self.person, "name": "Sibling"})["patient"]
        self.assertNotEqual(other, self.pid)
        self.assertEqual(len(self.op("lookup", self.person)["people"]), 2)
        self.invite()
        self.pid = other
        self.assertNotEqual(self.view(True)["id"], other)

    def test_sign_reauthentication(self):
        self.op(
            "save",
            dict(
                allergies="Reviewed",
                current="Reviewed",
                complaint="Example",
                assessment="Test",
            ),
        )
        data = {"draft": self.view()["draft"]["id"], "reviewed": True}
        main.DEMO = False
        self.op("sign", data, 403)
        self.op("sign", {**data, "confirmation": PASS})
        self.assertEqual(self.doc("Visit")["content"]["assessment"], "Test")

    def test_continuity_during_restriction(self):
        from backend.admin.subscription import configure

        configure(main.store, "Clinic", "restricted", today().date(), 2, "example")
        self.op("register", {**self.person, "name": "Other"}, 403)
        self.assertEqual(self.view()["name"], self.person["name"])
        self.op("recall", {"due": str(today().date()), "text": "Return"})
        self.assertEqual(
            self.staff.get("/api/board").json()["reminders"], [str(today().date())]
        )

    def test_active_entry_link(self):
        def command(action, **kwargs):
            version = self.staff.get("/api/board").json()["version"]
            resp = self.staff.post(
                "/api/command",
                json=dict(
                    day=str(today().date()),
                    action=action,
                    version=version,
                    request_id=str(uuid4()),
                    **kwargs,
                ),
            )
            self.assertEqual(resp.status_code, 200)
            return resp.json()["record"]

        entry = command("walkin", name=self.person["name"], phone=self.person["phone"])
        command("start", id=entry)
        self.op("link", dict(entry=entry, verified=True))
        self.view()
        self.op(
            "save",
            dict(
                entry=entry,
                allergies="Reviewed",
                current="Reviewed",
                complaint="Example",
                assessment="Test",
            ),
        )
        command("finish", id=entry)
        self.assertEqual(self.view()["draft"]["entry"], entry)

    def test_close_day(self):
        self.op(
            "close-day",
            {
                "day": str(today().date()),
                "count": 0,
                "opening": 10000,
                "counted": 10000,
            },
        )
        self.assertEqual(self.op("home")["report"]["close"]["variance"], 0)
        self.op(
            "close-day",
            {"day": str(today().date()), "count": 0, "opening": 0, "counted": 0},
            409,
        )

    def test_large_catalogue(self):
        from backend.clinical.records import Batch, store_catalogue

        def seed(get, put):
            tx = Batch(get)
            items = [
                dict(
                    id=uuid4().hex,
                    active=True,
                    name="Demo " + str(i),
                    ingredient="Synthetic",
                    strength="Example",
                    route="Test",
                    form="Test",
                    alias=uuid4().hex,
                )
                for i in range(10000)
            ]
            store_catalogue(tx, dict(version=10000, medicines=items, procedures=[]))
            tx.flush(put)

        main.store.run(seed)
        self.assertEqual(len(self.op("catalogue", version=-1)["medicines"]), 10000)
        self.assertTrue(self.op("catalogue", version=10000)["unchanged"])
