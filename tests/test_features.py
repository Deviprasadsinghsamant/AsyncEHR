"""Product policies are additive checks. No access to real tenants."""

import unittest
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from backend.features import policy
from backend.infrastructure.tenants import default_id
from backend.scheduling.queue import today
from tests import test_records as fx


class Features(unittest.TestCase):
    def setUp(self):
        self.case = fx.RecordTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.root = fx.main.store
        self.owner = self.login("9000000077")
        self.code = default_id()

    def login(self, number):
        bootstrap(self.root, number, "Owner " + number[-2:], fx.PASS)
        client = TestClient(fx.main.app, headers=fx.H)
        response = client.post(
            "/api/admin/login", json=dict(phone=number, password=fx.PASS)
        )
        self.assertEqual(response.status_code, 200, response.text)
        return client

    def call(self, action, status=200, user=None, **d):
        res = (user or self.owner).post(
            "/api/admin", json=dict(action=action, clinic=self.code, **d)
        )
        self.assertEqual(res.status_code, status, res.text)
        return res.json()

    def proposal(self, config, rev=0, **extra):
        d = dict(config=config, revision=rev, **extra)
        result = self.call("features-preview", **d)
        return dict(
            d,
            preview=result["preview"],
            request_id=str(uuid4()),
            reason="Fixture",
            reference="Pilot",
            confirm=self.code,
        )

    def test_isolation_and_replay(self):
        self.call("features", 401, user=self.case.staff)
        before = self.call("features")
        self.assertEqual(before["config"]["plan"], "legacy@1")
        created = self.call("create", name="Isolated clinic")["selected"]
        self.code = created
        original = self.call("features")
        self.assertEqual(original["config"]["plan"], "clinic@1")
        cfg = policy.empty("multispecialty@1")
        cfg["limits"]["doctors"] = 0
        cmd = self.proposal(cfg)
        result = self.call("features-apply", **cmd)
        self.assertEqual(self.call("features-apply", **cmd), result)
        self.call("features-apply", 409, **dict(cmd, request_id=str(uuid4())))
        self.call("features-apply", 409, **dict(cmd, reason="Altered"))
        self.call("invite", 403, phone="9000000033", name="A clinician", role="Doctor")
        event = self.call("features-history")["entries"][0]
        self.assertEqual(event["before"], original["config"])
        self.assertEqual(event["after"], cfg)
        self.call("update", name="Renamed", state="active", revision=1)
        self.assertEqual(self.call("features")["config"], cfg)
        self.code = default_id()
        self.assertEqual(self.call("features")["revision"], 0)

    def test_preview_and_schedule(self):
        cfg = policy.empty("clinic@1")
        cfg["overrides"] = {"diagnostics.lab": {"mode": "allow"}}
        self.call("features-apply", 409, **self.proposal(cfg))
        cfg["overrides"] = {"unknown": {"mode": "allow"}}
        self.call("features-preview", 422, config=cfg, revision=0)
        cfg["overrides"] = {}
        cfg["facilities"] = {"outside": ["patient.booking"]}
        self.call("features-preview", 422, config=cfg, revision=0)
        cfg["facilities"] = {}
        now = today()
        cfg["overrides"] = {
            "ai.dictation": {
                "mode": "allow",
                "until": policy.iso(now + timedelta(days=2)),
            }
        }
        start = policy.iso(now + timedelta(days=1))
        cmd = self.proposal(cfg, starts=start)
        self.call("features-apply", 409, **dict(cmd, confirm="wrong"))
        self.call("features-apply", **cmd)
        live = self.root.run(lambda get, put: get("live"))
        self.assertEqual(policy.current(live, now)["plan"], "legacy@1")
        self.assertTrue(policy.enabled(live, "ai.dictation", now + timedelta(hours=25)))
        self.assertFalse(policy.enabled(live, "ai.dictation", now + timedelta(days=2)))
        self.assertFalse(
            policy.enabled(live, "queue.display", now + timedelta(hours=25))
        )

    def test_dual_control(self):
        cfg = policy.empty()
        cfg["freeze"] = True
        cmd = self.proposal(cfg)
        self.assertTrue(self.call("features-apply", **cmd)["awaiting"])
        self.assertFalse(self.call("features")["config"]["freeze"])
        review = dict(cmd, approve=True, request_id=str(uuid4()))
        self.call("features-apply", 403, **review)
        self.call("features-apply", user=self.login("9000000066"), **review)
        self.assertTrue(self.call("features")["config"]["freeze"])
        event = self.call("features-history")["entries"][0]
        self.assertNotEqual(event["reviewer"], event["actor"])

    def test_downgrade_preserves_portal(self):
        c = self.case
        c.invite()
        day = {"day": c.date}
        opening = dict(
            day,
            time="10:00",
            end="11:30",
            dentist="Test Dentist",
            duration=30,
            revision=0,
        )
        c.op("publish", opening)
        c.op("reserve", opening, portal=True)
        cfg = policy.empty("clinic@1")
        cfg["overrides"] = {"patient.booking": dict(mode="deny")}
        self.call("features-apply", **self.proposal(cfg))
        c.op("availability", day, 403, True)
        c.op("reserve", opening, 403, True)
        c.op("kpis", {}, 403)
        self.assertTrue(c.view(True)["appointments"])

    def test_ai_limit_and_idempotency(self):
        import os
        from unittest.mock import patch

        from backend.clinical import dictation

        c = self.case
        cfg = policy.empty()
        cfg["limits"]["aiMonthly"] = 1
        self.call("features-apply", **self.proposal(cfg))
        headers = {
            "X-Chart": c.pid,
            "Content-Type": "audio/webm",
            "X-Request-ID": str(uuid4()),
        }
        with (
            patch.dict(os.environ, AI_API_KEY="fixture-only", AI_APPROVED="yes"),
            patch.object(
                dictation, "analyse", return_value={"complaint": "Example"}
            ) as send,
        ):
            c.op("ai-permission", dict(enabled=True, scope=dictation.scope()))

            def call():
                return c.staff.post(
                    "/api/dictation", content=b"0" * 100, headers=headers
                ).status_code

            self.assertEqual(call(), 200)
            self.assertEqual(call(), 409)
            headers["X-Request-ID"] = str(uuid4())
            self.assertEqual(call(), 429)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(self.call("features")["usage"]["aiMonthly"], 1)
            cfg["overrides"] = {"ai.dictation": {"mode": "deny"}}
            self.call("features-apply", **self.proposal(cfg, 1))
            self.assertEqual(call(), 403)
            self.assertEqual(send.call_count, 1)

    def test_registry(self):
        self.assertEqual(policy.PACKAGES["legacy@1"], set(policy.REGISTRY))

        def visit(k, parents):
            self.assertNotIn(k, parents)
            for dep in policy.REGISTRY[k]["requires"]:
                visit(dep, parents + [k])

        for k in policy.REGISTRY:
            visit(k, [])
        for plan, keys in policy.PACKAGES.items():
            for k in keys:
                self.assertTrue(set(policy.REGISTRY[k]["requires"]) <= keys, plan)

    def test_branch_and_fail_closed(self):
        config = policy.empty("hospital@1")
        config["facilities"] = {"branch": ["diagnostics.order"]}
        live = dict(managedFeatures=True, entitlements=dict(current=config))
        self.assertFalse(policy.enabled(live, "diagnostics.lab", today(), "branch"))
        self.assertTrue(policy.enabled(live, "diagnostics.lab", today(), "main"))
        self.assertFalse(policy.enabled(live, "unknown", today()))
        self.assertFalse(
            policy.enabled({"managedFeatures": True}, "ai.dictation", today())
        )


class ClinicalChanges(unittest.TestCase):
    def fixture(self, cls, name):
        c = cls(name)
        self.addCleanup(c.doCleanups)
        c.setUp()
        return c

    def change(self, c, config):
        from backend.clinical.records import Batch
        from backend.features.management import control
        from tests.test_outpatient import CODE

        def apply(get, put):
            tx = Batch(get)
            actor = dict(id="fixture-owner")
            data = dict(
                clinic=CODE, action="features-preview", revision=0, config=config
            )
            proposal = control(tx, actor, data, today(), True)
            data.update(
                action="features-apply",
                request_id=str(uuid4()),
                preview=proposal["preview"],
                reference="test",
                confirm=CODE,
                reason="Fixture",
            )
            control(tx, actor, data, today(), True)
            tx.flush(put)

        fx.main.store.run(apply)

    def test_revoke_screen_and_deny_repair(self):
        from tests.test_display import DisplayTests
        from tests.test_outpatient import BASE

        c = self.fixture(DisplayTests, "test_economical_queue")
        c.post(c.a, "v2/display-pairings", **c.challenge())
        self.assertTrue(c.screen.post(BASE + "v2/display-claims").json()["paired"])
        self.assertEqual(c.screen.get(c.route).status_code, 200)
        cfg = policy.empty()
        cfg["facilities"] = {c.facility: ["queue.display"]}
        self.change(c, cfg)
        self.assertIn(c.screen.get(c.route).status_code, (401, 403))
        c.post(c.a, "v2/display-pairings", 403, **c.challenge())

    def test_stop_admissions_continue_current_stay(self):
        from tests.test_wards import Wards

        c = self.fixture(Wards, "test_shift_transfer_ledger")
        stay = c.admit(4)
        self.change(c, policy.empty("multispecialty@1"))
        self.assertFalse(c.read(c.b, "home")["capabilities"]["ward.admit"])
        self.assertEqual(c.detail(stay)["status"], "Admitted")
        c.send(
            c.desk,
            "request",
            status=403,
            source="Direct",
            new=True,
            name="New patient",
            phone="9000000099",
        )
