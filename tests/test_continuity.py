import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Semaphore
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import InvalidToken
from fastapi import HTTPException

from backend.clinical import dictation
from tests import test_records
from tests.test_offline import reopen, saved


class ContinuityTests(TestCase):
    def setUp(self):
        self.c = test_records.RecordTests()
        self.c.setUp()
        self.addCleanup(self.c.doCleanups)

    def privacy(self, action, expected=200, **data):
        response = self.c.portal.post(
            "/api/portal/privacy",
            json={
                "version": self.c.version,
                "action": action,
                "password": test_records.PASS,
                **data,
            },
        )
        self.assertEqual(response.status_code, expected, response.text[:100])
        return response.json()

    def test_recovery_drill(self):
        from backend import main

        c = self.c
        c.test_billing()
        c.test_requested_report()
        password = uuid4().hex
        blob = saved(main.store, "example", password)
        self.assertNotIn(b"Test Patient", blob)
        result = reopen(blob, "example", password)
        self.assertEqual(result["charts"], 1)
        self.assertEqual(result["report_pages"], 1)
        self.assertEqual(result["ledger_entries"], 4)
        with self.assertRaises(InvalidToken):
            reopen(blob[:-30], "example", password)
        with self.assertRaises(ValueError):
            reopen(blob, "wrong", password)
        self.assertEqual(c.view(True)["id"], c.pid)

    def test_privacy(self):
        c = self.c
        delegate = c.invite("Family")
        self.privacy("export", 403)
        c.invite()
        self.assertEqual(c.view(True)["delegates"][0]["id"], delegate)
        self.privacy("withdraw", 403, password="invalid", id=delegate)
        self.privacy("withdraw", id=delegate)
        self.assertEqual(c.view(True)["delegates"], [])
        c.op("personal", {"text": "Private"}, portal=True)
        c.view()
        c.op("save", dict(complaint="Example"))
        c.op("sign", dict(draft=c.view()["draft"]["id"], reviewed=True))
        meta = c.doc("Summary")
        c.op("release", dict(id=meta["id"], release=True))
        c.view(True)
        result = self.privacy("export")
        self.assertNotIn("personal", result["record"])
        self.assertEqual([x["kind"] for x in result["documents"]], ["Summary"])
        self.assertEqual(
            self.privacy("export", personal=True)["record"]["personal"][0]["text"],
            "Private",
        )
        self.privacy("change-password", replacement="a different long passphrase")
        c.op("view", status=401, portal=True)

    def test_contact(self):
        c = self.c
        gid = c.invite()
        c.op("book", dict(day=c.date, time="10:00", duration=30, visit="Recall"))
        c.view()
        data = dict(phone="9000000999", reason="Change")
        c.op("change-contact", data, 422)
        c.op("change-contact", {**data, "verified": True})
        self.assertEqual(c.view()["phone"], data["phone"])
        self.assertEqual(
            c.staff.get("/api/board", params={"day": c.date}).json()["appointments"][0][
                "phone"
            ],
            data["phone"],
        )
        c.op("view", status=401, portal=True)
        secret = uuid4().hex
        account = c.op(
            "reinvite", dict(id=gid, verified=True, evidence="Confirmed", secret=secret)
        )["account"]
        self.assertEqual(
            c.portal.post(
                "/api/portal/login",
                json=dict(account=account, password=test_records.PASS, invite=secret),
            ).status_code,
            200,
        )
        self.assertEqual(c.view(True)["phone"], data["phone"])
        c.login("Reception")
        c.op("change-contact", {**data, "verified": True}, 403)

    def test_consent(self):
        c = self.c
        c.invite()
        data = dict(
            scope="Test", decision="Declined", evidence="Example", confirmed=True
        )
        c.op("consent", data)
        self.assertEqual(c.doc("Consent")["content"]["decision"], "Declined")
        self.assertFalse(c.view(True)["timeline"])
        c.login("Reception")
        c.op("consent", data, 403)

    def test_demo_environment(self):
        with (
            TemporaryDirectory() as folder,
            patch.dict(os.environ, {"LOCAL_DEMO": "1"}, clear=True),
        ):
            path = Path(folder) / ".env"
            path.write_text(
                'ai_api_key = "gsk_' + "x" * 40 + '"\nFIRESTORE_PROJECT=forbidden'
            )
            with patch.dict(os.environ, K_SERVICE="private"):
                dictation.configure_demo(path)
                self.assertFalse(dictation.enabled())
            dictation.configure_demo(path)
            self.assertTrue(dictation.enabled())
            self.assertNotIn("FIRESTORE_PROJECT", os.environ)

    def test_text_draft_is_ephemeral(self):
        c = self.c
        draft = {k: "" for k in dictation.FIELDS}
        draft.update(
            complaint="Example",
            medicines=["wrong", "Example A"],
            tests=["Test B"],
            imaging=["Scan C", "absent"],
        )
        with (
            patch.dict(os.environ, AI_APPROVED="yes", AI_API_KEY="test"),
            patch.object(
                dictation,
                "call",
                return_value={"choices": [{"message": {"content": json.dumps(draft)}}]},
            ) as provider,
        ):
            c.op("ai-permission", dict(enabled=True, scope=dictation.scope()))
            r = c.staff.post(
                "/api/dictation",
                content=b"Example. Propose Example A, Test B and Scan C.",
                headers={
                    "Content-Type": "text/plain",
                    "X-Chart": c.pid,
                },
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["imaging"], ["Scan C"])
            self.assertEqual(r.json()["medicines"], ["Example A"])
            self.assertEqual(provider.call_count, 1)
            self.assertFalse(c.view()["draft"])

    def test_extra_assistant_requests_are_turned_away_uncounted(self):
        c = self.c
        started, finish = Semaphore(0), Event()

        def provider(*args, **kwargs):
            started.release()
            finish.wait(20)
            raise HTTPException(502, "Provider unavailable")

        def dictate():
            return c.staff.post(
                "/api/dictation",
                content=b"Example note.",
                headers={"Content-Type": "text/plain", "X-Chart": c.pid},
            )

        def used():
            key = "dictations-" + str(test_records.today().date())
            return test_records.main.store.run(lambda get, put: get(key))["count"]

        with (
            patch.dict(os.environ, AI_APPROVED="yes", AI_API_KEY="test"),
            patch.object(dictation, "call", provider),
            ThreadPoolExecutor(2) as pool,
        ):
            c.op("ai-permission", dict(enabled=True, scope=dictation.scope()))
            try:
                waiting = [pool.submit(dictate) for _ in range(2)]
                for _ in waiting:
                    self.assertTrue(started.acquire(timeout=20))
                extra = dictate()
                self.assertEqual(extra.status_code, 429, extra.text)
                self.assertEqual(extra.headers["x-assistant"], "busy")
                self.assertEqual(used(), 2)
                self.assertEqual(c.view()["id"], c.pid)  # Ordinary work continues.
            finally:
                finish.set()
            self.assertEqual([r.result().status_code for r in waiting], [502, 502])
            # A failed request gives its place back.
            self.assertEqual(dictate().status_code, 502)
            self.assertEqual(used(), 3)

    def test_draft_rejects_inventions_and_masks_identifiers(self):
        c = self.c
        output = {k: "" for k in dictation.FIELDS}
        output.update(
            complaint="tooth pain",
            history="Chief complaint tooth pain.",
            exam="swelling",
            assessment="Inferred illness",
            plan="Invented plan",
            advice="Made up advice",
            followUp="Return next Friday.",
            medicines=["ExampleDrug"],
            tests=[],
            imaging=[],
        )
        with (
            patch.dict(os.environ, AI_APPROVED="yes", AI_API_KEY="test"),
            patch.object(
                dictation,
                "call",
                return_value={
                    "choices": [{"message": {"content": json.dumps(output)}}]
                },
            ) as provider,
        ):
            c.op("ai-permission", dict(enabled=True, scope=dictation.scope()))
            r = c.staff.post(
                "/api/dictation",
                content=b"Test Patient 9000000000. Chief complaint tooth pain. No swelling. Do not take ExampleDrug. Return next Friday.",
                headers={"Content-Type": "text/plain", "X-Chart": c.pid},
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(
                r.json()["fields"],
                {"complaint": "tooth pain", "followUp": "Return next Friday"},
            )
            self.assertFalse(r.json()["medicines"])
            self.assertIn("plan", r.json()["omitted"])
            prompt = provider.call_args.kwargs["json"]["messages"][1]["content"]
            self.assertNotIn("9000000000", prompt)
            self.assertNotIn("Test Patient", prompt)

    def test_chart_permission_and_review(self):
        c = self.c

        def analyze(expected=200):
            r = c.staff.post(
                "/api/clinical-options",
                json=dict(
                    patient=c.pid,
                    version=c.version,
                    draft=dict(
                        complaint="Synthetic pain",
                        followUp="Fictional return instruction",
                    ),
                ),
            )
            self.assertEqual(r.status_code, expected, r.text[:120])
            return r.json()

        with (
            patch.dict(
                os.environ, LOCAL_DEMO="1", AI_API_KEY="test", AI_APPROVED="yes"
            ),
            # A clean checkout has no private .env.ai. Provider calls are mocked.
            patch.object(dictation, "HOST", dictation.HOST or "api.example.com"),
            patch.object(dictation, "call") as send,
        ):
            analyze(403)
            c.op("ai-permission", dict(enabled=True, scope="voice-v1"), 409)
            c.op("ai-permission", dict(enabled=True, scope="chart-v1"))
            self.assertTrue(c.view()["aiAllowed"])
            c.op(
                "save",
                dict(
                    complaint="Fictional Test Patient 9000000000", allergies="Ibuprofen"
                ),
            )
            c.op("sign", dict(draft=c.view()["draft"]["id"], reviewed=True))
            c.view()

            def answer(name):
                return dict(name=name, reason="Example for review")

            output = dict(
                medicines=[answer("Ibuprofen"), answer("Example")],
                laboratory=[answer("Lab A")],
                imaging=[answer("Scan A")],
            )
            send.return_value = {
                "choices": [{"message": {"content": json.dumps(output)}}]
            }
            result = analyze()
            self.assertEqual(result["medicines"], [answer("Example")])
            self.assertEqual(result["visits"], 1)
            self.assertEqual(result["laboratory"], output["laboratory"])
            self.assertEqual(result["imaging"], output["imaging"])
            message = send.call_args.kwargs["json"]["messages"][1]["content"]
            self.assertIn("Synthetic pain", message)
            self.assertIn("Fictional return instruction", message)
            self.assertIn("Ibuprofen", message)
            for secret in (c.pid, "9000000000", "Test Patient", c.person["dob"]):
                self.assertNotIn(secret, message)
            self.assertIsNone(c.view()["draft"])
            analyze()
            with patch.dict(
                os.environ,
                LOCAL_DEMO="0",
                K_SERVICE="clinic",
                FIRESTORE_PROJECT="fictional",
                AI_CHART_REVIEW="yes",
            ):
                self.assertTrue(dictation.chart_enabled())
                self.assertEqual(analyze()["imaging"], output["imaging"])
            c.op("ai-permission", dict(enabled=False))
            self.assertFalse(c.view()["aiAllowed"])
            analyze(403)
            self.assertEqual(send.call_count, 3)
            c.login("Reception")
            analyze(403)
            c.op("ai-permission", dict(enabled=True, scope="chart-v1"), 403)
            with patch.dict(os.environ, K_SERVICE="real"):
                self.assertFalse(dictation.chart_enabled())

    def test_consultation_layout(self):
        c = self.c
        c.invite()
        c.op("save", dict(complaint="Example"))
        before = c.view()
        self.assertEqual(c.op("home")["consultationLayout"], "steps")
        setting = dict(layout="scroll", previous="steps")
        c.op("consultation-layout", setting, 403, portal=True)
        c.op("consultation-layout", dict(setting, layout="other"), 422)
        c.op("consultation-layout", setting)
        self.assertEqual(c.op("home")["consultationLayout"], "scroll")
        self.assertEqual(c.view()["draft"], before["draft"])
        self.assertEqual(c.version, before["version"])
        c.op("consultation-layout", dict(previous="steps", layout="steps"), 409)
        c.op("consultation-layout", dict(previous="scroll", layout="steps"))
        self.assertEqual(c.op("home")["consultationLayout"], "steps")
        c.login("Reception")
        c.op("consultation-layout", setting, 403)

    def test_clinic_metrics(self):
        c = self.c
        day = c.op("home")["today"]
        d = dict(start=day, end=day, kind="overview")
        c.op("kpis", dict(start=day, end=day), 422)
        c.invite()
        c.op("kpis", d, 403, portal=True)
        for invalid in [
            dict(start=c.date, end=c.date),
            dict(start=day, end="2000-01-01"),
            dict(start="2000-01-01", end=day),
        ]:
            c.op("kpis", dict(invalid, kind="flow"), 422)

        def command(action, key=""):
            r = c.staff.post(
                "/api/command",
                json=dict(
                    day=day,
                    action=action,
                    version=c.staff.get("/api/board").json()["version"],
                    request_id=str(uuid4()),
                    id=key,
                    name=c.person["name"],
                    phone=c.person["phone"],
                    priority=True,
                ),
            )
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()["record"]

        key = command("walkin")
        command("start", key)
        command("finish", key)
        result = c.op("kpis", d)
        self.assertEqual(result["totals"]["completed"], 1)
        self.assertEqual(result["totals"]["priority"], 1)
        self.assertEqual(result["totals"]["walkins"], 1)
        self.assertEqual(sum(result["hours"]), 1)
        self.assertNotIn(c.person["name"], json.dumps(result))
        self.assertNotIn(c.person["phone"], json.dumps(result))
        c.login("Reception")
        self.assertEqual(c.op("kpis", d)["totals"]["visits"], 1)

    def test_shared_progress(self):
        c = self.c
        c.invite()
        c.op(
            "catalogue-change",
            dict(
                kind="plans",
                revision=0,
                name="Sample plan",
                sessions=[dict(label="First", gap=0), dict(label="Review", gap=7)],
                lines=[
                    dict(name="One", price=30000),
                    dict(name="Two", price=20000, sitting=2),
                ],
            ),
        )
        plan = c.op("catalogue", version=-1)["plans"][0]
        plan["start"] = c.date
        draft = dict(complaint="Example", treatment=plan)
        key = c.op("save", draft)["course"]
        c.view()
        c.op("plan-quote", dict(expires=c.date))
        q = c.doc("Quote")
        self.assertEqual(c.view(True)["progress"], [])
        c.op("sign", dict(draft=c.view()["draft"]["id"], reviewed=True))
        self.assertEqual(len(c.view()["progress"]), 1)
        c.op("share-progress", dict(course=key, shared=True))
        c.view()
        first = dict(course=key, sitting=1, completed=True)
        c.op("sitting-status", first, 403, portal=True)
        c.op("sitting-status", first)
        self.assertEqual(c.view(True)["progress"][0]["completed"], 1)
        c.op(
            "book",
            dict(
                course=key,
                sitting=2,
                time="13:00",
                day=c.date,
                visit="Review",
                duration=30,
            ),
        )
        course = c.view(True)["progress"][0]
        self.assertEqual(course["next"], 2)
        appt = course["sessions"][1]["booking"]
        for action in ("move", "cancel"):
            r = c.staff.post(
                "/api/command",
                json=dict(
                    day=c.date,
                    action=action,
                    version=c.staff.get("/api/board").json()["version"],
                    request_id=str(uuid4()),
                    id=appt["id"],
                    time="14:00",
                    target=c.date,
                ),
            )
            self.assertEqual(r.status_code, 200, r.text)
            course = c.view(True)["progress"][0]
            self.assertEqual(course["sessions"][1]["booking"]["time"], "14:00")
        self.assertIsNone(course["next"])
        d = dict(id=q["id"], selected=[0], evidence="Example")
        c.op("accept", d)
        c.view()
        c.op("invoice", d)
        inv = c.doc("Invoice")
        c.op("pay", dict(id=inv["id"], method="Cash", amount=5000, confirmed=True))
        receipt = c.doc("Receipt")
        c.op("refund", dict(id=receipt["id"], amount=1000, reason="Example"))
        c.view()
        c.op("credit", dict(id=inv["id"], amount=2000, reason="Example"))
        course = c.view(True)["progress"][0]
        self.assertEqual(
            (course["paid"], course["due"], course["remaining"]), (4000, 24000, 44000)
        )
        self.assertEqual(course, c.view()["progress"][0])
        day = c.op("home")["today"]
        for kind in ("flow", "clinical", "appointments"):
            report = c.op("kpis", dict(start=day, end=day, kind=kind))
            self.assertEqual(report["totals"]["net"], 0)
        finance = c.op("kpis", dict(start=day, end=day, kind="finance"))
        self.assertEqual(sum(finance["hours"]), 4000)
        self.assertFalse(finance["activity"])
        stats = c.op("kpis", dict(start=day, end=day, kind="overview"))
        self.assertEqual(stats["totals"]["net"], 4000)
        self.assertEqual(stats["totals"]["netBilled"], 28000)
        self.assertEqual(stats["activity"]["sittings"], 1)
        self.assertEqual(stats["activity"]["signedPlans"], 1)
        c.op("sitting-status", dict(first, completed=False))
        self.assertEqual(c.view(True)["progress"][0]["completed"], 0)
        other = c.op("save", draft)["course"]
        self.assertNotEqual(key, other)
        c.view()
        c.op("track-plan")
        self.assertEqual(c.view()["progress"][0]["paid"], 0)
        c.op("share-progress", dict(course=key, shared=False))
        self.assertEqual(c.view(True)["progress"], [])
        c.login("Reception")
        self.assertNotIn("progress", c.view())
        c.op("sitting-status", first, 403)

    def test_treatment_plan(self):
        c = self.c
        c.op("catalogue-change", dict(kind="medicines", revision=0, name="Example"))
        c.op(
            "catalogue-change",
            dict(kind="procedures", revision=1, name="Filling", price=200000),
        )

        def catalog():
            return c.op("catalogue", version=-1)

        cat = catalog()
        med = cat["medicines"][0]
        proc = cat["procedures"][0]
        line = dict(id=proc["id"], price=200000, qty=1, included=False, sitting=2)
        data = dict(
            kind="plans",
            revision=2,
            name="Example care",
            sessions=[dict(label="First", gap=0), dict(label="Review", gap=7)],
            tests=["Lab", "Scan"],
            rx=[
                dict(
                    id=med["id"],
                    dose="Custom",
                    route="Oral",
                    quantity="1",
                    timing="Example",
                    duration="Example",
                    directions="test",
                )
            ],
            lines=[line, dict(name="Preparation", price=50000)],
        )
        c.op("catalogue-change", data)
        c.op("catalogue-change", data, 409)
        copy = catalog()["plans"][0]
        copy.update(start="2026-12-28", insertedTests=["Scan"])
        copy["lines"][0].update(price=123450, included=True, site=16, discount=100)
        copy["lines"].append(dict(name="Patient only", price=4400, qty=2))
        draft = dict(
            complaint="Synthetic",
            tests=["Scan"],
            rx=[dict(**data["rx"][0], fromTemplate=True)],
            treatment=copy,
        )
        c.op("save", draft)
        stored = c.view()["draft"]
        self.assertEqual(stored["treatment"]["total"], 182150)
        self.assertEqual(stored["treatment"]["sessions"][1]["target"], "2027-01-04")
        self.assertTrue(stored["rx"][0]["fromTemplate"])
        self.assertEqual(len(catalog()["plans"][0]["lines"]), 2)
        self.assertFalse(catalog()["plans"][0]["lines"][0]["included"])
        self.assertEqual(catalog()["procedures"][0]["price"], 200000)
        c.op(
            "catalogue-change",
            {**data, "name": "New name", "revision": 3, "replace": copy["id"]},
        )
        c.op("save", draft)
        c.view()
        c.op("plan-quote", dict(expires=c.date))
        q = c.doc("Quote")
        self.assertEqual(q["content"]["total"], 182150)
        c.op("plan-quote", dict(expires=c.date), 409)
        c.op("sign", dict(draft=c.view()["draft"]["id"], reviewed=True, manual=True))
        self.assertEqual(c.doc("Visit")["content"]["treatment"]["name"], "Example care")
        self.assertEqual(c.view()["lastTreatment"]["total"], 182150)
        c.op("save", draft, 409)
        c.login("Reception")
        self.assertNotIn("lastTreatment", c.view())
        c.op("plan-quote", dict(expires=c.date), 403)
        c.op("catalogue-change", data, 403)
