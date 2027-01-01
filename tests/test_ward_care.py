"""Lines and catheters, isolation, hospital infections, diet orders and meals."""

import unittest
from datetime import timedelta

from backend.wards import infection
from tests import test_wards


class WardCare(test_wards.Wards):
    locals().update({k: None for k in dir(test_wards.Wards) if k.startswith("test_")})

    def at(self, days=0, **clock):
        """A time relative to the ward's own clock."""
        moment = self.now + timedelta(days=days)
        return moment.replace(**clock).isoformat() if clock else moment.isoformat()

    def later(self, days):
        self.now += timedelta(days=days)

    def care(self, c, action, status=200, ward=None, **fields):
        row = self.detail(self.r, ward)
        version = dict(id=row["id"], version=row["revision"])
        return self.send(c, action, version, ward, status, **fields)

    def rates(self, ward=None):
        months = self.read(self.n, "infection", ward=ward or self.east)["months"]
        return {
            m["month"]: {x["device"]: x for x in m["rows"] if x["device"]}
            for m in months
        }

    def test_midnights_belong_to_the_day_that_ended(self):
        count = infection.midnights
        self.assertEqual(count("2027-01-01T08:00", "2027-01-01T23:59"), {})
        self.assertEqual(
            count("2027-01-30T23:00", "2027-02-02T01:00"), {"2027-01": 2, "2027-02": 1}
        )

    def test_device_days_and_infection(self):
        # Keep the whole stay inside one month, away from its end.
        self.now = self.now.replace(day=1) + timedelta(days=32)
        self.now = self.now.replace(day=3)
        month = str(self.now.date())[:7]
        self.r = self.admit(1)
        self.care(self.relief, "device-in", 403, kind="Ventilator", start=self.at())
        self.care(self.n, "device-in", 422, kind="Stethoscope", start=self.at())
        self.care(self.n, "device-in", 409, kind="Ventilator", start=self.at(1))
        self.care(self.n, "device-in", kind="Ventilator", start=self.at(hour=8))
        wrong = self.detail(self.r)["devices"]
        self.care(self.n, "device-out", device=next(iter(wrong)), mistake=True)
        self.assertEqual(self.detail(self.r)["devices"], {})
        self.care(
            self.n, "device-in", kind="Urinary catheter", start=self.at(), site="16 Fr"
        )
        catheter = next(iter(self.detail(self.r)["devices"]))
        case = dict(
            kind="Urine infection from a catheter",
            organism="E. coli",
            basis="Fever, positive culture",
        )
        # Too early: the catheter has been in for one day.
        self.later(1)
        self.care(self.b, "infection", 409, onset=self.at()[:10], **case)
        self.later(2)
        self.assertEqual(self.rates()[month]["Urinary catheter"]["days"], 3)
        self.care(self.n, "infection", 403, onset=self.at()[:10], **case)
        self.care(self.b, "infection", onset=self.at()[:10], **case)
        self.care(self.b, "infection", 409, onset=self.at()[:10], **case)
        line = dict(case, kind="Bloodstream infection from a central line")
        self.care(self.b, "infection", 409, onset=self.at()[:10], **line)
        row = self.rates()[month]["Urinary catheter"]
        self.assertEqual((row["cases"], row["days"], row["rate"]), (1, 3, 333.3))

        # The manager gets it as an incident, with the ward and the germ.
        item = next(iter(self.detail(self.r)["infections"].values()))
        entry = self.store.run(lambda get, put: get("safety-" + item["incident"]))
        self.assertEqual(
            (entry["category"], entry["place"]), ("Infection", "East ward")
        )
        self.assertIn("E. coli", entry["text"])

        self.care(self.n, "device-out", 409, device=catheter, end=self.at(1))
        self.care(self.n, "device-out", device=catheter, end=self.at())
        self.care(self.n, "device-out", 409, device=catheter, end=self.at())
        self.later(2)
        self.assertEqual(self.rates()[month]["Urinary catheter"]["days"], 3)
        self.care(
            self.b,
            "withdraw-infection",
            infection=item["id"],
            reason="Culture grew skin germs",
        )
        self.assertEqual(self.rates()[month]["Urinary catheter"]["cases"], 0)

    def test_days_follow_the_patient_to_another_ward(self):
        self.now = (self.now.replace(day=1) + timedelta(days=32)).replace(day=3)
        month = str(self.now.date())[:7]
        self.r = self.admit(1)
        self.care(self.n, "device-in", kind="Central line", start=self.at())
        self.care(self.n, "isolate", kind="Contact", reason="Resistant germ")
        self.later(2)
        bed = self.beds()[0]
        self.assertEqual(bed["state"], "Occupied")
        self.care(
            self.b,
            "transfer",
            target=self.west,
            sourceVersion=bed["version"],
            reason="Closer care",
            summary="Example",
            **self.team,
        )
        # The receiving ward does not count the patient before the move.
        self.assertEqual(self.rates(self.west)[month]["Central line"]["days"], 0)
        r = self.send(self.b, "accept", self.row(self.west), self.west)
        r = self.send(
            self.n,
            "hold",
            r,
            self.west,
            minutes=10,
            **self.bed(self.beds(self.west)[0]),
        )
        self.send(
            self.n,
            "move",
            r,
            self.west,
            summary="Example",
            suitability="Verified",
            sourceVersion=bed["version"],
            **self.identity(self.r, self.west),
            **self.bed(self.beds(self.west)[0]),
        )
        self.assertIn("isolation", self.reason(self.east))
        self.later(3)
        self.assertEqual(self.rates()[month]["Central line"]["days"], 2)
        self.assertEqual(self.rates(self.west)[month]["Central line"]["days"], 3)
        # An infection the day after the move belongs to the ward they came from.
        self.care(
            self.b,
            "infection",
            ward=self.west,
            kind="Bloodstream infection from a central line",
            onset=self.at(-2)[:10],
            basis="Positive culture",
        )
        self.assertEqual(self.rates()[month]["Central line"]["cases"], 1)
        self.assertEqual(self.rates(self.west)[month]["Central line"]["cases"], 0)

    def row(self, ward):
        x = self.detail(self.r, ward)
        return dict(id=x["id"], version=x["revision"])

    def reason(self, ward):
        w = self.store.run(lambda get, put: get("ward-" + ward))
        return next(b["reason"] for b in w["beds"].values() if b["state"] == "Cleaning")

    def test_reception_sees_isolation_only(self):
        self.r = self.admit(1)
        self.care(self.n, "device-in", kind="Ventilator", start=self.at())
        self.care(self.n, "isolate", kind="Airborne", reason="Suspected measles")
        census = self.read(self.desk, "census", ward=self.east)
        (row,) = census["queue"]
        self.assertEqual(row["isolation"], "Airborne")
        self.assertNotIn("devices", row)
        self.assertNotIn("measles", str(census))
        seen = self.read(self.desk, "detail", ward=self.east, id=self.r["id"])
        self.assertNotIn("devices", seen)
        self.read(self.desk, "infection", 403, ward=self.east)
        self.read(
            self.desk, "meals", 403, ward=self.east, day=self.at()[:10], meal="Lunch"
        )
        self.care(self.n, "end-isolation", reason="Test was negative")
        self.care(self.n, "end-isolation", 409, reason="Again")

    def test_diet_and_meals(self):
        self.r = self.admit(1)
        today = self.at()[:10]
        lunch = dict(ward=self.east, day=today, meal="Lunch")

        def tray(**fields):
            (ward,) = self.read(self.n, "meals", **dict(lunch, **fields))["wards"]
            return ward["rows"][0]

        def serve(status=200, result="Served", **fields):
            data = dict(lunch, entries={self.r["id"]: dict(status=result)}, **fields)
            ward = data.pop("ward")
            return self.send(self.n, "meals", None, ward, status, **data)

        self.assertEqual(tray()["stop"], "No diet order")
        serve(409)
        diet = dict(type="Soft", food="Jain", needs=["Diabetic"], allergies="Peanut")
        self.care(self.n, "diet", 422, **dict(diet, allergies=""))
        self.care(self.n, "diet", 422, **dict(diet, needs=["Sweet"]))
        self.care(self.n, "diet", 422, **dict(diet, type="Nil by mouth"))
        # A planned fast stops lunch but not breakfast.
        fast = self.at(hour=10)
        self.care(self.n, "diet", 422, **diet, nilFrom=fast)
        self.care(self.n, "diet", **diet, nilFrom=fast, note="Before surgery")
        self.assertEqual(tray(meal="Breakfast")["stop"], "")
        self.assertEqual(tray()["stop"], "Nil by mouth from 10:00")
        serve(409)
        serve(result="Not served")
        self.care(self.n, "diet", **diet, fluid=1500)
        self.assertEqual(tray()["diet"]["allergies"], "Peanut")
        serve()
        self.assertEqual(tray()["status"], "Served")
        self.assertEqual(self.detail(self.r)["care"]["meals"][0]["meal"], "Lunch")
        future = dict(day=self.at(1)[:10])
        self.assertEqual(tray(**future)["stop"], "")
        self.send(
            self.n,
            "meals",
            status=409,
            meal="Lunch",
            entries={self.r["id"]: dict(status="Served")},
            **future,
        )
        wards = self.read(self.n, "meals", all=True, **lunch)["wards"]
        self.assertEqual(len(wards), 2)


if __name__ == "__main__":
    unittest.main()
