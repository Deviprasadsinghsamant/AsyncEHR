"""Owner-only operational records remain separate from clinical care."""

import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from backend.scheduling.queue import today
from tests import test_records as fx


class Business(unittest.TestCase):
    def test_isolation_and_receipts(self):
        case = fx.RecordTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        bootstrap(fx.main.store, "9000000077", "Owner", fx.PASS)
        owner = TestClient(fx.main.app, headers=fx.H)
        self.assertEqual(
            owner.post(
                "/api/admin/login", json={"phone": "9000000077", "password": fx.PASS}
            ).status_code,
            200,
        )
        code = owner.post(
            "/api/admin", json={"action": "create", "name": "Fictional clinic"}
        ).json()["selected"]
        base = {"clinic": code, "month": str(today().date())[:7]}

        def command(action, status=200, **fields):
            r = owner.post(
                "/api/admin", json={**base, "action": "ops-" + action, **fields}
            )
            self.assertEqual(r.status_code, status, r.text)
            return r.json()

        self.assertEqual(
            case.staff.post(
                "/api/admin", json={**base, "action": "ops-read"}
            ).status_code,
            401,
        )
        command("read", 404, clinic="org-" + 12 * "f")
        self.assertEqual(command("read")["revision"], 0)

        def write(action, v, status=200, **data):
            return command(
                action,
                status,
                revision=v,
                request_id=uuid4().hex,
                data={"reference": "ABC-001", **data},
            )

        write("check", 0, step=command("read")["steps"][0], complete=True)
        write("open", 0, 409, category="Billing", severity="High")
        write("open", 1, category="Billing", severity="High")
        ticket = next(iter(command("read")["open"]))
        write("resolve", 2, id=ticket)
        args = {
            "revision": 3,
            "data": {"amount": 9900, "reference": "SUB-01", "due": str(today().date())},
            "request_id": uuid4().hex,
        }
        command("issue", **args)
        command("issue", **args)
        target = command("read")["invoice"]["id"]
        write("payment", 4, 422, id=target, amount=990)
        write("payment", 4, id=target, amount=9900)
        write("reverse", 5, id=target)
        write("payment", 6, 409, id=target, amount=9900)
        self.assertIsNone(command("read", clinic="asyncbros")["invoice"])
        self.assertEqual(command("read")["invoice"]["status"], "Outstanding")
