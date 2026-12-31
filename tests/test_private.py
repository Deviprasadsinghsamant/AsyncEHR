"""Private notes stay with their author. Uses fictional data only."""

import unittest
from uuid import uuid4

from backend.facilities.bootstrap import stable
from backend.facilities.directory import DIRECTORY_KEY
from tests import test_outpatient as opd

SECRET = "Fictional private detail"


class PrivateNotes(unittest.TestCase):
    """`a` is the dentist, `b` the doctor who writes the notes, `desk` is reception."""

    login = opd.Outpatient.login
    post = opd.Outpatient.post
    board = opd.Outpatient.board

    def setUp(self):
        opd.Outpatient.setUp(self)
        self.addCleanup(setattr, opd.fx.main, "DEMO", opd.fx.main.DEMO)
        opd.fx.main.DEMO = True
        self.author = self.b.cookies["clinic-" + opd.CODE].partition(".")[0]

        def convert(get, put):
            plan = get(DIRECTORY_KEY)
            self.service = plan["items"][self.second]["service"]
            item = plan["items"][self.service]
            self.facility = item["facility"]
            item["specialty"] = stable(opd.CODE, "specialty/Mental health")
            put(DIRECTORY_KEY, plan)
            put(self.author, dict(get(self.author), directoryScope="*"))

        self.store.run(convert)
        self.post(
            self.b,
            "v2/clinical-config",
            action="publish",
            request_id=str(uuid4()),
            data=dict(
                service=self.service,
                revision=1,
                enabled=True,
                detailed=True,
                voice=False,
                testsFirst=False,
            ),
        )
        t = self.move(self.desk, "walkin", 0, name="Example Care", phone="9000000107")
        self.patient, self.visit = t["patient"], t["record"]
        self.move(self.b, "start", 1, id=self.visit)

    def get(self, client, path, status=200):
        res = client.get(opd.BASE + "v2/" + path)
        self.assertEqual(res.status_code, status, res.text)
        return res.json()

    def move(self, client, action, version, lane=None, **extra):
        return self.post(
            client,
            "command",
            request_id=str(uuid4()),
            day=self.day,
            action=action,
            assignment=lane or self.second,
            directoryRevision=2,
            version=version,
            **extra,
        )

    def act(self, action, status=200, **data):
        path = "encounters/" + self.visit
        return self.post(
            self.b,
            "v2/" + path + "/actions",
            status,
            patient=self.patient,
            version=self.get(self.b, path)["chart"]["version"],
            action=action,
            request_id=str(uuid4()),
            data=data,
        )

    def sign(self):
        saved = self.act(
            "save",
            complaint="Example",
            previousDraft="",
            templateRevision=2,
            specialtyFields={"mentalShared": "Shared detail", "mentalPrivate": SECRET},
        )
        self.act(
            "sign", previousDraft=saved["draft"], draft=saved["draft"], reviewed=True
        )

    def records(self):
        found = {}

        def read(get, put):
            found["timeline"] = get("patient-" + self.patient)["timeline"]
            for meta in found["timeline"]:
                found[meta["kind"]] = (meta, get("document-" + meta["id"]))

        self.store.run(read)
        return found

    def history(self, action="timeline", status=200, client=None, **data):
        write = action.startswith("private-")
        return self.post(
            client or self.a,
            "v2/history" if write else "v2/history/read",
            status,
            action=action,
            request_id=str(uuid4()),
            data=dict(source="queue", lane=self.first, id=self.other, **data),
        )

    def colleague(self):
        """The dentist now has the same patient in their own queue."""
        self.move(self.b, "finish", 2, id=self.visit)
        t = self.move(
            self.desk,
            "walkin",
            0,
            lane=self.first,
            name="Example Care",
            phone="9000000107",
            chart=self.patient,
        )
        self.assertEqual(t["patient"], self.patient)
        self.other = t["record"]

    def test_notes_are_separate_and_locked(self):
        self.sign()
        found = self.records()
        for kind, value in found.items():
            if kind not in ("timeline", "Private notes"):
                self.assertNotIn(SECRET, str(value), kind)
        self.assertNotIn(SECRET, str(found["timeline"]))
        self.assertIn("Shared detail", str(found["Visit"]))
        meta, doc = found["Private notes"]
        self.assertIn(SECRET, str(doc))
        self.assertFalse(meta["released"])
        self.act("release", 403, id=meta["id"], release=True)
        self.assertIn(SECRET, str(self.act("document", id=meta["id"])))
        # The shared visit shows no gap where a private answer was removed.
        self.assertNotIn(
            "mentalPrivate", found["Visit"][1]["content"]["signedForm"]["order"]
        )

        self.colleague()
        rows = {m["kind"]: m for m in self.history()["timeline"]}
        self.assertTrue(rows["Private notes"]["locked"])
        self.assertNotIn("allowed", rows["Private notes"])
        self.history("document", 403, document=meta["id"])
        # Reception never sees that the notes exist.
        view = self.post(
            self.desk,
            "care",
            action="view",
            patient=self.patient,
            version=0,
            request_id=str(uuid4()),
            data={},
        )
        self.assertNotIn("Private notes", str(view))

    def test_emergency_access_is_explained_and_reviewed(self):
        self.sign()
        note = self.records()["Private notes"][0]["id"]
        self.colleague()
        self.history("private-share", 403, note=note, to=self.patient, through=self.day)
        self.history("private-open", 422, note=note, reason="Need it")
        self.history("private-open", note=note, reason="Fictional urgent safety check")
        doc = self.history("document", document=note)
        self.assertIn(SECRET, str(doc))
        for field in ("allowed", "opened", "colleagues"):
            self.assertNotIn(field, doc)
        self.history("private-open", 409, note=note, reason="Fictional second attempt")

        work = self.get(self.b, "actions")["items"]
        alert = next(x for x in work if x["kind"] == "private")
        self.assertIn("Fictional urgent safety check", alert["detail"])
        body = dict(request_id=str(uuid4()), action="private-reviewed")
        self.post(self.a, "v2/history", 409, data={"key": alert["id"]}, **body)
        self.post(self.b, "v2/history", data={"key": alert["id"]}, **body)
        kinds = [x["kind"] for x in self.get(self.b, "actions")["items"]]
        self.assertNotIn("private", kinds)

        # Emergency access ends with the day.
        def yesterday(get, put):
            p = get("patient-" + self.patient)
            for m in p["timeline"]:
                for grant in m.get("allowed", {}).values():
                    grant["through"] = "2001-01-01"
            put("patient-" + self.patient, p)

        self.store.run(yesterday)
        self.history("document", 403, document=note)

    def test_author_shares_corrects_and_stops(self):
        self.sign()
        note = self.records()["Private notes"][0]["id"]
        doc = self.act("document", id=note)
        colleague = next(
            x["value"] for x in doc["colleagues"] if "Dentist" in x["label"]
        )
        self.act("private-share", 422, id=note, to=colleague, through="2001-01-01")
        self.act("private-share", 422, id=note, to=self.patient, through=self.day)
        self.act("private-share", id=note, to=colleague, through=self.day)
        self.act("correct", id=note, reason=SECRET + " corrected")
        self.colleague()
        rows = self.history()["timeline"]
        fix = next(m for m in rows if m["kind"] == "Addendum")
        self.assertIn(SECRET, str(self.history("document", document=fix["id"])))
        self.act_after("private-stop", note, colleague)
        kinds = [m["kind"] for m in self.history()["timeline"]]
        self.assertNotIn("Addendum", kinds)
        self.history("document", 403, document=note)
        self.history("document", 403, document=fix["id"])

    def act_after(self, action, note, to):
        def change(get, put):
            from backend.clinical import private
            from backend.clinical.records import Batch, record_key
            from backend.scheduling.queue import today

            tx = Batch(get)
            p = tx.get(record_key(self.patient))
            author = dict(get(self.author), role="Doctor")
            private.change(tx, p, author, action, dict(id=note, to=to), today())
            tx.put(record_key(p["id"]), p)
            tx.flush(put)

        self.store.run(change)

    def test_every_private_heading_is_labelled(self):
        from backend.clinical import forms

        known = {k for name in forms.DETAILED for k in forms.headings(name)}
        self.assertLessEqual(forms.PRIVATE, known)


if __name__ == "__main__":
    unittest.main()
