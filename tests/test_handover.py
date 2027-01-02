"""A leaving clinic receives complete, readable records without any credentials."""

import csv
import hashlib
import json
import unittest
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from backend.clinical.records import Batch
from backend.safety import implants, register
from operations.handover import handover
from operations.recovery import CODE, records
from tests import test_records
from tests.test_implants import item as implant_details
from tests.test_offline import SCOPE, fixture, saved

HARMFUL = '=HYPERLINK("http://example.com")<script>alert(1)</script>'


def table(root, name):
    with (root / (name + ".csv")).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class Handover(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "handover"
        self.secret = uuid4().hex
        case = test_records.RecordTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.test_billing()
        case.test_requested_report()
        self.rows = dict(records(test_records.main.store))
        self.patient = "patient-" + case.pid
        self.uid = case.pid

    def test_rosters_leave_and_attendance(self):
        site, who = uuid4().hex, uuid4().hex
        shifts = {
            "s1": dict(name="Night", starts="23:00", ends="07:00", call=False),
            "s2": dict(name="On call", starts="20:00", ends="08:00", call=True),
        }
        self.rows |= {
            "rota-" + site: dict(
                people={who: dict(name=HARMFUL, code="N-7", team="t1")},
                teams={"t1": dict(name="Nursing")},
                kinds={"k1": dict(name="Casual leave")},
            ),
            f"rota-week-{site}-2026-12-28": dict(
                draft={who: ["s1"] * 7},
                live={
                    "t1": dict(
                        shifts=shifts,
                        people={who: dict(name=HARMFUL, post="Nurse")},
                        cells={who: ["s1", "off", "", "", "", "", "s1+s2"]},
                    )
                },
            ),
            f"rota-own-{site}-{who}-2027": dict(
                rows={
                    "a": {
                        "from": "2027-01-05",
                        "through": "2027-01-06",
                        "leave": "k1",
                        "half": "",
                        "days": 2,
                        "state": "Asked",
                        "note": "Family",
                        "at": "2026-12-30T10:00",
                    }
                }
            ),
            f"rota-day-{site}-2026-12-28": {
                who: dict(
                    times=[dict(a=1380, b=1860)],
                    absent=False,
                    by="Lead",
                    log=[
                        dict(was="Absent", at="2026-12-29", by="Lead", note="Mistake")
                    ],
                )
            },
        }
        self.run_export()
        rows = table(self.root, "duty-roster")
        self.assertEqual(
            [(r["Day"], r["Shift"], r["On call"]) for r in rows],
            [
                ("2026-12-28", "Night", ""),
                ("2026-12-29", "Day off", ""),
                ("2027-01-03", "Night", ""),
                ("2027-01-03", "On call", "Yes"),
            ],
        )
        self.assertEqual({r["Team"] for r in rows}, {"Nursing"})
        self.assertFalse(any(r["Name"].startswith("=") for r in rows))
        leave = table(self.root, "staff-leave")
        self.assertEqual(
            [(r["Leave"], r["Until"], r["Days"], r["Status"]) for r in leave],
            [("Casual leave", "2027-01-06", "2", "Asked")],
        )
        day = table(self.root, "attendance")[0]
        self.assertEqual((day["Came"], day["Left"]), ("23:00", "07:00 next day"))
        self.assertIn("Mistake", day["Corrections"])

    def run_export(self, **options):
        with fixture(list(self.rows.items())):
            blob = saved(None, SCOPE, self.secret)
        return handover(BytesIO(blob), SCOPE, self.secret, self.root, **options)

    def everything(self):
        return "\n".join(
            p.read_text(encoding="utf8") for p in self.root.rglob("*") if p.is_file()
        )

    def test_files_are_complete_and_hold_no_credentials(self):
        self.assertFalse(CODE.fullmatch(SCOPE.partition("/")[2]))
        counts = self.run_export()
        contents = json.loads((self.root / "contents.json").read_text("utf8"))
        self.assertEqual(contents["counts"], counts)
        for name, digest in contents["files"].items():
            found = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
            self.assertEqual(found, digest)
        text = self.everything()
        for key, value in self.rows.items():
            if not key.startswith(("staff-", "portal-")):
                continue
            for field in ("password", "invite", "totp", "session"):
                if value.get(field):
                    self.assertNotIn(value[field], text)
            for session in value.get("sessions", {}):
                self.assertNotIn(session, text)
        self.assertNotIn("argon2", text)
        self.assertIn("staff", contents["leftOut"])
        self.assertEqual(
            {k.removeprefix("document-") for k in self.rows if "document-" in k},
            {d["Document ID"] for d in table(self.root, "documents")},
        )
        sheet = (self.root / "patients" / (self.uid + ".html")).read_text("utf8")
        self.assertIn("data:image/jpeg;base64,", sheet)
        paid = {r["Type"]: r["Amount"] for r in table(self.root, "payments")}
        self.assertEqual(set(paid), {"Invoice", "Receipt", "Credit", "Refund"})
        invoice = next(r for r in self.rows.values() if r.get("kind") == "Invoice")
        self.assertEqual(paid["Invoice"], f"{invoice['content']['total'] / 100:.2f}")

    def test_names_cannot_run_in_a_browser_or_spreadsheet(self):
        self.rows[self.patient]["name"] = HARMFUL
        self.run_export()
        self.assertEqual(table(self.root, "patients")[0]["Name"], "'" + HARMFUL)
        for page in self.root.rglob("*.html"):
            self.assertNotIn("<script>", page.read_text("utf8"))

    def restrict(self):
        p = self.rows[self.patient]
        note = next(m for m in p["timeline"] if m["kind"] == "Quote")
        note["authorOnly"] = "a" * 32
        doc = self.rows["document-" + note["id"]]
        doc["content"]["terms"] = "Synthetic private note"
        case = uuid4().hex
        self.rows["hospital-" + case] = dict(
            id=case, document=note["id"], summary="Synthetic private note"
        )
        self.rows[f"hospital-events-{case}-0"] = {"x": "Synthetic private note"}

    def test_restricted_notes_need_an_explicit_choice(self):
        self.restrict()
        counts = self.run_export()
        self.assertEqual(counts["restricted documents withheld"], 1)
        self.assertNotIn("Synthetic private note", self.everything())
        self.assertIn("Restricted to its author", self.everything())
        self.root = self.root.with_name("approved")
        self.run_export(restricted=True)
        self.assertIn("Synthetic private note", self.everything())

    def test_registers_and_unsigned_private_answers(self):
        now = "2026-01-10T10:00:00+05:30"
        moment = datetime.fromisoformat(now)
        shared = dict(facility="f" * 32, created=now, updated=now, patient=self.uid)
        # Let the registers write their own entries, so the export meets real ones.
        tx = Batch(self.rows.get)
        entry = register.blank(
            register.LEGAL,
            "f" * 32,
            moment,
            category="Road accident",
            status="Police informed",
            urgent=False,
            label=HARMFUL,
            injuries="Synthetic wound",
            patient=self.uid,
        )
        register.save(tx, entry, "Synthetic Doctor", "Opened", moment)
        person = tx.get(self.patient)
        implant = dict(
            implants.fields(implant_details(date="2026-01-09"), moment),
            id="e" * 32,
            number="IM-TEST01",
            facility="f" * 32,
            place="Synthetic Clinic",
            patient=self.uid,
            label=person["name"],
            suffix="EEEEEE",
            status=implants.IN,
            removed="",
            told="",
            at=now,
            revision=0,
            events=[],
            find={},
        )
        implants.save(tx, implant, person, "Synthetic Doctor", "Added", moment)
        tx.flush(self.rows.__setitem__)
        self.rows["transfer-" + "c" * 32] = dict(
            shared,
            id="c" * 32,
            number="TR-TEST01",
            direction="Out",
            kind="Transfer",
            urgency="Urgent",
            status="Arrived",
            hospital="Synthetic Hospital",
            label="Synthetic Person",
            letter=dict(reason="Synthetic reason"),
            events=[],
        )
        self.rows["encounter-" + "d" * 32] = dict(
            id="d" * 32,
            day="2026-01-10",
            draft=dict(
                complaint="Synthetic complaint",
                specialtyFields=dict(
                    mentalPrivate="Synthetic secret", mentalRisk="Synthetic risk"
                ),
            ),
        )
        self.run_export()
        self.assertEqual(
            [(r["Number"], r["Recorded"]) for r in table(self.root, "safety-register")],
            [(entry["number"], now)],
        )
        self.assertEqual(
            [(r["Implant"], r["Lot"]) for r in table(self.root, "implants")],
            [("Example knee joint", "LOT-0042")],
        )
        self.assertEqual(
            [r["Hospital"] for r in table(self.root, "transfers")],
            ["Synthetic Hospital"],
        )
        page = (self.root / "registers.html").read_text("utf8")
        for text in ("Synthetic wound", "Synthetic Doctor", "Synthetic reason"):
            self.assertIn(text, page)
        self.assertNotIn("implant-find-", page)
        self.assertNotIn("<script>", page)
        text = self.everything()
        self.assertIn("Synthetic risk", text)
        self.assertNotIn("Synthetic secret", text)
        self.root = self.root.with_name("approved")
        self.run_export(restricted=True)
        self.assertIn("Synthetic secret", self.everything())

    def test_an_existing_folder_is_never_reused(self):
        self.run_export()
        with self.assertRaises(FileExistsError):
            self.run_export()


if __name__ == "__main__":
    unittest.main()
