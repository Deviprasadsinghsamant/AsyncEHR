"""Critical Phase 1 directory integration checks on temporary SQLite only."""

import json
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from backend.auth.staff import provision
from backend.facilities.bootstrap import dry_run
from backend.infrastructure.storage import LocalStore
from backend.infrastructure.tenants import scope
from tests import test_records as fx

PATH = "/api/v2/directory"


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        self.root = fx.main.store = LocalStore(
            fx.workspace.name + "/" + uuid4().hex + ".sqlite3"
        )
        self.admin = self.staff("9000000001", "Facility admin")
        self.doctor = self.staff("9000000002", "Doctor")
        self.dentist = self.staff("9000000003", "Dentist")
        self.desk = self.staff("9000000004", "Reception")
        bootstrap(self.root, "9000000005", "Owner", fx.PASS)
        self.owner = TestClient(fx.main.app, headers=fx.H)
        self.assertEqual(
            self.owner.post(
                "/api/admin/login", json={"phone": "9000000005", "password": fx.PASS}
            ).status_code,
            200,
        )
        preview = self.get()
        self.site = preview["primary"]
        req = {
            "request_id": str(uuid4()),
            "action": "initialize",
            "revision": 0,
            "preview": preview["preview"],
        }
        self.assertEqual(self.desk.post(PATH, json=req).status_code, 403)
        self.assertEqual(self.admin.post(PATH, json=req).status_code, 200)
        self.assertEqual(self.admin.post(PATH, json=req).json()["revision"], 1)

    def staff(self, phone, role):
        provision(self.root, phone, "Test " + role, role, fx.PASS)
        client = TestClient(fx.main.app, headers=fx.H)
        self.assertEqual(
            client.post(
                "/api/login", json={"phone": phone, "password": fx.PASS}
            ).status_code,
            200,
        )
        return client

    def get(self):
        return self.admin.get(PATH).json()

    def pick(self, kind, **fields):
        return next(
            row
            for row in self.get()["items"]
            if row["kind"] == kind and all(row[k] == v for k, v in fields.items())
        )

    def save(self, kind, expected=200, **fields):
        cmd = {
            "action": "save",
            "request_id": str(uuid4()),
            "revision": self.get()["revision"],
            "item": dict(kind=kind, **fields),
        }
        response = self.admin.post(PATH, json=cmd)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json().get("id")

    def test_two_doctors_scheduling_and_legacy_isolation(self):
        self.assertEqual(self.owner.get(PATH).status_code, 401)
        # A manager works the desk. A doctor needs several-doctor queues first.
        for client, status in ((self.admin, 200), (self.doctor, 403)):
            self.assertEqual(client.get("/api/board").status_code, status)
            self.assertEqual(
                client.post(
                    "/api/care", json={"action": "home", "request_id": str(uuid4())}
                ).status_code,
                status,
            )
        self.assertEqual(self.dentist.get("/api/board").status_code, 200)
        self.assertEqual(self.desk.get("/api/board").status_code, 200)
        dept = self.save("department", name="OPD", facility=self.site)
        spec = self.pick("specialty", name="General medicine")["id"]
        svc = self.save(
            "service",
            name="Examination",
            department=dept,
            specialty=spec,
            facility=self.site,
            fee=25000,
        )
        room = self.save("room", name="Room 2", facility=self.site)
        self.save("room", 409, name="room 2", facility=self.site)
        doctor = self.pick("practitioner", role="Doctor")
        args = {
            "service": svc,
            "room": room,
            "practitioner": doctor["id"],
            "facility": self.site,
            "start": self.get()["today"],
            "opens": "09:00",
            "closes": "17:00",
            "weekdays": [0, 1, 2, 3, 4, 5],
        }
        self.save(
            "assignment",
            409,
            **dict(args, room=self.pick("room", name="Chair 1")["id"]),
        )
        self.save(
            "assignment",
            409,
            **dict(args, practitioner=self.pick("practitioner", role="Dentist")["id"]),
        )
        uid = self.save("assignment", **args)
        own = self.doctor.get(PATH)
        self.assertIn(uid, own.text)
        self.assertNotIn("Chair 1", own.text)
        self.assertNotIn("900000000", own.text)
        self.save("room", 409, name="Room 2", facility=self.site, id=room, active=False)
        self.save(
            "assignment",
            id=uid,
            leaveFrom=args["start"],
            leaveThrough=args["start"],
            **args,
        )
        self.assertEqual(self.pick("assignment", id=uid)["state"], "On leave")
        self.save("assignment", id=uid, active=False, **args)
        self.assertEqual(self.pick("assignment", id=uid)["state"], "Inactive")
        self.save("assignment", id=uid, **args)
        self.assertEqual(self.pick("assignment", id=uid)["state"], "Active")
        self.assertIsNone(self.root.run(lambda get, put: get("live")))

    def test_site_access_revocation_and_scope(self):
        site2 = self.save("facility", name="Satellite")
        dept = self.pick("department")["id"]
        self.save(
            "service",
            422,
            facility=site2,
            name="Blocked",
            department=dept,
            specialty=self.pick("specialty")["id"],
        )
        team = self.owner.post("/api/admin", json={"action": "list"}).json()["team"]
        member = next(m for m in team if m["role"] == "Reception")
        grant = {
            "action": "directory-access",
            "id": member["id"],
            "phone": member["phone"],
            "directoryScope": site2,
        }
        self.assertEqual(self.owner.post("/api/admin", json=grant).status_code, 200)
        self.assertNotIn("Chair 1", self.desk.get(PATH).text)
        cmd = {
            "action": "save",
            "request_id": str(uuid4()),
            "revision": self.get()["revision"],
            "item": {"kind": "room", "facility": self.site, "name": "Invalid"},
        }
        self.assertEqual(self.desk.post(PATH, json=cmd).status_code, 403)
        cmd["item"]["facility"] = site2
        self.assertEqual(self.desk.post(PATH, json=cmd).status_code, 200)
        self.assertEqual(
            self.owner.post(
                "/api/admin", json=dict(grant, directoryScope="", previous=site2)
            ).status_code,
            200,
        )
        self.assertEqual(self.desk.post(PATH, json=cmd).status_code, 403)
        other = "org-123456abcdef"
        provision(
            scope(self.root, other), "9000000001", "Admin", "Facility admin", fx.PASS
        )
        base = "/c/" + other
        self.assertEqual(self.admin.get(base + PATH).status_code, 401)
        self.admin.post(
            base + "/api/login", json={"phone": "9000000001", "password": fx.PASS}
        )
        self.assertNotIn("Satellite", self.admin.get(base + PATH).text)
        self.assertEqual(self.admin.get(base + "/desk/settings").status_code, 200)
        self.assertEqual(
            self.admin.post(PATH, json=dict(cmd, request_id=str(uuid4()))).status_code,
            409,
        )
        invite = {"name": "New physician", "phone": "9000000077"}
        self.assertEqual(self.desk.post(PATH + "/invite", json=invite).status_code, 403)
        self.assertIn("invite", self.admin.post(PATH + "/invite", json=invite).json())
        self.assertEqual(
            self.admin.post(PATH + "/invite", json=invite).status_code, 409
        )
        self.assertNotIn("9000000077", self.admin.get(PATH).text)
        pause = {
            "action": "pause-directory",
            "directoryRevision": self.get()["revision"],
        }
        owner = self.owner.post("/api/admin", json=pause).json()
        self.assertTrue(owner["directoryPaused"])
        self.assertEqual(self.admin.get(PATH).status_code, 403)
        self.assertEqual(self.dentist.get("/api/board").status_code, 200)
        self.owner.post(
            "/api/admin",
            json={
                "action": "resume-directory",
                "directoryRevision": owner["directoryRevision"],
            },
        )
        self.assertEqual(self.admin.get(PATH).status_code, 200)


class PreviewTests(unittest.TestCase):
    def test_preview(self):
        fixture = json.loads(
            (Path(__file__).parent / "fixtures/directory.json").read_text()
        )
        result = dry_run(fixture)
        self.assertEqual(result, dry_run(fixture))
        self.assertEqual(result["unresolvedLabelIndexes"], [1, 2])
        self.assertEqual(list(result["uniqueLabelMatches"]), ["0"])
        self.assertNotIn("Example", json.dumps(result))
