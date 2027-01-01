"""Cleaning rounds, requests, beds, linen and medical waste for one facility."""

import csv
import random
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from backend.clinical.records import Batch
from backend.demo_housekeeping import seed_housekeeping
from backend.facilities.directory import DIRECTORY_KEY
from backend.housekeeping import linen, places, rounds, waste
from operations.handover import Folder, housekeeping
from tests import test_outpatient as opd
from tests import test_pharmacy as shop

STEPS = ["Mop the floor", "Wipe the taps"]


class Housekeeping(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    saved = shop.Pharmacy.saved

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.h = self.login(phone="9000000067")
        self.n = self.login(phone="9000000077")
        self.now = (opd.today() + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        for mock in (
            patch.object(opd.fx.main, "today", lambda: self.now),
            patch.object(opd.fx.main, "DEMO", True),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        self.site = self.store.run(lambda get, put: get(DIRECTORY_KEY)["primary"])
        self.hid, self.nid = [
            self.ask(c, "home")["staff"]["id"] for c in (self.h, self.n)
        ]

    def at(self, clock, days=0):
        hour, minute = map(int, clock.split(":"))
        self.now = (self.now + timedelta(days=days)).replace(hour=hour, minute=minute)

    def ask(self, c, action, status=200, **fields):
        return self.send(c, "v2/housekeeping/read", action, status, **fields)

    def act(self, c, action, status=200, **fields):
        return self.send(c, "v2/housekeeping", action, status, **fields)

    def send(self, c, path, action, status, key=None, **fields):
        fields.setdefault("facility", getattr(self, "site", ""))
        return self.post(
            c, path, status, request_id=key or str(uuid4()), action=action, data=fields
        )

    def setup(self, action, status=200, c=None, **fields):
        version = self.ask(self.a, "settings")["version"]
        return self.act(c or self.a, action, status, version=version, **fields)

    def open(self, lead=False):
        self.setup("settings", urgent=15, other=60, operator="Example Waste", phone="")
        self.grant(self.hid, lead=lead)

    def grant(self, member, lead=False, days=30):
        self.setup(
            "person",
            member=member,
            through=str(self.now.date() + timedelta(days=days)),
            lead=lead,
        )

    def area(self, name="Ground toilets", slots=("09:00", "15:00"), **more):
        self.setup(
            "area",
            names=[name],
            risk="High",
            times=list(slots),
            steps=STEPS,
            **more,
        )
        return next(
            x["id"] for x in self.ask(self.a, "settings")["areas"] if x["name"] == name
        )

    def states(self, **fields):
        return {
            (r["name"], s["slot"]): s["state"]
            for r in self.ask(self.h, "today", **fields)["rows"]
            for s in r["slots"]
        }

    def round(self, area, slot, status=200, c=None, **fields):
        fields.setdefault("day", str(self.now.date()))
        return self.act(
            c or self.h,
            "round",
            status,
            rounds=[dict(area=area, slot=slot)],
            **fields,
        )

    # Access and setup

    def test_who_may_do_what(self):
        self.assertFalse(self.ask(self.h, "desk")["ready"])
        self.ask(self.h, "today", 409)
        self.act(self.h, "settings", 403, version=0, urgent=15, other=60)
        self.open()
        desk = self.ask(self.h, "desk")
        self.assertEqual(desk["rights"], ["report", "work"])
        self.assertEqual(self.ask(self.n, "desk")["rights"], ["report"])
        self.ask(self.n, "linen", 403)
        self.ask(self.h, "month", 403, month=str(self.now.date())[:7])
        self.ask(self.h, "settings", 403)
        area = self.area()
        self.round(area, "09:00", 403, c=self.n)
        job = self.act(self.n, "ask", kind="Spill", place="Stairs")["job"]
        self.act(self.n, "finish", 403, id=job["id"])
        self.act(self.h, "task", 403, name="Pests", every=30, next="2099-01-01")
        # Access ends after its last day.
        self.at("09:00", days=31)
        self.assertEqual(self.ask(self.h, "desk")["rights"], ["report"])
        self.act(self.h, "start", 403, id=job["id"])
        self.grant(self.hid, lead=True)
        self.assertIn("lead", self.ask(self.h, "desk")["rights"])
        self.setup("person", member=self.hid, through="")
        self.setup("person", 409, member=self.hid, through="")
        self.assertEqual(self.ask(self.h, "desk")["rights"], ["report"])
        # Only roles that do this work can be chosen.
        lab = self.login(phone="9000000061")
        person = self.ask(lab, "home")["staff"]["id"]
        self.setup("person", 409, member=person, through="2099-12-31", lead=False)
        self.assertEqual(self.ask(lab, "desk")["rights"], ["report"])

    def test_another_clinic_and_bad_addresses(self):
        self.open()
        self.ask(self.h, "desk", 403, facility=uuid4().hex)
        self.ask(self.h, "desk", 422, facility="elsewhere")
        self.act(self.h, "unknown", 422)
        portal = self.login(account="demo-patient")
        self.ask(portal, "home", 401)

    def test_settings_keep_order_and_reject_mistakes(self):
        self.open()
        self.area("Room 10")
        self.area("Room 2")
        self.setup("area", 409, names=["room 2"], risk="Low", times=[], steps=[])
        for slots in (["9:00"], ["09:00", "09:30"], ["24:00"], ["09:00", "09:00"]):
            self.setup("area", 422, names=["Hall"], risk="Low", times=slots, steps=[])
        names = [x["name"] for x in self.ask(self.a, "settings")["areas"]]
        self.assertEqual(names, ["Room 2", "Room 10"])
        self.act(self.a, "laundry", 409, version=0, name="Old page")

    def test_cleaning_staff_show_missing_training(self):
        self.open()
        recent = str(self.now.date() - timedelta(days=20))
        old = str(self.now.date() - timedelta(days=400))
        self.setup("worker", name="Asha", trained=recent, health=old, hepB=recent)
        self.setup("worker", 422, name="Lata", trained="2099-01-01")
        found = self.ask(self.a, "settings")["workers"][0]
        self.assertEqual(found["gaps"], ["Health check", "Tetanus vaccine"])

    # Rounds

    def test_a_round_from_early_to_missed(self):
        self.open()
        area = self.area(slots=("09:30", "15:00", "19:00"))
        name = "Ground toilets"
        self.at("12:00")
        self.round(area, "15:00", 409)
        self.assertEqual(self.states()[name, "15:00"], "Later")
        self.at("13:00")
        self.assertEqual(self.states()[name, "15:00"], "Due")
        done = self.round(area, "15:00")["rounds"][0]["entry"]
        self.assertFalse(done["late"])
        self.assertNotIn("actor", done)
        self.round(area, "15:00", 409)
        self.at("20:01")
        self.assertEqual(
            self.states(),
            {
                (name, "09:30"): "Overdue",
                (name, "15:00"): "Done",
                (name, "19:00"): "Overdue",
            },
        )
        self.round(area, "19:00")
        self.assertEqual(self.states()[name, "19:00"], "Done late")
        yesterday = str(self.now.date())
        self.at("08:00", days=1)
        self.assertEqual(self.states(day=yesterday)[name, "09:30"], "Missed")
        self.round(area, "09:30", 422, day=yesterday)
        self.round(area, "09:30", day=yesterday, note="Written on paper first")
        self.assertEqual(self.states(day=yesterday)[name, "09:30"], "Done late")
        self.at("08:00", days=1)
        self.round(area, "09:30", 422, day=yesterday, note="Too old")
        self.ask(self.h, "today", 422, day=yesterday)

    def test_a_new_plan_does_not_change_the_past(self):
        self.open()
        # Added at nine, so the seven o'clock round was never due.
        area = self.area(slots=("07:00", "10:00"))
        self.assertEqual(list(self.states()), [("Ground toilets", "10:00")])
        self.at("12:00")
        fields = dict(name="Ground toilets", risk="High", steps=STEPS)
        self.setup("area", id=area, times=["11:00", "18:00"], **fields)
        self.assertEqual(
            self.states(),
            {
                ("Ground toilets", "10:00"): "Overdue",
                ("Ground toilets", "18:00"): "Later",
            },
        )
        self.setup("area", id=area, times=["18:00"], retire=True, **fields)
        self.assertEqual(list(self.states()), [("Ground toilets", "10:00")])
        self.at("09:00", days=1)
        self.assertEqual(self.states(), {})

    def test_steps_left_out_need_a_reason(self):
        self.open()
        area, other = self.area(), self.area("Hall")
        self.round(area, "09:00", 422, missed=[STEPS[0]])
        self.round(area, "09:00", 422, missed=["Something else"], note="Why")
        both = [dict(area=x, slot="09:00") for x in (area, other)]
        fields = dict(day=str(self.now.date()), rounds=both)
        self.act(self.h, "round", 422, missed=[STEPS[0]], note="Why", **fields)
        self.act(self.h, "round", 422, **dict(fields, rounds=[both[0], both[0]]))
        self.act(self.h, "round", **fields)
        self.assertEqual(set(self.states().values()), {"Done", "Later"})

    def test_someone_else_checks_the_work(self):
        self.open(lead=True)
        area, other = self.area(), self.area("Hall")
        day = str(self.now.date())
        fields = dict(day=day, rounds=[dict(area=area, slot="09:00")], ok=True)
        self.act(self.a, "check", 409, **fields)
        self.round(area, "09:00")
        self.act(self.h, "check", 403, **fields)
        bad = dict(fields, ok=False)
        self.act(self.a, "check", 422, **bad)
        found = self.act(self.a, "check", **bad, note="Floor is still wet")
        self.assertEqual(found["job"]["kind"], rounds.AGAIN)
        self.assertTrue(found["job"]["urgent"])
        self.act(self.a, "check", 409, **fields)
        open_jobs = self.ask(self.h, "today")["jobs"]
        self.assertEqual(
            [(x["place"], x["note"]) for x in open_jobs],
            [("Ground toilets", "Floor is still wet")],
        )
        self.round(other, "09:00")
        self.act(
            self.a, "check", day=day, rounds=[dict(area=other, slot="09:00")], ok=True
        )

    def test_the_cleaner_cannot_check_what_someone_else_recorded(self):
        self.open(lead=True)
        area = self.area()
        manager = self.ask(self.a, "home")["staff"]["name"]
        self.setup("worker", name=manager.upper())
        worker = self.ask(self.a, "settings")["workers"][0]["id"]
        self.round(area, "09:00", worker=worker)
        rounds_ = [dict(area=area, slot="09:00")]
        day = str(self.now.date())
        self.act(self.a, "check", 403, day=day, rounds=rounds_, ok=True)

    def test_a_mistaken_round_can_be_taken_back(self):
        self.open()
        self.grant(self.nid)
        area = self.area()
        day = str(self.now.date())
        fields = dict(day=day, rounds=[dict(area=area, slot="09:00")])
        self.act(self.h, "undo", 409, **fields, note="Wrong place")
        self.round(area, "09:00")
        self.act(self.n, "undo", 403, **fields, note="Wrong place")
        self.act(self.h, "undo", 422, **fields, note="")
        self.act(self.h, "undo", **fields, note="Wrong place")
        self.assertEqual(self.states()["Ground toilets", "09:00"], "Due")
        self.round(area, "09:00", c=self.n)
        self.act(self.a, "check", ok=True, **fields)
        self.act(self.a, "undo", 409, **fields, note="Too late")
        row = self.ask(self.a, "month", month=day[:7])["rows"][0]
        self.assertEqual((row["planned"], row["done"]), (1, 1))

    def test_repeated_send_is_one_round(self):
        self.open()
        area = self.area()
        key = str(uuid4())
        fields = dict(
            key=key, day=str(self.now.date()), rounds=[dict(area=area, slot="09:00")]
        )
        self.assertEqual(
            self.act(self.h, "round", **fields), self.act(self.h, "round", **fields)
        )

    # Requests and regular jobs

    def test_request_times_and_cancelling(self):
        self.open()
        slow = self.act(self.n, "ask", kind="Toilet", place="First floor")["job"]
        quick = self.act(self.n, "ask", kind="Spill", place="Stairs")["job"]
        self.assertTrue(quick["urgent"])
        self.act(self.n, "ask", 422, kind="Other", place="Stairs")
        self.act(self.n, "ask", 422, kind="Toilet", place="")
        shown = self.ask(self.n, "today")["jobs"]
        self.assertEqual([x["id"] for x in shown], [quick["id"], slow["id"]])
        self.assertTrue(all(x["mine"] for x in shown))
        self.assertFalse(any(x["mine"] for x in self.ask(self.h, "today")["jobs"]))
        self.act(self.desk, "cancel", 403, id=slow["id"], note="Not mine")
        self.setup("worker", name="Asha", agency="Agency")
        asha = self.ask(self.h, "desk")["workers"][0]["id"]
        self.at("09:10")
        self.act(self.h, "start", id=quick["id"], worker=asha)
        self.act(self.h, "start", 409, id=quick["id"])
        self.at("09:14")
        done = self.act(self.h, "finish", id=quick["id"], note="Dried")["job"]
        self.assertEqual((done["minutes"], done["worker"]), (14, "Asha"))
        self.act(self.h, "finish", 409, id=quick["id"])
        self.at("11:00")
        self.act(self.h, "finish", id=slow["id"])
        mine = self.act(self.n, "ask", kind="Pests", place="Store")["job"]
        self.act(self.n, "cancel", id=mine["id"], note="Found nothing")
        self.act(self.h, "extra", kind="Between procedures", place="Procedure room")
        self.assertEqual(self.ask(self.h, "today")["jobs"], [])
        history = self.ask(self.h, "history")["items"]
        self.assertEqual(
            [(x["kind"], x["status"]) for x in history],
            [
                ("Between procedures", "Done"),
                ("Pests", "Cancelled"),
                ("Spill", "Done"),
                ("Toilet", "Done"),
            ],
        )
        report = self.ask(self.a, "month", month=str(self.now.date())[:7])
        self.assertEqual(
            report["requests"], dict(done=2, within=1, minutes=134, extra=1)
        )

    def test_regular_jobs_come_back(self):
        self.open(lead=True)
        today = str(self.now.date())
        self.act(self.h, "task", 422, name="Pest control", every=30, next="2020-01-01")
        row = self.act(self.h, "task", name="Pest control", every=30, next=today)
        key = row["task"]["id"]
        found = self.act(self.h, "task-done", id=key, worker="Example Pest Service")
        self.assertEqual(
            found["task"]["next"], str(self.now.date() + timedelta(days=30))
        )
        self.act(self.h, "task-done", 409, id=key)
        report = self.ask(self.a, "month", month=today[:7])
        self.assertEqual(report["regular"][0]["worker"], "Example Pest Service")

    # Beds

    def test_bed_goes_back_through_housekeeping_and_a_nurse(self):
        self.open()
        wid = self.store.run(
            lambda get, put: next(iter(get("ward-directory")["wards"]))
        )

        def shown():
            beds = self.send(self.n, "v2/wards/read", "census", 200, ward=wid)["beds"]
            return next(b for b in beds if b["id"] == bed)

        def leave(get, put):
            w = get("ward-" + wid)
            bed = min(w["beds"].values(), key=lambda b: b["name"])
            bed.update(state="Cleaning", reason="Example · clean after isolation")
            put("ward-" + wid, w)
            return bed["id"]

        bed = self.store.run(leave)
        found = self.ask(self.h, "today")["beds"]
        self.assertEqual([(x["id"], x["isolation"]) for x in found], [(bed, True)])
        # People who can only ask for cleaning do not see beds.
        self.assertEqual(self.ask(self.desk, "today")["beds"], [])
        fields = dict(id=bed, ward=wid, version=found[0]["version"])
        self.act(self.n, "bed", 403, **fields)
        self.act(self.h, "bed", 409, **dict(fields, version=99))
        self.act(self.h, "bed", note="Two cleans", **fields)
        self.act(self.h, "bed", 409, **fields)
        self.assertEqual(shown()["state"], "Cleaning")
        self.assertEqual(shown()["cleaned"]["by"], "Hema Housekeeping")
        # The nurse looks first, and can send the bed back.
        found = dict(ward=wid, bed=bed, bedVersion=shown()["version"])
        self.send(self.n, "v2/wards", "reclean", 422, **found)
        self.send(self.n, "v2/wards", "reclean", 200, reason="Rail is dirty", **found)
        self.send(self.n, "v2/wards", "reclean", 409, reason="Again", **found)
        self.assertNotIn("cleaned", shown())
        waiting = self.ask(self.h, "today")["beds"][0]
        self.assertEqual(
            (waiting["cleaned"], waiting["again"]), (None, "Rail is dirty")
        )
        self.act(self.h, "bed", **fields)
        self.send(self.n, "v2/wards", "clean", 200, **found)
        self.assertEqual(shown()["state"], "Available")
        self.assertNotIn("cleaned", shown())
        self.assertEqual(self.ask(self.h, "today")["beds"], [])
        with patch.object(opd.fx.main, "DEMO", False):
            self.assertEqual(self.ask(self.h, "today")["beds"], [])
            self.act(self.h, "bed", 404, **fields)

    def test_cleaners_cannot_reach_patients(self):
        self.open(lead=True)
        name = "Private Example"
        entry = self.post(
            self.desk,
            "command",
            request_id=str(uuid4()),
            day=str(self.now.date()),
            action="walkin",
            assignment=self.second,
            directoryRevision=1,
            version=0,
            name=name,
            phone="9000000123",
        )
        pid = entry["patient"]
        answered = []
        reads = {
            "safety": ("home", "list", "history", "patient"),
            "transfers": ("home", "list", "history", "patient"),
            "bookings": ("home", "waiting", "day", "orders"),
            "library": ("home", "codes", "sets", "counts"),
            "pharmacy": ("home", "desk", "search", "sales"),
            "operations": ("home", "orders", "accounts", "account"),
            "implants": ("home", "list", "search", "patient"),
            "history": ("view", "list"),
            "wards": ("home", "census", "search"),
            "hospital": ("home", "list"),
        }
        kinds = ("legal", "incident", "feedback", "disease")
        calls = [
            (f"v2/{page}/read", action, dict(facility=self.site, patient=pid, kind=k))
            for page, actions in reads.items()
            for action in actions
            for k in kinds
        ]
        calls += [("care", a, dict(phone="9000000123")) for a in ("lookup", "view")]
        for path, action, data in calls:
            r = self.h.post(
                opd.BASE + path,
                json=dict(
                    request_id=str(uuid4()), action=action, data=data, patient=pid
                ),
            )
            self.assertNotIn(name, r.text, (path, action))
            if r.status_code == 200:
                answered.append((path, action))
        for path in ("board", "v2/actions", "v2/encounters/" + entry["record"]):
            r = self.h.get(opd.BASE + path)
            self.assertNotIn(name, r.text, path)
        # This page only says which registers the person may add to.
        self.assertEqual(set(answered), {("v2/safety/read", "home")})

    # Linen

    def linen(self):
        self.open(lead=True)
        for name in ("Sheet", "Gown"):
            self.act(self.h, "linen-item", name=name)
        for name, outside in (("Own", False), ("Town", True)):
            self.setup("laundry", name=name, outside=outside)
        found = self.ask(self.h, "linen")
        self.sheet, self.gown = [
            next(x["id"] for x in found["items"] if x["name"] == n)
            for n in ("Sheet", "Gown")
        ]
        self.own, self.town = [x["id"] for x in found["laundries"]]
        self.act(self.h, "linen-place", name="Ward", par={self.sheet: 10})
        self.ward = self.ask(self.h, "linen")["places"][0]["id"]

    def row(self, key=None):
        found = self.ask(self.h, "linen")["items"]
        return next(x for x in found if x["id"] == (key or self.sheet))

    def test_linen_from_store_to_laundry_and_back(self):
        self.linen()
        s = self.sheet
        self.act(self.h, "linen-buy", pieces={s: 40}, note="Bill 12")
        self.act(self.h, "linen-round", 409, place=self.ward, clean={s: 41})
        self.act(self.h, "linen-round", place=self.ward, clean={s: 20})
        self.act(
            self.h,
            "linen-round",
            place=self.ward,
            clean={s: 5},
            used={s: 8},
            soiled={s: 4},
        )
        found = self.row()
        self.assertEqual(
            {
                k: found[k]
                for k in ("store", "places", "used", "soiled", "total", "sets")
            },
            dict(store=15, places=13, used=8, soiled=4, total=40, sets=4.0),
        )
        due = str(self.now.date() + timedelta(days=1))
        soiled = dict(bag="Soiled", laundry=self.town, due=due, pieces={s: 4})
        self.act(self.h, "linen-send", 422, **soiled)
        self.act(self.h, "linen-send", **soiled, treated=True)
        self.act(
            self.h, "linen-send", bag="Used", laundry=self.own, due=due, pieces={s: 8}
        )
        first, second = sorted(
            self.ask(self.h, "linen")["batches"], key=lambda x: x["number"]
        )
        self.assertEqual((first["number"], first["left"]), ("L-0001", {s: 4}))
        self.act(self.h, "linen-receive", 409, id=first["id"], good={s: 3}, torn={s: 2})
        self.act(self.h, "linen-receive", id=first["id"], good={s: 2}, torn={s: 1})
        self.act(self.h, "linen-lost", id=first["id"], note="Laundry could not find it")
        self.act(self.h, "linen-receive", id=second["id"], good={s: 8})
        self.assertEqual(self.ask(self.h, "linen")["batches"], [])
        self.act(self.h, "linen-discard", 422, where="torn", pieces={s: 1}, note="")
        self.act(self.h, "linen-discard", where="torn", pieces={s: 1}, note="Too thin")
        self.act(self.h, "linen-count", 422, where=self.ward, pieces={s: 12})
        self.act(
            self.h, "linen-count", where=self.ward, pieces={s: 12}, note="One gone"
        )
        found = self.row()
        self.assertEqual(
            (found["store"], found["places"], found["total"]), (25, 12, 37)
        )
        report = self.ask(self.a, "month", month=str(self.now.date())[:7])["linen"]
        self.assertEqual(
            {k: [x["count"] for x in v] for k, v in report.items()},
            dict(bought=[40], lost=[1], discarded=[1], fewer=[1], more=[]),
        )
        log = self.ask(self.h, "linen-history")["items"]
        self.assertEqual(log[0]["what"], "Counted")
        self.assertEqual(log[-1]["parts"][0]["pieces"], [dict(name="Sheet", count=40)])
        self.at("09:00", days=2)
        self.act(self.h, "linen-item", 409, id=s, name="Sheet", retire=True)
        self.act(self.h, "linen-item", id=self.gown, name="Gown", retire=True)
        self.act(self.h, "linen-buy", 409, pieces={self.gown: 1}, note="Bill 13")

    def test_no_piece_appears_or_disappears(self):
        """Random work on the plain functions. Every piece stays accounted for."""
        rng = random.Random(7)
        tx = Batch({}.get)
        house = places.blank()
        actor = dict(id="0" * 32, name="Example", role="Housekeeping")
        places.laundry(tx, actor, house, self.now, dict(name="Own", outside=False))
        site = uuid4().hex

        def work(action, **d):
            before = deepcopy(tx.cache)
            try:
                linen.ACTIONS[action](tx, actor, site, house, self.now, d)
            except HTTPException:
                # The app saves nothing when an action is refused.
                tx.cache = before

        work("linen-item", name="Sheet")
        work("linen-place", name="Ward")
        item = next(iter(linen.load(tx, site)["items"]))
        ward = next(iter(linen.load(tx, site)["places"]))
        own = next(iter(house["laundries"]))
        done = 0
        for _ in range(600):
            book = linen.load(tx, site)

            def some():
                return {item: rng.randint(1, 9)}

            batch = rng.choice([*book["batches"], "0" * 32])
            action, d = rng.choice(
                [
                    ("linen-buy", dict(pieces=some())),
                    ("linen-round", dict(place=ward, clean=some(), used=some())),
                    ("linen-round", dict(place=ward, soiled=some())),
                    (
                        "linen-send",
                        dict(
                            bag=rng.choice(linen.BAGS),
                            laundry=own,
                            due=str(self.now.date()),
                            pieces=some(),
                        ),
                    ),
                    ("linen-receive", dict(id=batch, good=some(), torn=some())),
                    ("linen-lost", dict(id=batch)),
                    ("linen-mend", dict(pieces=some())),
                    ("linen-discard", dict(where="torn", pieces=some())),
                    ("linen-discard", dict(where="store", pieces=some())),
                    (
                        "linen-count",
                        dict(
                            where=rng.choice(["store", ward, *linen.BAGS]),
                            pieces={item: rng.randint(0, 9)},
                        ),
                    ),
                ]
            )
            work(action, note="Example", **d)
            book = linen.load(tx, site)
            sums = {
                k: v.get(item, 0)
                for k, v in rounds.tally(tx, site, self.now)["linen"].items()
            }
            expected = (
                sums["bought"]
                + sums["more"]
                - sums["lost"]
                - sums["discarded"]
                - sums["fewer"]
            )
            self.assertEqual(linen.total(book, item), expected, (action, d))
            done += expected > 0
        self.assertGreater(done, 300)

    # Medical waste

    def test_a_full_waste_store_asks_for_a_hand_over(self):
        self.open()
        row = dict(colour="General", bags=1, grams=1000)
        with patch.object(waste, "KEPT", 2):
            ids = [self.act(self.h, "waste-add", **row)["id"] for _ in range(2)]
            self.act(self.h, "waste-add", 409, **row)
            self.act(self.h, "waste-send", ids=ids, operator="Example")
            self.act(self.h, "waste-add", **row)

    def test_waste_register_and_storage_limit(self):
        self.open(lead=True)

        def add(status=200, **d):
            row = dict(dict(colour="Yellow", bags=1, grams=1500), **d)
            return self.act(self.h, "waste-add", status, **row)

        add(422, colour="Green")
        add(422, grams=0)
        old = add(codes="EX-001, EX-002")["id"]
        add(colour="Red", grams=800)
        self.at("20:00", days=1)
        found = {x["id"]: x for x in self.ask(self.h, "waste")["stored"]}
        self.assertEqual((found[old]["hours"], found[old]["soon"]), (35, False))
        self.at("21:00")
        new = add(grams=400)["id"]
        self.assertTrue(
            next(x for x in self.ask(self.h, "waste")["stored"] if x["id"] == old)[
                "soon"
            ]
        )
        self.at("09:00", days=1)
        stored = self.ask(self.h, "waste")["stored"]
        self.assertEqual([x["id"] for x in stored if x["late"]], [old])
        self.assertEqual(stored[-1]["id"], new)
        self.act(self.h, "waste-send", ids=[old, old], status=422, operator="Example")
        self.act(self.h, "waste-send", ids=[old], operator="Example", receipt="R-1")
        self.act(self.h, "waste-send", ids=[old], status=409, operator="Example")
        first = str((self.now - timedelta(days=2)).date())[:7]
        entry = next(
            x
            for x in self.ask(self.h, "waste", month=first)["entries"]
            if x["id"] == old
        )
        self.assertEqual(entry["sent"]["receipt"], "R-1")
        # A wrong weight can still be put right. The old figure stays in the register.
        self.act(self.h, "waste-correct", 422, id=old, month=first, bags=1, grams=1400)
        self.act(
            self.h,
            "waste-correct",
            id=old,
            month=first,
            bags=1,
            grams=1400,
            note="Typing",
        )
        recent = str((self.now - timedelta(days=1)).date())[:7]
        self.act(
            self.h,
            "waste-correct",
            id=new,
            month=recent,
            remove=True,
            note="Entered twice",
        )
        left = self.ask(self.h, "waste")["stored"]
        self.assertEqual([x["colour"] for x in left], ["Red"])
        entry = next(
            x
            for x in self.ask(self.h, "waste", month=first)["entries"]
            if x["id"] == old
        )
        self.assertEqual(entry["changes"][0]["grams"], 1500)
        self.ask(self.h, "waste", 422, month="2099-01")
        self.ask(self.h, "waste", 422, month="2026-13")
        if first[:4] == str(self.now.year):
            year = self.ask(self.a, "waste-year", year=self.now.year)
            self.assertEqual(
                {x["colour"]: x["grams"] for x in year["totals"] if x["bags"]},
                dict(Yellow=1400, Red=800),
            )

    # Reports, pending actions and the export

    def test_month_counts_only_what_was_due(self):
        self.open(lead=True)
        area = self.area(slots=("09:00", "15:00"))
        day = str(self.now.date())
        self.round(area, "09:00")
        self.act(
            self.a, "check", day=day, rounds=[dict(area=area, slot="09:00")], ok=True
        )
        row = self.ask(self.a, "month", month=day[:7])["rows"][0]
        self.assertEqual((row["planned"], row["done"], row["checked"]), (1, 1, 1))
        self.at("16:30")
        row = self.ask(self.a, "month", month=day[:7])["rows"][0]
        self.assertEqual((row["planned"], row["done"]), (2, 1))

    def titles(self, c):
        r = c.get(opd.BASE + "v2/actions")
        self.assertEqual(r.status_code, 200, r.text)
        return [x for x in r.json()["items"] if x["kind"] == "housekeeping"]

    def test_pending_actions(self):
        self.open()
        self.area(slots=("09:00",))
        self.act(self.n, "ask", kind="Toilet", place="First floor")
        self.assertEqual(len(self.titles(self.h)), 1)
        self.assertEqual(self.titles(self.n), [])
        # Managers see a request only when it has waited too long.
        self.assertEqual(self.titles(self.a), [])
        self.act(self.h, "waste-add", colour="Yellow", bags=2, grams=900)
        self.at("10:30")
        self.assertEqual(
            sorted(x["title"] for x in self.titles(self.a)),
            ["Cleaning request", "Cleaning rounds are overdue"],
        )
        self.at("21:00", days=1)
        found = {x["title"]: x for x in self.titles(self.h)}
        self.assertEqual(found["Hand over medical waste"]["subject"], "2 yellow bags")

    def test_switched_off(self):
        self.open()
        job = self.act(self.n, "ask", kind="Spill", place="Stairs")["job"]
        with patch.dict("os.environ", DISABLED_FEATURES="facility.housekeeping"):
            self.assertFalse(self.ask(self.h, "desk")["enabled"])
            self.act(self.n, "ask", 403, kind="Spill", place="Stairs")
            # Work already started can still be finished.
            self.act(self.h, "finish", id=job["id"])

    def test_leaving_clinic_gets_its_records(self):
        self.linen()
        area = self.area()
        self.round(area, "09:00", missed=[STEPS[0]], note="=No water")
        self.act(self.n, "ask", kind="Spill", place="Stairs")
        self.act(self.h, "linen-buy", pieces={self.sheet: 4}, note="Bill 1")
        bag = self.act(self.h, "waste-add", colour="Blue", bags=1, grams=2500)["id"]
        self.act(self.h, "waste-send", ids=[bag], operator="Example Waste")
        rows = self.saved()
        with TemporaryDirectory() as temp:
            folder = Folder(Path(temp) / "export")
            housekeeping(rows, folder)
            found = {}
            for name in folder.counts:
                text = (folder.root / f"{name}.csv").read_text("utf-8-sig")
                found[name] = list(csv.DictReader(text.splitlines()))
        done = found["cleaning-rounds"][0]
        self.assertEqual(
            [done[k] for k in ("Place or job", "Steps left out", "Note")],
            ["Ground toilets", STEPS[0], "'=No water"],
        )
        self.assertEqual(found["cleaning-requests"][0]["Status"], "Open")
        self.assertEqual(found["linen-register"][0]["Pieces"], "4")
        waste = found["medical-waste"][0]
        self.assertEqual(
            (waste["Weight in kg"], waste["Collector"]), ("2.500", "Example Waste")
        )

    def test_sample_data_is_added_once(self):
        seed_housekeeping(opd.fx.main.store)
        before = self.ask(self.a, "settings")
        seed_housekeeping(opd.fx.main.store)
        self.assertEqual(self.ask(self.a, "settings"), before)
        self.assertEqual(len(before["areas"]), 5)
        self.assertEqual(before["workers"][2]["gaps"], ["Tetanus vaccine"])
        self.assertEqual(self.ask(self.h, "linen")["places"][0]["name"], "East ward")


if __name__ == "__main__":
    unittest.main()
