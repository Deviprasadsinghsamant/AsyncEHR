"""Critical H10 simulation on a temporary local database only."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from backend.wards.occupancy import split
from tests import test_outpatient as opd


class Wards(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.n = self.login(phone="9000000077")
        self.relief = self.login(phone="9000000078")
        self.now = (opd.today() + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        for mock in (
            patch.object(opd.fx.main, "today", lambda: self.now),
            patch.object(opd.fx.main, "DEMO", True),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        h = self.read(self.a, "home")
        self.assertTrue(h["manager"])
        visible = {h["wards"][k]: k for k in h["visible"]}
        self.east, self.west = visible["East ward"], visible["West ward"]
        self.aid, self.did, self.nid, self.reliefid = [
            self.read(c, "home")["staff"]["id"]
            for c in (self.a, self.b, self.n, self.relief)
        ]
        self.team = dict(doctor=self.did, nurse=self.nid, kind="Standard")

    def read(self, c, action, status=200, **d):
        return self.post(
            c, "v2/wards/read", status, action=action, data=d, request_id=str(uuid4())
        )

    def send(self, c, action, row=None, ward=None, status=200, key=None, **d):
        if row:
            d.update(id=row["id"], version=row["version"])
        d["ward"] = ward or self.east
        return self.post(
            c, "v2/wards", status, action=action, data=d, request_id=key or str(uuid4())
        )

    def request(self, i, ward=None):
        return self.send(
            self.desk,
            "request",
            ward=ward,
            source="Direct",
            new=True,
            name=f"Example {i}",
            phone=f"90000002{i:02d}",
            reason="Example",
            **self.team,
        )

    def beds(self, w=None):
        return self.read(self.n, "census", ward=w or self.east)["beds"]

    def detail(self, r, w=None, c=None):
        return self.read(c or self.n, "detail", ward=w or self.east, id=r["id"])

    def bed(self, b):
        return dict(bed=b["id"], bedVersion=b["version"])

    def identity(self, r, w=None):
        p = self.detail(r, w)["patient"]["id"]
        return dict(patient=p, identity=p[-6:])

    def admit(self, i, ward=None, index=0):
        r = self.send(self.b, "accept", self.request(i, ward), ward)
        r = self.send(
            self.n, "hold", r, ward, minutes=10, **self.bed(self.beds(ward)[index])
        )
        return self.send(
            self.n,
            "admit",
            r,
            ward,
            summary="Example",
            suitability="Verified",
            **self.identity(r, ward),
            **self.bed(self.beds(ward)[index]),
        )

    def race(self, jobs, expected):
        def run(job):
            c, action, r, ward, b = job
            return c.post(
                opd.BASE + "v2/wards",
                json=dict(
                    action=action,
                    request_id=str(uuid4()),
                    data=dict(
                        id=r["id"],
                        version=r["version"],
                        ward=ward,
                        minutes=5,
                        **self.bed(b),
                    ),
                ),
            )

        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(run, jobs))
        self.assertEqual(
            sorted(x.status_code for x in replies), expected, [x.text for x in replies]
        )
        return next((x.json() for x in replies if x.status_code == 200), None)

    def test_beds_keep_their_places(self):
        # The cloud database may return the entries of a record in any order.
        names = ["Bed 1", "Bed 2", "Bed 10", "Window 1"]

        def mix(get, put):
            w = get("ward-" + self.east)
            beds = [
                dict(next(iter(w["beds"].values())), id=uuid4().hex, name=x)
                for x in names
            ]
            w["beds"] = {b["id"]: b for b in (beds[n] for n in (2, 0, 3, 1))}
            put("ward-" + self.east, w)

        self.store.run(mix)
        self.assertEqual([b["name"] for b in self.beds()], names)

    def test_claims_expiry_and_access(self):
        w = self.east
        r, s = [self.send(self.b, "accept", self.request(i)) for i in (1, 2)]
        x, y = self.beds()
        first = self.race(
            [(self.b, "hold", r, w, x), (self.n, "hold", s, w, x)], [200, 409]
        )
        self.send(self.desk, "release", first, status=403, reason="Example")
        self.assertNotIn("reason", self.detail(r, c=self.desk))
        self.read(self.desk, "events", 403, ward=w, id=r["id"])
        first = self.send(self.n, "release", first, reason="Cancelled")
        x, y = self.beds()
        winner = self.race(
            [(self.b, "hold", first, w, x), (self.n, "hold", first, w, y)], [200, 409]
        )
        b = next(b for b in self.beds() if b["state"] == "Held")
        self.now += timedelta(minutes=5)
        self.send(
            self.b,
            "admit",
            winner,
            status=409,
            suitability="Ready",
            summary="Example",
            **self.identity(winner),
            **self.bed(b),
        )
        self.assertTrue(all(b["state"] == "Available" for b in self.beds()))
        self.send(
            self.b,
            "request",
            status=409,
            source="Direct",
            reason="Duplicate",
            **self.team,
            **self.identity(winner),
        )
        self.send(self.b, "withdraw", winner, reason="Cancelled")
        self.send(self.n, "block", reason="Maintenance", **self.bed(self.beds()[0]))
        self.now += timedelta(minutes=60)
        self.assertEqual(self.beds()[0]["state"], "Blocked")
        self.send(self.n, "unblock", reason="Complete", **self.bed(self.beds()[0]))
        self.send(self.a, "grant", setupVersion=1, member=self.nid)
        self.read(self.n, "census", 403, ward=w)
        with patch.object(opd.fx.main, "DEMO", False):
            self.read(self.a, "home", 404)

    def test_shift_transfer_ledger(self):
        r = self.admit(1)
        r = self.send(
            self.n,
            "offer",
            r,
            role="nurse",
            to=self.reliefid,
            summary="Evening",
            alerts="Pending",
        )
        self.assertEqual(self.detail(r)["nurse"], self.nid)
        self.send(self.n, "receive-shift", r, status=403)
        r = self.send(self.relief, "receive-shift", r)
        self.assertEqual(self.detail(r)["nurse"], self.reliefid)
        w = self.west
        v = self.beds()[0]["version"]
        r = self.send(
            self.b,
            "transfer",
            r,
            target=w,
            sourceVersion=v,
            kind="Standard",
            reason="Example",
            summary="Sending",
            doctor=self.aid,
            nurse=self.reliefid,
        )
        r = self.send(self.a, "accept", r, w)
        self.now = self.now.replace(hour=11)
        r = self.send(self.a, "hold", r, w, minutes=15, **self.bed(self.beds(w)[0]))
        args = dict(
            summary="Receiving",
            suitability="Verified",
            sourceVersion=v,
            **self.identity(r, w),
            **self.bed(self.beds(w)[0]),
        )
        key = str(uuid4())
        moved = self.send(self.a, "move", r, w, key=key, **args)
        self.assertEqual(moved, self.send(self.a, "move", r, w, key=key, **args))
        self.send(self.a, "move", r, w, status=409, **args)
        self.assertEqual(r["stay"], moved["stay"])
        old = self.beds()[0]
        self.assertEqual(old["state"], "Cleaning")
        pending = self.send(self.b, "accept", self.request(2))
        self.send(self.n, "hold", pending, status=409, minutes=10, **self.bed(old))
        self.send(self.n, "clean", **self.bed(old))
        self.now = self.now.replace(hour=14)
        self.assertEqual(self.detail(moved, w)["preview"]["amount"], 80000)
        from backend.wards.transition import FIELDS

        planned = self.send(
            self.a,
            "plan",
            moved,
            w,
            **dict.fromkeys(FIELDS, "Example"),
            owner=self.aid,
            backup=self.did,
            disposition="Home",
            due=(self.now + timedelta(days=1)).isoformat(),
        )
        signed = self.send(self.a, "sign-discharge", planned, w)
        end = self.send(
            self.a,
            "depart",
            signed,
            w,
            sourceVersion=self.beds(w)[0]["version"],
            reason="Simulation",
            **self.identity(moved, w),
        )
        result = self.detail(end, w)
        self.assertEqual(result["closedAmount"], 80000)
        first, second = result["movements"]
        self.assertEqual(first["end"], second["start"])
        self.assertEqual(
            self.read(self.a, "interval", ward=w, id=end["id"], movement=first["id"])[
                "windows"
            ][0]["amount"],
            20000,
        )
        event = self.read(self.a, "events", ward=w, id=end["id"])["items"][0]
        proposal = self.send(
            self.a,
            "correct",
            end,
            w,
            event=event["id"],
            reason="Example",
            correction="Addendum",
        )
        self.send(self.a, "approve-correction", proposal, w, status=403, reason="Self")
        self.send(self.b, "approve-correction", proposal, w, reason="Checked")
        self.assertEqual(self.detail(end, w)["closedAmount"], 80000)
        self.assertEqual(len(self.read(self.a, "archive", ward=w)["items"]), 1)

    def test_full_wards_and_opposing_transfers(self):
        east, west = self.east, self.west
        one, two = self.admit(1), self.admit(2, west)
        self.admit(3, index=1)
        self.admit(4, west, index=1)

        def transfer(row, source, target):
            r = self.send(
                self.b,
                "transfer",
                row,
                source,
                target=target,
                sourceVersion=self.beds(source)[0]["version"],
                summary="Example",
                reason="Example",
                **self.team,
            )
            return self.send(self.b, "accept", r, target)

        a, b = transfer(one, east, west), transfer(two, west, east)
        self.race(
            [
                (self.b, "hold", a, west, self.beds(west)[0]),
                (self.n, "hold", b, east, self.beds(east)[0]),
            ],
            [409, 409],
        )
        for w, r in ((east, a), (west, b)):
            self.assertEqual(self.beds(w)[0]["admission"], r["id"])
            self.send(self.b, "cancel-transfer", r, w, reason="Full")

    def test_outpatient_handoff(self):
        from tests.test_operations import Operations

        self.now = opd.today()
        self.command = opd.Outpatient.command.__get__(self)
        self.t = self.command(
            self.desk, "walkin", self.second, name="Handoff example", phone="9000000288"
        )
        self.pid = self.t["patient"]
        visit = self.t["record"]
        self.command(self.b, "start", self.second, 1, id=visit)
        self.read(self.b, "outpatient", 403, ward=self.east, encounter=visit)
        Operations.order(self, ["Complete blood count"], [])
        self.command(self.b, "finish", self.second, 2, id=visit)
        p = self.read(self.b, "outpatient", ward=self.east, encounter=visit)["patient"]
        r = self.send(
            self.b,
            "request",
            source="Outpatient",
            patient=p["id"],
            identity=p["id"][-6:],
            encounter=visit,
            reason="Example",
            **self.team,
        )
        self.assertEqual(self.detail(r)["context"]["orders"][0]["status"], "Ordered")
        self.assertNotIn("context", self.detail(r, c=self.desk))
        self.send(self.b, "decline", r, reason="Simulation complete")

    def test_rate_change_and_midnight(self):
        start = self.now.replace(hour=23)
        rates = [
            dict(
                price=price,
                effective=(start + timedelta(minutes=30 * i)).isoformat(),
                version=i + 1,
            )
            for i, price in enumerate([10000, 20000])
        ]
        rows = split(start.isoformat(), (start + timedelta(hours=2)).isoformat(), rates)
        self.assertEqual([r["amount"] for r in rows], [5000, 10000, 20000])
