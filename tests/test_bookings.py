"""Scan and test times: daily limits, the earliest offer, and patient confirmation."""

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from backend.auth.staff import staff_key
from backend.clinical.records import Batch
from backend.facilities.directory import DIRECTORY_KEY
from backend.notifications import reminders
from backend.operations import slots
from backend.scheduling.queue import today
from tests import test_operations as ops
from tests import test_outpatient as opd

HOURS = dict(weekdays=list(range(7)), opens="09:00", closes="12:00", minutes=30)
SAFE = dict(pregnancy="No")


class Bookings(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    command = opd.Outpatient.command
    order = ops.Operations.order
    api = ops.Operations.api

    def setUp(self):
        self.now = today().replace(hour=9, minute=40, second=0, microsecond=0)
        clock = patch.object(opd.fx.main, "today", lambda: self.now)
        ops.Operations.setUp(self)
        clock.start()
        self.addCleanup(clock.stop)

        def manager(get, put):
            team = get("org-staff")
            for a in team.values():
                if a["role"] == "Dentist":
                    a["directoryScope"] = "*"
            put("org-staff", team)
            plan = get(DIRECTORY_KEY)
            # The ward example data uses the real clock.
            plan["wardPilot"] = False
            put(DIRECTORY_KEY, plan)

        self.store.run(manager)

    def scope(self, value):
        """What the dentist manages."""

        def save(get, put):
            key = staff_key("9000000000")
            put(key, dict(get(key), directoryScope=value))

        self.store.run(save)

    def slot(self, c, action, status=200, read=False, key=None, **fields):
        return self.post(
            c,
            "v2/bookings" + ("/read" if read else ""),
            status,
            request_id=key or str(uuid4()),
            action=action,
            data=dict(facility=self.site, **fields),
        )

    def room(self, status=200, **fields):
        revision = self.slot(self.a, "setup", read=True)["revision"]
        data = dict(
            HOURS,
            name="X-ray room",
            category="Imaging",
            modality="X-ray",
            limit=3,
            urgent=1,
            revision=revision,
        )
        data.update(fields)
        return self.slot(self.a, "room", status, **data)

    def patient(self, name, phone, tests=("Chest X-ray",), **details):
        """A new visit with signed orders, so each patient is separate."""

        def step(client, action, **fields):
            version = self.board(self.desk, self.second)["version"]
            return self.command(client, action, self.second, version, **fields)

        step(self.b, "finish", id=self.t["record"])
        self.t = step(self.desk, "walkin", name=name, phone=phone)
        self.pid = self.t["patient"]
        step(self.b, "start", id=self.t["record"])
        return self.order(
            list(tests),
            [
                dict(name=t, category="Imaging", **details)
                for t in tests
                if "X-ray" in t
            ],
        )

    def offer(self, order, c=None, **extra):
        return self.slot(c or self.desk, "offer", read=True, id=order, **extra)

    def book(self, order, start=None, status=200, c=None, **extra):
        found = self.offer(order, c)
        first = found["earliest"]
        data = dict(
            id=order,
            revision=found["order"]["revision"],
            room=first["room"],
            start=start or first["start"],
            confirmed=True,
        )
        data.update(extra)
        return self.slot(c or self.desk, "book", status, **data)

    def at(self, day, time):
        return f"{self.now.date() + timedelta(days=day)}T{time}:00"

    def test_room_must_have_the_right_machine(self):
        first = self.order(["Chest X-ray"], [dict(name="Chest X-ray")])[0]
        self.room(name="MRI room", modality="MRI")
        self.assertEqual(self.slot(self.desk, "desk", read=True)["waiting"], [])
        self.slot(self.desk, "offer", 404, read=True, id=first)
        room = self.room()["id"]
        found = self.offer(first)
        self.assertEqual([r["id"] for r in found["rooms"]], [room])
        # Even when a manager lists an MRI under another room, the implant is asked about.
        row = dict(category="Imaging", name="MRI brain", booking=dict(modality="X-ray"))
        self.assertEqual(slots.questions(row), ("pregnancy", "implant", "contrast"))

    def test_full_day_moves_to_the_next(self):
        first = self.order(["Chest X-ray"], [dict(name="Chest X-ray")])[0]
        self.assertEqual(self.slot(self.desk, "desk", read=True)["waiting"], [])
        self.slot(self.desk, "offer", 404, read=True, id=first)
        room = self.room()["id"]
        # The order that was already waiting is listed as soon as the room exists.
        waiting = self.slot(self.desk, "desk", read=True)["waiting"]
        self.assertEqual([r["id"] for r in waiting], [first])

        found = self.offer(first)
        # 9:30 has gone, so 10:00 is next. One of three places is kept for urgent tests.
        self.assertEqual(found["earliest"]["start"], self.at(0, "10:00"))
        self.assertEqual(found["days"][0]["left"], 2)
        # Nothing is booked until the patient agrees.
        self.book(first, status=422, confirmed=False)
        key = str(uuid4())
        saved = self.book(first, key=key)
        self.assertEqual(saved["booking"]["start"], self.at(0, "10:00"))
        self.assertEqual(self.slot(self.desk, "desk", read=True)["waiting"], [])

        second = self.patient("Second person", "9000000121")[0]
        self.book(second, start=self.at(0, "10:00"), status=409)
        self.assertEqual(self.offer(second)["earliest"]["start"], self.at(0, "10:30"))
        self.book(second)

        third = self.patient("Third person", "9000000122")[0]
        found = self.offer(third)
        self.assertEqual(
            found["days"][0],
            dict(day=self.at(0, "")[:10], booked=2, limit=3, left=0, state="Full"),
        )
        self.assertEqual(found["earliest"]["start"], self.at(1, "09:00"))
        self.book(third, start=self.at(0, "11:00"), status=409)
        self.book(third)
        # The place kept for urgent tests is still free today.
        day = self.slot(self.desk, "day", read=True, day=self.day)["rooms"][0]
        self.assertEqual((day["booked"], day["left"], day["kept"]), (2, 0, 1))
        urgent = self.patient("Urgent person", "9000000123", priority="Urgent")[0]
        self.assertEqual(self.offer(urgent)["earliest"]["start"], self.at(0, "11:00"))
        self.book(urgent)
        late = self.patient("Late person", "9000000124", priority="Urgent")[0]
        self.assertEqual(
            self.offer(late)["earliest"]["start"][:10], self.at(1, "")[:10]
        )
        # Reception cannot pass the limit. The operator can, with a reason.
        fit = dict(room=room, fit=True, reason="Emergency referral")
        self.book(late, status=403, **fit)
        self.book(late, c=self.scan, **fit)
        day = self.slot(self.desk, "day", read=True, day=self.day)["rooms"][0]
        self.assertEqual((day["booked"], day["left"]), (4, 0))
        self.assertEqual(day["items"][0]["label"], "Late person")

        # Cancelling gives the place back and returns the order to the waiting list.
        self.change(second, "free", 422)
        self.change(second, "free", reason="Patient asked")
        self.change(late, "free", reason="Not needed now", c=self.scan)
        self.assertEqual(
            [r["id"] for r in self.slot(self.desk, "desk", read=True)["waiting"]],
            [late, second],
        )

    def change(self, order, action, status=200, c=None, **extra):
        c = c or self.desk
        revision = self.offer(order, c)["order"]["revision"]
        return self.slot(c, action, status, id=order, revision=revision, **extra)

    def test_arrival_queue_and_safety(self):
        room = self.room(urgent=0)["id"]
        order = self.order(["Chest X-ray"], [dict(name="Chest X-ray")])[0]
        self.book(order)
        portal = self.store.run(lambda get, put: get("patient-" + self.pid))
        self.assertEqual(portal["testSlots"][order]["start"], self.at(0, "10:00"))
        self.assertEqual(self.mine(), dict(arrived=False))
        self.change(order, "arrive", 409)
        self.change(order, "arrive", 422, answers=dict(pregnancy="Maybe"))
        self.change(order, "arrive", answers=dict(pregnancy="Not sure"))
        line = self.slot(self.desk, "day", read=True, day=self.day)["rooms"][0]
        self.assertEqual(line["waiting"], 1)
        self.assertEqual(
            {k: line["items"][0][k] for k in ("token", "position", "state", "hold")},
            dict(token=1, position=1, state="Arrived", hold=True),
        )
        self.assertEqual(self.mine(), dict(arrived=True, position=1))
        self.assertEqual(self.mine(live=False), {})

        def step(action, status=200, **fields):
            row = self.api(self.scan, "order", read=True, id=order)
            return self.api(
                self.scan, action, status, id=order, revision=row["revision"], **fields
            )

        step("accept", queue="Imaging")
        perform = dict(
            study="S1",
            identity=self.pid[-6:].upper(),
            patient=self.pid,
            site="Chest",
            side="Not applicable",
        )
        step("perform", 409, **perform)
        actions = self.api_actions(self.b)
        self.assertIn("Clear safety answers before the test", actions)
        self.change(order, "clear", 403, reason="Reviewed")
        doctor = self.board(self.b)["staff"]["id"]
        self.change(
            order, "clear", 409, c=self.scan, reason="By phone", doctor="0" * 32
        )
        self.change(order, "clear", c=self.scan, reason="By phone", doctor=doctor)
        step("perform", 422, **dict(perform, side=""))
        # An arrived patient may go in before the booked time.
        step("perform", **perform)
        line = self.slot(self.desk, "day", read=True, day=self.day)["rooms"][0]
        self.assertEqual((line["done"], line["waiting"]), (1, 0))
        portal = self.store.run(lambda get, put: get("patient-" + self.pid))
        self.assertEqual(portal["testSlots"], {})
        self.change(order, "free", 403, reason="Too late")
        self.assertEqual(room, line["id"])

    def mine(self, live=True):
        """The queue part of what this patient sees in their own portal."""

        def view(get, put):
            tx = Batch(get)
            return slots.upcoming(tx, tx.get("patient-" + self.pid), self.now, live)

        (line,) = self.store.run(view)
        self.assertNotIn("list", line)
        return {k: line[k] for k in ("arrived", "position") if k in line}

    def test_reminder_a_day_before(self):
        self.room(urgent=0)
        order = self.order(["Chest X-ray"], [dict(name="Chest X-ray")])[0]
        tomorrow = self.at(1, "10:30")
        self.book(order, tomorrow)

        def device(get, put):
            put(
                reminders.DEVICES,
                dict(
                    phone=dict(
                        token="t" * 30,
                        owner="account",
                        role="Patient",
                        target=self.pid,
                        auth="portal-x",
                        session="s",
                        quiet=False,
                        until=int(self.now.timestamp()) + 9 * 86400,
                    )
                ),
            )

        self.store.run(device)

        def due(now):
            def scan(get, put):
                tx, box = Batch(get), {}
                reminders.collect(tx, now, box, tx.get(reminders.DEVICES))
                return list(box.values())

            return self.store.run(scan)

        self.assertEqual(due(self.now), [])
        early = self.now + timedelta(hours=2)
        (job,) = due(early)
        self.assertEqual((job["kind"], job["scheduled"]), ("reminder", True))
        # Moving or cancelling the test also moves or cancels its reminder.
        self.book(order, self.at(2, "09:00"))
        self.assertEqual(due(early), [])
        self.assertEqual(len(due(early + timedelta(days=1))), 1)
        self.change(order, "free", reason="Patient asked")
        self.assertEqual(due(early + timedelta(days=1)), [])

    def api_actions(self, c):
        r = c.get(opd.BASE + "v2/actions")
        self.assertEqual(r.status_code, 200, r.text)
        return [x["title"] for x in r.json()["items"]]

    def test_patient_refuses_or_waits(self):
        self.room()
        order = self.order(["Chest X-ray"], [dict(name="Chest X-ray")])[0]
        self.assertIn("Offer a time for tests", self.api_actions(self.desk))
        later = str(self.now.date() + timedelta(days=2))
        self.change(order, "later", due=later, reason="Will ask family")
        self.assertNotIn("Offer a time for tests", self.api_actions(self.desk))
        self.assertEqual(
            self.slot(self.desk, "desk", read=True)["waiting"][0]["callBack"], later
        )
        self.change(order, "refuse", reason="Cost")
        self.assertEqual(self.slot(self.desk, "desk", read=True)["waiting"], [])
        self.assertIn("Patient refused the test · decide", self.api_actions(self.b))
        row = self.api(self.b, "order", read=True, id=order)
        self.assertIn("offer-again", row["actions"])
        self.api(self.b, "offer-again", id=order, revision=row["revision"])
        self.assertEqual(len(self.slot(self.desk, "desk", read=True)["waiting"]), 1)

    def test_breakdown_lists_patients_to_move(self):
        room = self.room()["id"]
        order = self.order(["Chest X-ray"], [dict(name="Chest X-ray")])[0]
        self.book(order, answers=SAFE)
        shut = dict(room=room, reason="Machine fault")
        shut["from"] = self.day
        self.slot(self.desk, "close-room", 403, **shut)
        self.slot(self.lab, "close-room", 403, **shut)
        self.assertEqual(self.slot(self.scan, "close-room", **shut)["affected"], 1)
        desk = self.slot(self.desk, "desk", read=True)
        self.assertEqual(desk["displaced"][0]["reason"], "Machine fault")
        self.assertIn("Give patients a new test time", self.api_actions(self.desk))
        found = self.offer(order)
        self.assertEqual(found["days"][0]["state"], "Closed")
        self.assertEqual(found["earliest"]["start"], self.at(1, "09:00"))
        moved = self.book(order)
        self.assertEqual(moved["booking"]["start"], self.at(1, "09:00"))
        self.assertEqual(self.slot(self.desk, "desk", read=True)["displaced"], [])
        self.assertEqual(
            self.slot(self.desk, "day", read=True, day=self.day)["rooms"][0]["booked"],
            0,
        )

    def test_rooms_and_access(self):
        self.slot(self.desk, "setup", 403, read=True)
        self.slot(self.desk, "desk", read=True, id="0" * 32)
        self.slot(self.cash, "home", 403, read=True)
        self.slot(self.verify, "home", 403, read=True)
        self.room(422, limit=7)
        self.room(422, limit=3, urgent=3)
        self.room(422, pause=["08:00", "09:30"])
        self.room(422, services=["CBC"])
        room = self.room(services=["XR"])["id"]
        self.room(409)
        counter = self.room(
            name="Blood counter", category="Laboratory", modality="Laboratory"
        )["id"]
        lab, scan = self.order(
            ["Complete blood count", "Chest X-ray"],
            [dict(name="Chest X-ray", category="Imaging")],
        )
        # Each operator sees only their own kind of test.
        self.assertEqual(
            [r["id"] for r in self.slot(self.lab, "desk", read=True)["waiting"]], [lab]
        )
        self.slot(self.lab, "offer", 403, read=True, id=scan)
        self.scope("")
        self.slot(self.a, "offer", 403, read=True, id=scan)
        self.book(lab)
        # The same patient cannot be in two places at once.
        self.book(scan, status=409)
        self.book(scan, start=self.at(0, "10:30"))
        rooms = self.slot(self.lab, "day", read=True, day=self.day)["rooms"]
        self.assertEqual([r["id"] for r in rooms], [counter])
        # Another doctor sees that the time is taken, not whose it is.
        other = self.slot(self.a, "day", read=True, day=self.day)["rooms"]
        self.assertTrue(other[0]["items"][0]["hidden"])
        self.assertNotIn("Test person", str(other))
        # A doctor who also manages the clinic works the front desk.
        self.scope("*")
        self.slot(self.a, "offer", read=True, id=scan)
        other = self.slot(self.a, "day", read=True, day=self.day)["rooms"]
        self.assertIn("Test person", str(other))
        # A lab booking never blocks sample collection.
        row = self.api(self.lab, "order", read=True, id=lab)
        self.api(self.lab, "accept", id=lab, revision=row["revision"], queue="Lab")
        self.api(
            self.lab,
            "collect",
            id=lab,
            revision=row["revision"] + 1,
            identity=self.pid[-6:].upper(),
            patient=self.pid,
            accession="A1",
        )
        rooms = self.slot(self.lab, "day", read=True, day=self.day)["rooms"]
        self.assertEqual(rooms[0]["done"], 1)
        # The typed-in scanner name is no longer accepted once a room exists.
        row = self.api(self.scan, "order", read=True, id=scan)
        self.assertTrue(row["rooms"])
        self.api(self.b, "cancel", id=scan, revision=row["revision"], reason="Changed")
        rooms = self.slot(self.scan, "day", read=True, day=self.day)["rooms"]
        self.assertEqual((rooms[0]["id"], rooms[0]["booked"]), (room, 0))

        def off(get, put):
            plan = get(DIRECTORY_KEY)
            plan["operations"][self.site]["enabled"] = False
            put(DIRECTORY_KEY, plan)

        self.store.run(off)
        self.slot(self.desk, "desk", 409, read=True)


if __name__ == "__main__":
    unittest.main()
