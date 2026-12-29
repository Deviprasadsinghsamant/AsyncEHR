"""Exercise real setup and revocation logic on isolated, fictional storage."""

import os
import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from backend.auth.staff import staff_key
from backend.facilities.directory import DIRECTORY_KEY
from backend.infrastructure.tenants import clinic
from backend.wards import rollout
from tests import test_outpatient as opd


class Rollout(unittest.TestCase):
    login = opd.Outpatient.login
    board = opd.Outpatient.board
    post = opd.Outpatient.post
    setUp = opd.Outpatient.setUp

    def test_boundary(self):
        token = clinic.set("org-000000000005")
        try:
            with patch.dict(
                os.environ,
                {
                    "K_SERVICE": "test",
                    "FIRESTORE_PROJECT": "demo-local",
                    "FIRESTORE_EMULATOR_HOST": "",
                    "HOSPITAL_TENANTS": "org-000000000006",
                },
            ):
                self.assertFalse(rollout.enabled(False))
                os.environ["HOSPITAL_TENANTS"] = clinic.get()
                self.assertTrue(rollout.enabled(False))
                self.assertFalse(rollout.enabled(True))
                os.environ["FIRESTORE_EMULATOR_HOST"] = "127.0.0.1:1"
                self.assertFalse(rollout.enabled(False))
        finally:
            clinic.reset(token)
        self.post(
            self.a,
            "v2/hospital/setup",
            404,
            action="status",
            data={},
            request_id=str(uuid4()),
        )

    def test_transition_and_stale_client(self):
        route = opd.BASE + "v2/directory/transition?start=" + self.day
        self.assertEqual(self.desk.get(route).status_code, 403)
        self.assertEqual(self.a.get(route + "&days=32").status_code, 422)
        report = self.a.get(route).json()
        self.assertEqual(len(report["days"]), 7)
        self.assertNotIn("phone", str(report))
        with patch.object(opd.fx.main, "CLOUD", True):
            self.assertEqual(
                self.a.post(opd.BASE + "v2/operations/read", json={}).status_code, 426
            )
            self.assertEqual(
                self.a.post(
                    opd.BASE + "v2/operations/read",
                    json={},
                    headers={"X-Clinic-Protocol": "2"},
                ).status_code,
                422,
            )

    def test_service_lifecycle(self):
        def reset(get, put):
            plan = get(DIRECTORY_KEY)
            plan.pop("wardPilot")
            team = get("org-staff")
            doctor = team["9000000088"]
            user = get(staff_key("9000000088"))
            user["registration"] = doctor["registration"] = "Fictional"
            put(staff_key("9000000088"), user)
            put("org-staff", team)
            put(DIRECTORY_KEY, plan)
            put(rollout.SERVICES, {})
            put(rollout.KEY, {})
            return plan, doctor["id"], team["9000000000"]["id"]

        plan, did, aid = self.store.run(reset)

        def api(c, endpoint, a, expected=200, **data):
            return self.post(
                c,
                "v2/" + endpoint,
                expected,
                action=a,
                request_id=str(uuid4()),
                data=data,
            )

        def setup(a, expected=200, c=None, **d):
            result = api(
                c or self.a,
                "hospital/setup",
                a,
                expected,
                facility=plan["primary"],
                version=plan["revision"],
                **d,
            )
            if expected == 200:
                plan["revision"] = result["version"]
            return result

        evidence = dict(
            clinical=did,
            operations=aid,
            training="Rehearsal",
            recovery="Restore",
            evidence="Review",
        )
        with (
            patch.object(rollout, "boundary"),
            patch.object(opd.fx.main, "DEMO", False),
        ):
            setup("status", 403, c=self.desk)
            setup("release", 409, module="specialty", **evidence)
            setup("release", module="wards", **evidence)
            self.assertTrue(api(self.a, "wards/read", "home")["paused"])
            api(self.desk, "wards/read", "home", 403)
            setup("release", module="specialty", **evidence)
            api(self.b, "hospital/read", "home", 403)
            until = str(opd.today().date() + timedelta(days=1))
            setup(
                "access",
                module="specialty",
                member=did,
                through=until,
                specialties=["ENT"],
            )
            screen = api(self.b, "hospital/read", "list", module="specialty")
            self.assertEqual(list(screen["packs"]), ["ENT"])
            self.assertFalse(screen["canCreate"])
            m = api(self.a, "hospital/read", "home")["modules"]["specialty"]
            api(
                self.a,
                "hospital",
                "configure",
                module="specialty",
                active=True,
                version=m["revision"],
                training="Reviewed",
                recovery="Ready",
            )
            self.assertTrue(
                api(self.b, "hospital/read", "list", module="specialty")["canCreate"]
            )
            api(
                self.b,
                "hospital",
                "create",
                403,
                module="specialty",
                specialty="Mental health",
            )
            setup("access", module="specialty", member=did, through="")
            api(self.b, "hospital/read", "list", 403, module="specialty")
