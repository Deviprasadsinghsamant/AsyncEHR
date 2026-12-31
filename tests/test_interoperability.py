"""Critical, isolated partner paths using fictional data."""

import json
import unittest

from fastapi.testclient import TestClient

from backend.admin.owner import bootstrap
from tests import test_expansion as exp
from tests import test_operations as ops
from tests import test_outpatient as opd


class Access:
    def directory(self, kind):
        bootstrap(self.store.root, "9000000099", "Test owner", opd.fx.PASS)
        self.owner = TestClient(opd.fx.main.app, headers=opd.fx.H)
        response = self.owner.post(
            "/api/admin/login", json={"phone": "9000000099", "password": opd.fx.PASS}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.setup = {
            "clinic": opd.CODE,
            "facility": self.site,
            "partner": "REMOTE",
            "evidence": "PARTNER-01",
        }
        d = dict(
            self.setup,
            action="partners-add",
            revision=0,
            kind=kind,
            local="HERE",
            confirmed=True,
            name="Fictional partner",
        )
        self.assertEqual(self.b.post("/api/admin", json=d).status_code, 401)
        response = self.owner.post("/api/admin", json=d)
        self.assertEqual(response.status_code, 200, response.text)
        self.link = {
            "subject": "Alias-001",
            "partner": "REMOTE",
            "expires": "2099-12-31",
            "authority": "PERMISSION-1",
        }

    def pause(self):
        r = self.owner.post(
            "/api/admin",
            json=dict(self.setup, action="partners-status", active=False, revision=1),
        )
        self.assertEqual(r.status_code, 200, r.text)


class Lab(Access, unittest.TestCase):
    login = ops.Operations.login
    post = ops.Operations.post
    command = ops.Operations.command
    board = ops.Operations.board
    setUp = ops.Operations.setUp
    api = ops.Operations.api
    order = ops.Operations.order

    def test_exchange(self):
        self.directory("Lab")
        ident = self.order(
            ["Example"], [{"name": "Example", "destination": "External"}]
        )[0]

        def read(client=None):
            return self.api(client or self.b, "order", read=True, id=ident)

        def change(action, status=200, client=None, **d):
            return self.api(
                client or self.b,
                action,
                status,
                id=ident,
                revision=read()["revision"],
                **d,
            )

        patient = {"patient": self.pid, "identity": self.pid[-6:].upper()}
        change(
            "partner-prepare",
            409,
            **self.link,
            patient=self.pid,
            identity="WRONG",
            expected=self.day,
        )
        change("partner-prepare", **patient, **self.link, expected=self.day)
        change("partner-send", 403, client=self.verify, **patient)
        change("partner-send", **patient)
        order = read()["dispatch"]
        change("partner-renew", 422, **patient, authority="NEW-1", expires=self.day)
        self.assertNotIn(self.pid, json.dumps(order))
        self.assertNotIn("dispatch", read(self.verify))
        change("partner-outage", reason="Transport interrupted")
        change("partner-send", **patient)
        self.assertEqual(order, read()["dispatch"])
        head = {
            "from": "REMOTE",
            "to": "HERE",
            "subject": "Alias-001",
            "order": order["id"],
        }

        def reply(msg, status=200):
            return change("partner-receive", status, **patient, payload=json.dumps(msg))

        ack = dict(head, schema="lab-ack.v1", id="ACK-1")
        reply(dict(ack, subject="WRONG"), 409)
        result = dict(
            head,
            schema="lab-result.v1",
            id="RESULT-1",
            version=1,
            replaces="",
            reason="",
            test="Example",
            accession="A-1",
            performed=order["ordered"],
            author="Partner",
            urgent=False,
            narrative="Example",
            observations=[],
        )
        reply(result, 409)
        reply(ack)
        self.assertTrue(reply(ack)["duplicate"])
        reply(result)
        reply(dict(result, narrative="Conflicting"), 409)
        self.assertTrue(reply(result)["duplicate"])
        change("verify", 403)
        change("verify", client=self.verify)
        first = read()
        self.assertEqual(first["review"], "Pending")
        self.assertFalse(first["released"])
        self.assertEqual(
            first["reports"][0]["content"]["externalReference"], "RESULT-1"
        )
        correction = dict(
            result,
            id="RESULT-2",
            version=2,
            replaces="WRONG",
            reason="Partner correction",
            narrative="Amended",
        )
        reply(correction, 409)
        reply(dict(correction, replaces="RESULT-1"))
        change("verify", client=self.verify)
        self.assertEqual(read()["reports"][0]["status"], "Superseded")
        self.assertEqual(len(read()["reports"]), 2)
        report = self.api(self.finance, "reconciliation", read=True, day=self.day)
        self.assertEqual(report["items"][0]["state"], "External")
        self.assertFalse(report["items"][0]["issue"])
        self.pause()
        reply(ack, 403)


class Facility(Access, unittest.TestCase):
    login = exp.Expansion.login
    post = exp.Expansion.post
    board = exp.Expansion.board
    send = exp.Expansion.send
    read = exp.Expansion.read
    request = exp.Expansion.request
    detail = exp.Expansion.detail
    identity = exp.Expansion.identity
    admit = exp.Expansion.admit
    beds = exp.Expansion.beds
    bed = exp.Expansion.bed
    api = exp.Expansion.api
    setUp = exp.Expansion.setUp
    act = exp.Expansion.act

    def test_summary(self):
        self.directory("Facility")

        def step(a, row=None, status=200, **d):
            return self.act(self.b, "exchange", a, row, status, **d)

        def detail(row):
            return self.act(self.b, "exchange", "detail", row, read=True)["item"]

        common = {**self.link, **self.match}
        new = step("create", **common)
        outgoing = step("export", new, summary="Fictional summary", **self.match)
        packet = detail(outgoing)["packet"]
        self.assertNotIn(self.pid, json.dumps(packet))
        paused = step("outage", outgoing, reason="Partner offline")
        self.assertNotIn("packet", detail(paused))
        outgoing = step("retry", paused, **self.match)
        self.assertEqual(detail(outgoing)["packet"], packet)
        base = {"from": "REMOTE", "to": "HERE", "subject": "Alias-001"}
        ack = dict(
            base, schema="summary-ack.v2", reference=packet["id"], id="RECEIVED-1"
        )
        closed = step("ack", outgoing, payload=json.dumps(ack))
        updated = step(
            "amend", closed, summary="Revision", reason="Correction", **self.match
        )
        self.assertEqual(detail(updated)["packet"]["replaces"], packet["id"])
        incoming = step("create", **common)
        msg = dict(packet, **base)

        def receive(row, m, status=200):
            return step("import", row, status, payload=json.dumps(m), **self.match)

        receive(incoming, dict(msg, subject="FAIL"), 409)
        staged = receive(incoming, msg)
        self.assertNotIn("document", detail(staged))
        filed = step("file", staged, review="Reviewed", **self.match)
        self.assertEqual(detail(filed)["packet"]["reference"], packet["id"])
        receive(filed, msg, 409)
        amendment = dict(detail(updated)["packet"], **base)
        corrected = step(
            "file", receive(filed, amendment), review="Reviewed amendment", **self.match
        )
        self.assertEqual(detail(corrected)["sequence"], 2)
        self.pause()
        self.assertNotIn("packet", detail(corrected))
        step("revoke", corrected, reason="End exchange")
