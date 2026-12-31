"""Phase 8 critical journeys on a temporary SQLite database."""

import json
import unittest
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from backend.clinical.service import visible
from tests import test_inpatient_continuity as phase7
from tests import test_outpatient as opd


class Expansion(unittest.TestCase):
    login = phase7.Continuity.login
    post = phase7.Continuity.post
    board = phase7.Continuity.board
    send = phase7.Continuity.send
    read = phase7.Continuity.read
    request = phase7.Continuity.request
    detail = phase7.Continuity.detail
    identity = phase7.Continuity.identity
    admit = phase7.Continuity.admit
    beds = phase7.Continuity.beds
    bed = phase7.Continuity.bed
    api = phase7.Continuity.api
    setUp = phase7.Continuity.setUp

    def act(self, c, m, a, row=None, expected=200, read=False, key=None, **d):
        if row:
            d.update(id=row["id"], version=row["version"])
        return self.post(
            c,
            "v2/hospital" + ("/read" if read else ""),
            expected,
            request_id=key or str(uuid4()),
            action=a,
            data=dict(module=m, **d),
        )

    def test_emergency_theatre_and_recovery(self):
        def ed(c, a, *args, **d):
            return self.act(c, "emergency", a, *args, **d)

        with patch.object(opd.fx.main, "DEMO", False):
            ed(self.b, "home", read=True, expected=404)
        self.assertEqual(ed(self.desk, "list", read=True)["entries"]["items"], [])
        initial = len(self.board(self.desk)["active"])
        x = ed(self.desk, "create", arrival="Example")
        self.assertEqual(len(self.board(self.desk)["active"]), initial)
        due = (self.now + timedelta(hours=1)).isoformat()
        temporary = ed(self.desk, "create", arrival="Second example")
        temporary = ed(
            self.n,
            "triage",
            temporary,
            triage="Demo",
            assessment="Review",
            owner=self.did,
            due=due,
        )
        closed = ed(
            self.b,
            "unidentified-exit",
            temporary,
            departure="Left unidentified",
            reference="ED log",
            reason="Example",
        )
        self.assertEqual(closed["status"], "Closed")
        x = ed(
            self.n,
            "triage",
            x,
            triage="Simulated",
            assessment="Review",
            owner=self.did,
            due=due,
        )
        self.assertNotIn("assessment", ed(self.desk, "detail", x, read=True)["item"])
        x = ed(
            self.desk,
            "register",
            x,
            name="ED Example",
            phone="9000000993",
            verified="Example",
        )
        case = ed(self.b, "detail", x, read=True)["item"]
        x = ed(self.b, "handover", x, receiving=self.nid, handoff="Example")
        ed(self.relief, "accept", x, 403)
        x = ed(self.n, "accept", x)
        self.act(
            self.a,
            "emergency",
            "configure",
            version=1,
            active=False,
            training="Test",
            recovery="Review",
        )
        ed(self.desk, "create", arrival="Test", expected=409)
        x = ed(
            self.b,
            "admit",
            x,
            identity=case["suffix"],
            ward=self.west,
            kind="Standard",
            nurse=self.nid,
            reason="Test",
        )
        self.assertEqual(x["status"], "Awaiting admission")
        ed(self.b, "reconcile", x, 409, identity=case["suffix"])
        self.act(
            self.a,
            "emergency",
            "configure",
            version=2,
            active=True,
            training="Test",
            recovery="Done",
        )

        def theatre(c, a, *args, **d):
            return self.act(c, "theatre", a, *args, **d)

        fields = dict(
            **self.match,
            procedure="Example",
            site="Example",
            nurse=self.nid,
            room="Theatre 1",
            start=self.now.isoformat(),
            duration=30,
        )
        x = theatre(self.b, "create", **fields)
        theatre(self.relief, "detail", x, expected=403, read=True)
        theatre(self.b, "create", expected=409, **fields)
        theatre(
            self.b,
            "create",
            expected=409,
            **dict(fields, start=(self.now + timedelta(minutes=30)).isoformat()),
        )
        x = theatre(
            self.n, "prepare", x, verification="Reviewed", consent="Demo", **self.match
        )
        self.send(self.b, "transfer", self.r, status=409)
        x = theatre(self.b, "start", x, timeOut="Checked", **self.match)
        x = theatre(self.b, "finish", x, operativeNote="Simulated", recovery="Test")
        x = theatre(self.n, "recover", x, handoff="Test")
        self.assertEqual(
            theatre(self.n, "clean", x, cleaning="Completed")["status"], "Closed"
        )

    def test_units_device_and_blood(self):
        due = (self.now + timedelta(hours=1)).isoformat()
        for module in ("icu", "maternity"):
            x = self.act(
                self.b,
                module,
                "create",
                **self.match,
                reason="Example",
                plan="Review",
                due=due,
                station="ICU 1",
                episode="Episode",
            )
            self.assertIn(x["id"], self.detail(self.r)["unitCases"])
            x = self.act(self.n, module, "review", x, review="Example", due=due)
            if module == "maternity":
                x = self.act(
                    self.b, module, "delivery", x, delivery="Example", **self.match
                )
                x = self.act(
                    self.n,
                    module,
                    "newborn",
                    x,
                    band="B-001",
                    record="Example",
                    **self.match,
                )
                self.act(
                    self.n,
                    module,
                    "newborn",
                    x,
                    409,
                    band="B-001",
                    record="Example",
                    **self.match,
                )
            x = self.act(
                self.b, module, "step-down", x, handoff="Example", **self.match
            )
            self.act(self.n, module, "accept", x, received="Confirmed")
        lab, verify = [self.login(phone="900000006" + k) for k in ("1", "3")]

        def blood(c, a, *args, **d):
            return self.act(c, "blood", a, *args, **d)

        x = blood(
            lab, "create", unit="Simulation", expiry="2099-02-01", component="Example"
        )
        blood(lab, "clear", x, 403, screening="Review")
        x = blood(verify, "clear", x, screening="Review")
        x = blood(self.b, "reserve", x, order="Example", **self.match)
        x = blood(verify, "match", x, compatibility="Demo", **self.match)
        blood(lab, "issue", x, 409, unit="Wrong", **self.match)
        x = blood(lab, "issue", x, unit="Simulation", **self.match)
        x = blood(
            self.n,
            "receive",
            x,
            unit="Simulation",
            verification="Example",
            **self.match,
        )
        blood(self.n, "complete", x, trace="Example", outcome="Completed", **self.match)
        self.assertFalse(self.detail(self.r)["unitCases"])
        message = dict(
            schema="observation.v1",
            patient=self.pid,
            device="DEMO-MONITOR",
            code="Pulse",
            unit="beats/min",
            value=71,
            observed=self.now.isoformat(),
            id="R1",
        )
        x = self.act(
            self.n, "device", "create", payload=json.dumps(message), **self.match
        )
        self.act(
            self.n,
            "device",
            "create",
            expected=409,
            payload=json.dumps(message),
            **self.match,
        )
        self.act(self.n, "device", "file", x, 409, identity="FAILED")
        key = str(uuid4())
        for _ in range(2):
            self.act(self.n, "device", "file", x, key=key, **self.match)
        chart = self.read(self.n, "chart", ward=self.east, id=self.r["id"])
        self.assertEqual(len(chart["items"]), 1)

    def test_release_network_and_exchange(self):
        packs = self.act(self.b, "specialty", "list", read=True)["packs"]
        self.assertEqual(len(packs), 8)
        x = self.act(
            self.b,
            "specialty",
            "create",
            specialty="Mental health",
            complaint="Demo",
            **self.match,
        )
        self.act(self.a, "specialty", "detail", x, 403, read=True)
        x = self.act(
            self.b,
            "specialty",
            "save",
            x,
            complaint="Demo",
            notes={"Restricted history": "Private"},
            summary="Public",
        )
        x = self.act(self.b, "specialty", "sign", x, **self.match)
        x = self.act(
            self.b, "specialty", "share", x, authority="Synthetic", **self.match
        )
        doc = self.act(self.b, "specialty", "detail", x, read=True)["item"]["document"]
        data = self.store.run(lambda get, put: get("document-" + doc))
        self.assertNotIn("Private", str(data))
        meta = self.store.run(
            lambda get, put: get("patient-" + self.pid)["timeline"][0]
        )
        self.assertFalse(visible(meta, dict(role="Patient", scope="Family")))
        self.act(
            self.b, "network", "create", expected=409, receiver=self.did, **self.match
        )
        x = self.act(
            self.b,
            "network",
            "create",
            receiver=self.aid,
            partner="Example",
            authority="Demo",
            request="Review",
            due=(self.now + timedelta(hours=2)).isoformat(),
            **self.match,
        )
        self.act(self.b, "network", "accept", x, 403)
        x = self.act(self.a, "network", "accept", x)
        x = self.act(self.a, "network", "return", x, report="Demo")
        self.act(self.b, "network", "review", x, review="Reviewed", **self.match)
        x = self.act(
            self.b, "exchange", "create", partner="Demo", authority="Demo", **self.match
        )
        x = self.act(self.b, "exchange", "export", x, summary="Summary", **self.match)
        packet = self.act(self.b, "exchange", "detail", x, read=True)["item"]["packet"]
        self.act(self.b, "exchange", "ack", x, reference=packet["id"], received="Demo")
        x = self.act(
            self.b,
            "exchange",
            "create",
            partner=packet["source"],
            authority="Demo",
            **self.match,
        )
        self.act(
            self.b,
            "exchange",
            "import",
            x,
            422,
            payload=json.dumps(dict(packet, patient="wrong")),
        )
        self.act(
            self.b,
            "exchange",
            "import",
            x,
            409,
            payload=json.dumps(dict(packet, source="Wrong partner")),
        )
        x = self.act(self.b, "exchange", "import", x, payload=json.dumps(packet))
        self.act(self.b, "exchange", "file", x, review="Reviewed", **self.match)

    def test_claims(self):
        from backend.billing.accounts import capture
        from backend.clinical.records import Batch

        def charge(get, put):
            tx = Batch(get)
            capture(
                tx,
                dict(id=uuid4().hex, patient=self.pid, facility=self.site),
                "Test",
                dict(name="Synthetic", price=10000),
                self.now,
            )
            tx.flush(put)

        self.store.run(charge)
        finance = self.login(phone="9000000065")
        shift = self.api(finance, "open", opening=0, till="Main")["id"]

        def account():
            return self.api(finance, "account", read=True, patient=self.pid)

        def post(a, status=200, **d):
            return self.api(
                finance,
                a,
                status,
                version=account()["version"],
                patient=self.pid,
                shift=shift,
                **d,
            )

        inv = post("invoice", lines=list(account()["charges"]))["id"]

        def claim(a, *args, **d):
            return self.act(finance, "claims", a, *args, **d)

        x = claim(
            "create",
            invoice=inv,
            amount=8000,
            payer="Test",
            coverage="Example",
            **self.match,
        )
        post("receive", 409, invoice=inv, amount=3000, method="Cash", confirmed=True)
        x = claim("authorise", x, authorisation="A")
        x = claim("submit", x, reference="1")
        x = claim("deny", x, reason="Example")
        x = claim("appeal", x, appeal="Example")
        x = claim("submit", x, reference="2")
        x = claim("approve", x, amount=7000, decision="Example")
        post("receive", invoice=inv, amount=3000, method="Cash", confirmed=True)
        x = claim("remit", x, amount=7000, reference="3")
        key = str(uuid4())
        for _ in range(2):
            claim("reconcile", x, amount=7000, reference="3", shift=shift, key=key)
        self.assertEqual(account()["totals"]["due"], 0)
        self.assertEqual(account()["totals"]["net"], 10000)

        # Recover just this clinic, including the active bed claim and both payments.
        from copy import copy

        from backend.infrastructure.storage import CloudStore
        from operations.handover import handover
        from tests.test_offline import reopen, saved

        store = copy(self.store.root)
        if isinstance(store, CloudStore):
            store.docs = store.ref((opd.CODE, "live")).parent
        password = uuid4().hex
        scope = "test/" + opd.CODE
        blob = saved(store, scope, password)
        recovered = reopen(blob, scope, password)
        self.assertEqual(recovered["occupied_beds"], 1)
        self.assertEqual(recovered["ledger_entries"], 3)
        with TemporaryDirectory() as folder:
            root = Path(folder) / "handover"
            counts = handover(BytesIO(blob), scope, password, root)
            self.assertEqual(counts["patients"], recovered["controls"]["charts"])
