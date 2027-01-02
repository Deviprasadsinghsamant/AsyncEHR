"""Duty rosters, leave, swaps and attendance for one facility."""

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from backend.facilities.directory import DIRECTORY_KEY
from backend.rota import rules
from tests import test_outpatient as opd
from tests import test_pharmacy as shop

SHIFTS = {
    "s1": dict(id="s1", code="M", starts="07:00", ends="15:00", rest=30, call=False),
    "s2": dict(id="s2", code="E", starts="15:00", ends="23:00", rest=30, call=False),
    "s3": dict(id="s3", code="N", starts="23:00", ends="07:00", rest=30, call=False),
    "s4": dict(id="s4", code="C", starts="20:00", ends="08:00", rest=0, call=True),
    "s6": dict(id="s6", code="F", starts="06:00", ends="14:00", rest=30, call=False),
    "s5": dict(id="s5", code="D", starts="09:00", ends="21:00", rest=60, call=False),
}
LIMITS = dict(day=480, week=2880, row=6, gap=600, nights=6, quiet=[6])
NONE = [""] * 7


def found(cells, before=NONE, evenings=True, **limits):
    rows = rules.review(before, cells, SHIFTS, LIMITS | limits, evenings)
    return [(x["kind"], x["day"]) for x in rows]


class Rules(unittest.TestCase):
    def test_hours_and_nights(self):
        self.assertEqual(rules.length(SHIFTS["s3"]), 480)
        self.assertEqual(rules.work(SHIFTS["s1"]), 450)
        self.assertEqual(rules.work(SHIFTS["s4"]), 0)
        whole = dict(SHIFTS["s1"], starts="08:00", ends="08:00", rest=0)
        self.assertEqual(rules.length(whole), 1440)
        self.assertEqual([k for k, x in SHIFTS.items() if rules.night(x)], ["s3"])
        self.assertEqual(
            [k for k, x in SHIFTS.items() if rules.late(x)], ["s2", "s3", "s5"]
        )

    def test_a_usual_week_has_no_problem(self):
        self.assertEqual(found(["s1"] * 6 + ["off"]), [])
        self.assertEqual(found(["s3"] * 5 + ["off", "off"]), [])

    def test_limits(self):
        self.assertEqual(found(["s1"] * 7), [("week", 6), ("row", 6)])
        # The run began in the week before and is told once.
        before = ["off", *["s1"] * 6]
        self.assertEqual(
            found(["s1", "s1", "off", "", "", "", ""], before), [("row", 0)]
        )
        self.assertEqual(found(["s5", *[""] * 6]), [("day", 0)])
        self.assertEqual(found(["s2", "s1", *[""] * 5]), [("gap", 1)])
        # Sunday evening and Monday morning.
        self.assertEqual(found(["s1", *[""] * 6], [*[""] * 6, "s2"]), [("gap", 0)])
        self.assertEqual(found(["s3"] * 3 + [""] * 4, nights=2), [("nights", 2)])
        self.assertEqual(found(["s1", "s2", *[""] * 5], evenings=False), [("late", 1)])

    def test_clash_and_call(self):
        self.assertEqual(found(["s1+s5", *[""] * 6])[0], ("clash", 0))
        # Sunday's night shift ends after Monday's early one begins.
        self.assertEqual(found(["s6", *[""] * 6], [*[""] * 6, "s3"]), [("clash", 0)])
        # Waiting on call is neither work nor a clash.
        self.assertEqual(found(["s1+s4", "s1", *[""] * 5]), [])
        self.assertEqual(found(["s1"] * 5 + ["s4", "s4"]), [])

    def test_gaps_and_quiet_days(self):
        days = rules.week_days("2027-01-04")
        team = dict(need={"s1": 2}, needOff={"s1": 1})
        rows = [["s1"] * 7, ["s1", *[""] * 6]]
        short = rules.gaps(team, rows, days, SHIFTS, LIMITS, {"2027-01-05": "Holiday"})
        self.assertEqual(
            [x["day"] for x in short],
            ["2027-01-06", "2027-01-07", "2027-01-08", "2027-01-09"],
        )

    def people(self, n, **more):
        return [
            dict(id=str(i), name=f"Nurse {i}", usual="", off=[], evenings=True) | more
            for i in range(n)
        ]

    def suggest(self, people, need, before=None, cells=None, away=None, first=0):
        days = rules.week_days("2027-01-04")
        team = dict(need=need, needOff=need)
        ids = [p["id"] for p in people]
        return rules.suggest(
            people,
            {i: list((before or {}).get(i, NONE)) for i in ids},
            {i: list((cells or {}).get(i, NONE)) for i in ids},
            {i: (away or {}).get(i, [False] * 7) for i in ids},
            days,
            team,
            SHIFTS,
            LIMITS,
            {},
            first,
        )

    def test_suggestion_fills_every_shift_within_the_limits(self):
        people = self.people(5)
        plan = self.suggest(people, {"s1": 1, "s2": 1, "s3": 1})
        for i in range(7):
            day = [x[i] for x in plan.values()]
            for key in ("s1", "s2", "s3"):
                self.assertEqual(day.count(key), 1, (i, plan))
        for row in plan.values():
            self.assertEqual(found(row), [])
            self.assertIn("off", row)
        # The same question always has the same answer.
        self.assertEqual(plan, self.suggest(people, {"s1": 1, "s2": 1, "s3": 1}))

    def test_suggestion_respects_what_is_known(self):
        people = self.people(2)
        people[0]["off"] = [0]
        people[1]["evenings"] = False
        cells = {"0": ["", "s1", *[""] * 5]}
        plan = self.suggest(
            people,
            {"s1": 1, "s3": 1},
            cells=cells,
            away={"1": [False, False, True, *[False] * 4]},
            first=0,
        )
        self.assertEqual(plan["0"][0], "off")
        self.assertEqual(plan["0"][1], "s1")
        self.assertNotIn("s3", plan["1"])
        self.assertEqual(plan["1"][2], "")
        # Nobody can take Monday night, so it stays open.
        self.assertEqual([x[0] for x in plan.values()], ["off", "s1"])

    def test_usual(self):
        days = rules.week_days("2027-01-04")
        person = dict(usual="s1", off=[6])
        team = dict(need={"s1": 1}, needOff={})
        row = rules.usual(
            person, ["", "s2", *[""] * 5], days, team, LIMITS, {"2027-01-06": "Holiday"}
        )
        self.assertEqual(row, ["s1", "s2", "off", "s1", "s1", "s1", "off"])


class Rota(unittest.TestCase):
    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board
    saved = shop.Pharmacy.saved

    def setUp(self):
        opd.Outpatient.setUp(self)
        # A Monday morning, so the whole week is still open.
        day = rules.monday(opd.today().date()) + timedelta(days=7)
        self.now = opd.today().replace(
            year=day.year, month=day.month, day=day.day, hour=6, minute=30, second=0
        )
        for mock in (
            patch.object(opd.fx.main, "today", lambda: self.now),
            patch.object(opd.fx.main, "DEMO", True),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        self.week = str(day)
        self.site = self.store.run(lambda get, put: get(DIRECTORY_KEY)["primary"])
        self.n1 = self.login(phone="9000000077")
        self.n2 = self.login(phone="9000000078")
        self.id1, self.id2 = [
            self.ask(c, "home")["staff"]["id"] for c in (self.n1, self.n2)
        ]

    def on(self, n):
        return str(rules.as_day(self.week) + timedelta(days=n))

    def at(self, clock, days=0):
        hour, minute = map(int, clock.split(":"))
        self.now = (self.now + timedelta(days=days)).replace(hour=hour, minute=minute)

    def ask(self, c, action, status=200, **fields):
        return self.send(c, "v2/roster/read", action, status, **fields)

    def act(self, c, action, status=200, **fields):
        return self.send(c, "v2/roster", action, status, **fields)

    def send(self, c, path, action, status, key=None, **fields):
        fields.setdefault("facility", getattr(self, "site", ""))
        return self.post(
            c, path, status, request_id=key or str(uuid4()), action=action, data=fields
        )

    def setup(self, action, status=200, **fields):
        version = self.ask(self.a, "settings")["version"]
        return self.act(self.a, action, status, version=version, **fields)

    def open(self, starter="Three shifts"):
        """Three shifts, and the two nurses in a team of their own."""
        self.setup("start", starter=starter, everyone=True)
        view = self.ask(self.a, "settings")
        self.s = {x["name"]: x["id"] for x in view["shifts"]}
        self.t = {x["name"]: x["id"] for x in view["teams"]}
        self.k = {x["name"]: x["id"] for x in view["kinds"]}
        self.team = self.t["Nursing"]

    def view(self, c=None, **fields):
        fields.setdefault("week", self.week)
        fields.setdefault("team", self.team)
        return self.ask(c or self.a, "week", **fields)

    def plan(self, rows, status=200, c=None, publish=True, **fields):
        fields = dict(week=self.week, team=self.team) | fields
        version = self.view(**fields)["version"]
        known = {"M": "Morning", "E": "Evening", "N": "Night"}
        cells = {
            pid: [
                "+".join(self.s[known[y]] for y in x.split("+"))
                if x not in ("", "off")
                else x
                for x in row
            ]
            for pid, row in rows.items()
        }
        found = self.act(
            c or self.a, "cells", status, version=version, rows=cells, **fields
        )
        if publish and status == 200:
            self.publish(**fields)
        return found

    def publish(self, status=200, c=None, **fields):
        fields = dict(week=self.week, team=self.team) | fields
        version = self.view(**fields)["version"]
        return self.act(c or self.a, "publish", status, version=version, **fields)

    def cells(self, pid, c=None, **fields):
        names = {v: k[0] for k, v in self.s.items()}
        row = next(x for x in self.view(c, **fields)["rows"] if x["id"] == pid)
        return [
            "+".join(names[y] for y in x.split("+")) if x not in ("", "off") else x
            for x in row["cells"]
        ]

    def tasks(self, c):
        found = c.get(opd.BASE + "v2/actions").json()["items"]
        return sorted(x["title"] for x in found if x["kind"] == "roster")

    # Setting up

    def test_set_up_and_access(self):
        self.assertFalse(self.ask(self.n1, "desk")["ready"])
        self.ask(self.n1, "week", 409)
        self.ask(self.n1, "settings", 403)
        self.act(self.n1, "start", 403, version=0, starter="Three shifts")
        self.open()
        view = self.ask(self.a, "settings")
        self.assertEqual(
            [(x["code"], x["starts"], x["ends"]) for x in view["shifts"]],
            [("M", "07:00", "15:00"), ("E", "15:00", "23:00"), ("N", "23:00", "07:00")],
        )
        self.assertEqual(view["spare"], [])
        self.assertIn(self.id1, [x["id"] for x in view["people"]])
        self.assertTrue(self.ask(self.n1, "desk")["listed"])
        # A second start, an old screen and a name in use are refused.
        self.setup("start", 409, starter="Three shifts")
        self.act(self.a, "shift", 409, version=0, name="X", code="X")
        shift = dict(code="M", starts="08:00", ends="14:00", rest=0)
        self.setup("shift", 409, name="Short", **shift)
        self.setup("shift", 422, name="Short", **(shift | dict(code="S", rest=600)))
        self.setup("shift", name="Short", **(shift | dict(code="sh")))
        self.setup("team", 409, name="nursing")
        self.setup("team", 409, id=self.team, name="Nursing", retire=True)

    def test_a_shift_may_start_at_any_minute(self):
        self.open()
        self.setup(
            "shift",
            name="School clinic",
            code="S",
            starts="08:40",
            ends="13:10",
            rest=0,
            call=False,
        )
        view = self.view()
        row = next(x for x in view["shifts"] if x["name"] == "School clinic")
        self.assertEqual(row["minutes"], 270)
        self.act(
            self.a,
            "cells",
            week=self.week,
            team=self.team,
            version=view["version"],
            rows={self.id1: [row["id"], *[""] * 6]},
        )
        self.publish()
        self.at("08:55")
        people = self.ask(self.n1, "now")["people"]
        # Doctors with outpatient hours are on duty too.
        found = {x["id"]: x["until"] for x in people}
        self.assertEqual(found[self.id1], "13:10")

    def test_people_without_a_login(self):
        self.open()
        self.setup("add", team=self.team, names=["Asha Example", "Babu Example"])
        self.setup("add", 409, team=self.team, names=["asha example"])
        self.setup("add", 409, team=self.team, members=[self.id1])
        row = next(
            x
            for x in self.ask(self.a, "settings")["people"]
            if x["name"] == "Asha Example"
        )
        self.assertFalse(row["login"])
        self.setup(
            "person",
            id=row["id"],
            name="Asha Sample",
            team=self.team,
            code="E-7",
            off=[6],
            usual=self.s["Morning"],
            evenings=False,
        )
        self.setup("person", 409, id=self.id1, team=self.team, code="e-7")
        self.setup("person", 422, id=self.id1, team=self.team, off=[1, 1])
        self.assertIn("Asha Sample", [x["name"] for x in self.view()["rows"]])
        self.setup(
            "person", id=row["id"], name="Asha Sample", team=self.team, retire=True
        )
        self.assertNotIn("Asha Sample", [x["name"] for x in self.view()["rows"]])

    def test_a_roster_lead_plans_only_their_teams(self):
        self.open()
        self.plan({self.id1: ["M"] * 5 + ["off", "off"]}, 403, c=self.n1, publish=False)
        through = self.on(30)
        self.setup("lead", member=self.id1, through=through, teams=[self.team])
        self.assertEqual(self.ask(self.n1, "desk")["rights"], ["lead", "see"])
        self.plan({self.id2: ["M"] * 5 + ["off", "off"]}, c=self.n1, publish=False)
        self.publish(c=self.n1)
        self.ask(self.n1, "settings", 403)
        other = self.t["Doctors"]
        self.act(
            self.n1, "fill", 403, week=self.week, team=other, version=0, mode="usual"
        )
        self.at("06:30", days=31)
        self.assertEqual(self.ask(self.n1, "desk")["rights"], ["see"])

    # Planning

    def test_staff_see_only_what_is_published(self):
        self.open()
        row = ["M", "M", "M", "M", "M", "off", "off"]
        self.plan({self.id1: row}, publish=False)
        self.assertEqual(self.view(self.n1)["rows"], [])
        self.assertNotIn("problems", self.view(self.n1))
        self.assertFalse(any(x["shifts"] for x in self.ask(self.n1, "mine")["days"]))
        self.publish()
        self.assertEqual(self.cells(self.id1, self.n2), row)
        mine = self.ask(self.n1, "mine")
        self.assertEqual([x["name"] for x in mine["days"][0]["shifts"]], ["Morning"])
        self.assertTrue(mine["days"][5]["off"])
        # A later change stays private until it is published, and is then logged.
        self.plan({self.id1: ["E", *row[1:]]}, publish=False)
        self.assertEqual(self.cells(self.id1, self.n2), row)
        self.assertTrue(self.view()["changed"])
        self.publish()
        log = self.view()["log"]
        self.assertEqual([(x["was"], x["now"]) for x in log], [("Morning", "Evening")])
        self.assertFalse(self.view()["changed"])
        # Going back to the published week.
        self.plan({self.id1: ["N", *row[1:]]}, publish=False)
        version = self.view()["version"]
        place = dict(week=self.week, team=self.team)
        self.act(self.a, "revert", 409, version=version - 1, **place)
        self.act(self.a, "revert", version=version, **place)
        self.assertEqual(self.cells(self.id1), ["E", *row[1:]])

    def test_overlap_stops_publishing_and_limits_do_not(self):
        self.open()
        self.setup(
            "shift", name="Long", code="L", starts="09:00", ends="21:00", rest=60
        )
        long = self.ask(self.a, "settings")["shifts"]
        self.s["Long"] = next(x["id"] for x in long if x["name"] == "Long")
        version = self.view()["version"]
        cell = self.s["Morning"] + "+" + self.s["Long"]
        place = dict(week=self.week, team=self.team)
        self.act(
            self.a,
            "cells",
            version=version,
            rows={self.id1: [cell, *[""] * 6]},
            **place,
        )
        self.assertEqual(self.view()["problems"][0]["kind"], "clash")
        self.publish(409)
        self.plan({self.id1: ["M"] * 7})
        self.assertEqual({x["kind"] for x in self.view()["problems"]}, {"week", "row"})

    def test_past_days_do_not_change(self):
        self.open()
        self.plan({self.id1: ["M"] * 5 + ["off", "off"]})
        self.at("06:30", days=2)
        # A new time for the shift applies from now on.
        self.setup(
            "shift",
            id=self.s["Morning"],
            name="Morning",
            code="M",
            starts="08:00",
            ends="16:00",
            rest=30,
        )
        self.plan({self.id1: ["E"] * 5 + ["off", "off"]})
        days = self.ask(self.n1, "mine", week=self.week)["days"]
        self.assertEqual(
            [[y["starts"] for y in x["shifts"]] for x in days[:5]],
            [["07:00"], ["07:00"], ["15:00"], ["15:00"], ["15:00"]],
        )
        # The planner sees the earlier times too, but cannot plan with them.
        view = self.view()
        row = next(x for x in view["rows"] if x["id"] == self.id1)
        times = {x["id"]: (x["starts"], x["old"]) for x in view["shifts"]}
        self.assertEqual(
            [times[x] for x in row["cells"][:3]],
            [("07:00", True), ("07:00", True), ("15:00", False)],
        )
        self.assertEqual(row["minutes"], 5 * 450)
        self.at("06:30", days=5)
        version = view["version"]
        place = dict(week=self.week, team=self.team)
        rows = {self.id1: [""] * 7}
        self.act(self.a, "cells", 409, version=version, rows=rows, **place)

    def test_copy_rotate_and_fill(self):
        self.open()
        self.plan(
            {self.id1: ["M"] * 5 + ["off", "off"], self.id2: ["N"] * 5 + ["off", "off"]}
        )
        turn = [self.s[x] for x in ("Morning", "Evening", "Night")]
        place = dict(week=self.week, team=self.team)
        self.act(self.a, "copy", 422, weeks=2, turn=turn[:1], **place)
        self.act(self.a, "copy", weeks=2, turn=turn, **place)
        later = [self.on(7), self.on(14)]
        self.assertEqual([self.cells(self.id1, week=x)[0] for x in later], ["E", "N"])
        self.assertEqual([self.cells(self.id2, week=x)[0] for x in later], ["M", "E"])
        # A second copy leaves planned days alone unless told otherwise.
        self.act(self.a, "copy", weeks=1, **place)
        self.assertEqual(self.cells(self.id1, week=later[0])[0], "E")
        self.act(self.a, "copy", weeks=1, replace=True, **place)
        self.assertEqual(self.cells(self.id1, week=later[0])[0], "M")
        # Usual shifts fill the empty days of another week.
        fourth = self.on(21)
        fields = dict(week=fourth, team=self.team, version=0)
        self.act(self.a, "fill", 409, mode="usual", **fields)
        self.setup(
            "person", id=self.id1, team=self.team, usual=self.s["Morning"], off=[6]
        )
        self.act(self.a, "fill", mode="usual", **fields)
        self.assertEqual(self.cells(self.id1, week=fourth), ["M"] * 6 + ["off"])
        # And the other nurse fills what the team still needs.
        need = {self.s["Morning"]: 1, self.s["Evening"]: 1}
        self.setup("team", id=self.team, name="Nursing", need=need, needOff={})
        self.assertEqual(len(self.view(week=fourth)["gaps"]), 6)
        self.act(self.a, "fill", mode="needed", week=fourth, team=self.team, version=1)
        self.assertEqual(self.cells(self.id2, week=fourth), ["E"] * 6 + ["off"])
        self.assertEqual(self.view(week=fourth)["gaps"], [])

    def test_changing_team_moves_the_duties(self):
        self.open()
        self.plan({self.id1: ["M"] * 5 + ["off", "off"]})
        other = self.t["Doctors"]
        self.setup("person", id=self.id1, team=other)
        self.assertTrue(self.view()["changed"])
        self.plan({self.id1: ["E"] * 5 + ["off", "off"]}, team=other)
        self.assertEqual([x["id"] for x in self.view(self.n2)["rows"]], [])
        self.assertEqual(self.cells(self.id1, self.n2, team=other)[0], "E")

    # Leave

    def leave(self, c, first, last=None, status=200, kind="Casual leave", **fields):
        return self.act(
            c,
            "leave-ask",
            status,
            leave=self.k[kind],
            **{
                "from": self.on(first),
                "through": self.on(first if last is None else last),
            },
            **fields,
        )

    def test_leave_from_request_to_cover(self):
        self.open()
        need = {self.s["Morning"]: 1}
        self.setup("team", id=self.team, name="Nursing", need=need, needOff={})
        self.setup(
            "kind", id=self.k["Casual leave"], name="Casual leave", days=12, paid=True
        )
        self.plan(
            {
                self.id1: ["M"] * 5 + ["off", "off"],
                self.id2: ["off"] + ["E"] * 5 + ["off"],
            }
        )
        found = self.leave(self.n1, 0, 1, note="Family function")
        self.assertEqual(found["state"], "Asked")
        self.leave(self.n1, 1, 3, status=409)
        self.assertEqual(self.tasks(self.a), ["Leave request"])
        # A colleague cannot see or answer it.
        self.ask(self.n2, "requests", 403)
        self.ask(self.n2, "leave", 403, person=self.id1)
        self.act(self.n2, "leave-decide", 403, id=found["id"], ok=True)
        weighed = self.ask(self.a, "weigh", id=found["id"])
        self.assertEqual(
            [x["date"] for x in weighed["uncovered"]], [self.on(0), self.on(1)]
        )
        self.assertEqual(weighed["balance"]["left"], 12)
        self.act(self.a, "leave-decide", 422, id=found["id"], ok=False)
        done = self.act(self.a, "leave-decide", id=found["id"], ok=True)
        self.assertEqual(done["uncovered"], 2)
        self.act(self.a, "leave-decide", 409, id=found["id"], ok=True)
        mine = self.ask(self.n1, "mine")
        self.assertEqual(mine["days"][0]["leave"], "Casual leave")
        balance = next(x for x in mine["balances"] if x["name"] == "Casual leave")
        self.assertEqual((balance["used"], balance["left"]), (2, 10))
        # Colleagues see that someone is away, and not why.
        row = next(x for x in self.view(self.n2)["rows"] if x["id"] == self.id1)
        self.assertEqual(row["leave"][0], "On leave")
        self.assertEqual(
            [x["day"] for x in self.view()["gaps"] if x["day"] < self.on(2)],
            [self.on(0), self.on(1)],
        )
        # The team is asked. One colleague takes Monday, which was a day off.
        covers = [x for x in self.ask(self.n2, "mine")["open"] if x["kind"] == "cover"]
        self.assertEqual(len(covers), 2)
        # The person on leave is not asked to cover their own shift.
        mine = self.ask(self.n1, "mine")["open"]
        self.assertEqual([x for x in mine if x["kind"] == "cover"], [])
        self.act(self.n1, "cover-offer", 409, id=covers[0]["id"], ok=True)
        self.act(self.a, "cover-give", 409, id=covers[0]["id"], person=self.id2)
        self.act(self.n2, "cover-offer", id=covers[0]["id"], ok=True)
        self.act(self.a, "cover-give", id=covers[0]["id"], person=self.id2)
        self.assertEqual(self.cells(self.id2, self.n1)[0], "M")
        # Coming back early restores the shift and closes the open request.
        row = self.ask(self.a, "leave", person=self.id1)["rows"][0]
        self.act(
            self.a,
            "leave-cancel",
            person=self.id1,
            id=row["id"],
            year=self.ask(self.a, "leave", person=self.id1)["year"],
            last=self.on(0),
        )
        self.assertEqual(
            [x for x in self.ask(self.a, "requests")["open"] if x["kind"] == "cover"],
            [],
        )
        mine = self.ask(self.n1, "mine")
        self.assertEqual([bool(x["leave"]) for x in mine["days"][:2]], [True, False])
        balance = next(x for x in mine["balances"] if x["name"] == "Casual leave")
        self.assertEqual(balance["used"], 1)

    def test_days_off_half_days_and_balances(self):
        self.open()
        self.setup("person", id=self.id1, team=self.team, off=[6])
        self.setup("holiday", date=self.on(4), name="Founding day")
        year = self.ask(self.n1, "leave")["year"]
        self.leave(self.n1, 3, 7)
        rows = self.ask(self.n1, "leave")["rows"]
        self.assertEqual(rows[0]["days"], 3)
        self.leave(self.n1, 4, status=409)
        self.leave(self.n1, 1, 2, status=422, half="first")
        self.leave(self.n1, 1, half="first")
        self.act(self.n1, "leave-cancel", id=rows[0]["id"], year=year)
        self.assertEqual(
            {x["state"] for x in self.ask(self.n1, "leave")["rows"]},
            {"Withdrawn", "Asked"},
        )
        self.act(
            self.n1, "leave-credit", 403, leave=self.k["Earned leave"], days=2, note="x"
        )
        for days in (5, -0.5):
            self.act(
                self.a,
                "leave-credit",
                person=self.id1,
                leave=self.k["Earned leave"],
                days=days,
                note="Opening balance",
            )
        view = self.ask(self.n1, "leave")
        earned = next(x for x in view["balances"] if x["name"] == "Earned leave")
        self.assertEqual((earned["given"], earned["left"]), (4.5, 4.5))
        casual = next(x for x in view["balances"] if x["name"] == "Casual leave")
        self.assertEqual((casual["given"], casual["waiting"]), (None, 0.5))

    def test_the_manager_records_leave_and_may_approve_their_own(self):
        self.open()
        self.assertEqual(self.leave(self.a, 2, 2, person=self.id1)["state"], "Approved")
        found = self.leave(self.a, 3)
        self.assertEqual(found["state"], "Asked")
        self.act(self.a, "leave-decide", id=found["id"], ok=True)
        self.setup("lead", member=self.id1, through=self.on(60), teams=[])
        found = self.leave(self.n1, 4)
        self.act(self.n1, "leave-decide", 403, id=found["id"], ok=True)

    def test_a_doctors_leave_closes_outpatient_duties(self):
        self.open()
        lane = next(x for x in self.board(self.desk)["lanes"] if x["state"] == "Active")
        pid = next(
            x["id"]
            for x in self.ask(self.a, "settings")["people"]
            if x["name"] == lane["dentist"]
        )
        view = self.view(team=self.t["Doctors"])
        row = next(x for x in view["rows"] if x["id"] == pid)
        self.assertEqual(row["duty"][0][0]["opens"], lane["opens"])
        self.leave(self.a, 0, 0, person=pid, approve=True)
        again = {x["id"]: x["state"] for x in self.board(self.desk)["lanes"]}
        self.assertEqual(again[lane["id"]], "On leave")
        view = self.ask(self.a, "leave", person=pid)
        row = view["rows"][0]
        self.act(self.a, "leave-cancel", person=pid, id=row["id"], year=view["year"])
        again = {x["id"]: x["state"] for x in self.board(self.desk)["lanes"]}
        self.assertEqual(again[lane["id"]], "Active")
        # Booked patients must be moved first, and only those on the days of leave.
        book = dict(
            action="book",
            version=0,
            assignment=lane["id"],
            time="11:00",
            name="Booked Example",
            phone="9000000111",
        )

        def reserve(day, status=200):
            revision = self.board(self.desk)["directoryRevision"]
            fields = dict(book, request_id=str(uuid4()), directoryRevision=revision)
            return self.post(self.desk, "command", status, day=self.on(day), **fields)

        reserve(1)
        answer = self.leave(self.a, 1, 1, status=409, person=pid, approve=True)
        self.assertIn(self.on(1), answer["detail"])
        self.leave(self.a, 2, 3, person=pid, approve=True)
        reserve(3, 409)
        self.leave(self.a, 0, 0, person=pid, approve=True, half="second")
        again = {x["id"]: x["state"] for x in self.board(self.desk)["lanes"]}
        self.assertEqual(again[lane["id"]], "Active")

    # Swaps

    def test_one_person_at_two_facilities(self):
        """Duties at the other facility count when a roster is published."""
        self.open()
        self.plan({self.id1: ["M", "", "", "", "", "", ""]})
        first, team = self.site, self.team
        plan = self.a.get(opd.BASE + "v2/directory").json()
        item = dict(kind="facility", name="Satellite")
        self.post(
            self.a,
            "v2/directory",
            action="save",
            request_id=str(uuid4()),
            revision=plan["revision"],
            item=item,
        )
        plan = self.a.get(opd.BASE + "v2/directory").json()
        self.site = next(x["id"] for x in plan["items"] if x.get("name") == "Satellite")
        self.open()
        rows = {self.id1: ["M", "M", "", "", "", "", ""]}
        self.plan(rows, publish=False)
        found = self.view()["problems"]
        self.assertEqual([(x["kind"], x["day"]) for x in found], [("clash", 0)])
        self.assertIn("Also on duty at", found[0]["text"])
        self.publish(409)
        self.plan({self.id1: ["E", "M", "", "", "", "", ""]})
        self.site, self.team = first, team
        self.assertEqual(self.cells(self.id1)[0], "M")

    def test_swap(self):
        self.open()
        self.plan(
            {
                self.id1: ["M", "M", "M", "M", "M", "off", "off"],
                self.id2: ["E", "E", "off", "E", "E", "E", "off"],
            }
        )
        give = dict(date=self.on(2), shift=self.s["Morning"], to=self.id2)
        take = dict(date=self.on(5), shift=self.s["Evening"])
        self.act(self.n1, "swap-ask", 409, **(give | dict(date=self.on(5))))
        key = self.act(self.n1, "swap-ask", take=take, **give)["id"]
        self.act(self.n1, "swap-ask", 409, take=take, **give)
        self.assertEqual(self.tasks(self.n2), ["A colleague asks you to swap"])
        self.act(self.a, "swap-decide", 409, id=key, ok=True)
        self.act(self.n1, "swap-answer", 403, id=key, ok=True)
        self.act(self.n2, "swap-answer", id=key, ok=True)
        self.assertEqual(self.cells(self.id1, self.n2)[2], "M")
        self.assertIn("Approve a shift swap", self.tasks(self.a))
        self.assertIn("problems", self.ask(self.a, "weigh", id=key))
        self.act(self.a, "swap-decide", id=key, ok=True)
        self.assertEqual(
            self.cells(self.id1, self.n2), ["M", "M", "", "M", "M", "E", "off"]
        )
        self.assertEqual(self.cells(self.id2, self.n1)[2], "M")
        self.assertEqual(self.ask(self.n1, "mine")["done"][0]["state"], "Done")
        self.assertEqual(len(self.view()["log"]), 4)
        self.assertFalse(self.view()["changed"])

    def test_a_swap_that_overlaps_or_is_late_is_refused(self):
        self.open()
        self.plan({self.id1: ["M", "M", *[""] * 5], self.id2: ["M", "E", *[""] * 5]})
        give = dict(date=self.on(0), shift=self.s["Morning"], to=self.id2)
        self.act(self.n1, "swap-ask", 409, **give)
        give["date"] = self.on(1)
        key = self.act(self.n1, "swap-ask", **give)["id"]
        self.at("07:30", days=1)
        self.act(self.n2, "swap-answer", 409, id=key, ok=True)
        self.act(self.n2, "swap-answer", id=key, ok=False)
        # Without the lead's approval, the answer of the colleague is enough.
        self.setup(
            "limits",
            day=480,
            week=2880,
            row=6,
            gap=600,
            nights=6,
            grace=15,
            quiet=[6],
            sign=True,
            approve=False,
            year=1,
        )
        self.plan({self.id1: ["", "", "M", *[""] * 4]})
        give["date"] = self.on(2)
        key = self.act(self.n1, "swap-ask", **give)["id"]
        self.act(self.n2, "swap-answer", id=key, ok=True)
        self.assertEqual(self.cells(self.id2, self.n1)[2], "M")

    # Attendance

    def test_sign_in_and_out(self):
        self.open()
        self.plan({self.id1: ["M", "N", "off", *[""] * 4], self.id2: ["M", *[""] * 6]})
        self.at("07:20")
        self.assertEqual(self.act(self.n1, "sign-in")["at"], "07:20")
        self.act(self.n1, "sign-in", 409)
        self.assertTrue(self.ask(self.n1, "mine")["sign"]["signed"])
        rows = {x["id"]: x for x in self.ask(self.a, "day")["rows"]}
        self.assertEqual(
            (rows[self.id1]["state"], rows[self.id1]["late"]), ("On duty", 20)
        )
        self.assertEqual(rows[self.id2]["state"], "Not recorded")
        self.at("15:30")
        self.act(self.n1, "sign-out")
        self.act(self.n1, "sign-out", 409)
        row = {x["id"]: x for x in self.ask(self.a, "day")["rows"]}[self.id1]
        self.assertEqual((row["state"], row["worked"]), ("Late", 490 - 30))
        # A night shift stays with the day it began, even when someone is late.
        self.at("00:30", days=2)
        self.assertEqual(self.act(self.n1, "sign-in")["day"], self.on(1))
        self.at("07:10")
        self.assertEqual(self.act(self.n1, "sign-out")["day"], self.on(1))
        rows = {x["id"]: x for x in self.ask(self.a, "day", date=self.on(1))["rows"]}
        self.assertTrue(rows[self.id1]["night"])
        self.assertEqual(rows[self.id1]["times"], [dict(start="00:30", end="07:10")])

    def test_a_lead_records_and_corrects(self):
        self.open()
        self.plan({self.id1: ["M"] * 5 + [""] * 2, self.id2: ["M"] * 5 + [""] * 2})
        self.at("16:00")
        day = self.on(0)
        times = [dict(start="07:00", end="15:00")]
        self.act(self.n1, "mark", 403, person=self.id2, date=day, times=times)
        self.act(self.a, "mark", person=self.id1, date=day, absent=True)
        self.act(self.a, "mark", 422, person=self.id1, date=day, times=times)
        self.act(
            self.a,
            "mark",
            422,
            person=self.id2,
            date=day,
            times=[dict(start="07:00", end="18:00")],
        )
        self.act(self.a, "mark", 422, person=self.id2, date=self.on(1), times=times)
        self.act(
            self.a, "mark", person=self.id1, date=day, times=times, note="Was here"
        )
        row = {x["id"]: x for x in self.ask(self.a, "day")["rows"]}[self.id1]
        self.assertEqual((row["state"], row["log"][0]["was"]), ("Present", "Absent"))
        self.assertEqual(
            self.act(self.a, "mark-all", date=day, team=self.team)["count"], 1
        )
        self.act(self.a, "mark-all", 409, date=day, team=self.team)
        # People do not come on the quarter hour.
        odd = [dict(start="07:20", end="12:05"), dict(start="12:40", end="15:10")]
        self.act(self.a, "mark", person=self.id1, date=day, times=odd, note="Gate book")
        row = {x["id"]: x for x in self.ask(self.a, "day")["rows"]}[self.id1]
        self.assertEqual((row["state"], row["late"], row["worked"]), ("Late", 20, 405))
        self.assertEqual([(x["began"], x["over"]) for x in row["plan"]], [(True, True)])
        month = self.ask(self.a, "month", month=day[:7])
        rows = {x["id"]: x for x in month["rows"]}
        self.assertEqual(
            [rows[self.id2][k] for k in ("planned", "present", "worked", "missing")],
            [1, 1, 450, 0],
        )
        # A clinic may prefer that only leads record attendance.
        self.setup(
            "limits",
            day=480,
            week=2880,
            row=6,
            gap=600,
            nights=6,
            grace=15,
            quiet=[6],
            sign=False,
            year=1,
        )
        self.act(self.n1, "sign-in", 403)
        self.assertIsNone(self.ask(self.n1, "mine")["sign"])

    def test_who_is_on_duty_now(self):
        self.open()
        self.setup(
            "shift",
            name="On call",
            code="C",
            starts="20:00",
            ends="08:00",
            rest=0,
            call=True,
        )
        self.s["Call"] = next(
            x["id"] for x in self.ask(self.a, "settings")["shifts"] if x["call"]
        )
        self.setup("person", id=self.id2, team=self.team, phone="98450 00000")
        version = self.view()["version"]
        rows = {
            self.id1: [self.s["Night"], *[""] * 6],
            self.id2: [self.s["Call"], *[""] * 6],
        }
        self.act(
            self.a, "cells", version=version, rows=rows, week=self.week, team=self.team
        )
        self.publish()
        self.at("06:00", days=1)
        people = self.ask(self.n1, "now")["people"]
        # Doctors with consulting hours now are listed too.
        people = [x for x in people if x["team"] != "Outpatients"]
        self.assertEqual(
            [(x["id"], x["call"], x["phone"]) for x in people],
            [(self.id1, False, ""), (self.id2, True, "98450 00000")],
        )

    def test_reminder_to_publish_next_week(self):
        self.open()
        self.plan({self.id1: ["M"] * 5 + ["off", "off"]})
        self.assertEqual(self.tasks(self.a), [])
        self.at("10:00", days=3)
        self.assertEqual(self.tasks(self.a), ["Publish next week's roster"])
        self.plan({self.id1: ["M"] * 5 + ["off", "off"]}, week=self.on(7))
        self.assertEqual(self.tasks(self.a), [])

    def test_switched_off(self):
        self.open()
        self.plan({self.id1: ["M"] * 5 + ["off", "off"]})
        self.at("07:00")
        self.act(self.n1, "sign-in")
        with patch.dict("os.environ", DISABLED_FEATURES="facility.roster"):
            self.setup("team", 403, name="Another")
            self.leave(self.n1, 2, status=403)
            self.act(self.n1, "sign-out")
            self.assertFalse(self.ask(self.n1, "desk")["enabled"])

    def test_a_repeated_request_changes_nothing(self):
        self.open()
        key = str(uuid4())
        fields = dict(
            leave=self.k["Sick leave"], **{"from": self.on(1), "through": self.on(1)}
        )
        one = self.act(self.n1, "leave-ask", key=key, **fields)
        self.assertEqual(self.act(self.n1, "leave-ask", key=key, **fields), one)
        self.assertEqual(len(self.ask(self.n1, "leave")["rows"]), 1)


if __name__ == "__main__":
    unittest.main()
