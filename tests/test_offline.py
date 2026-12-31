"""Offline archive set verification never needs live project access."""

import json
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import InvalidToken

from operations import offline, recovery

SCOPE = "test/example"


def saved(store, scope, password):
    out = BytesIO()
    recovery.archive(store, scope, password, out)
    return out.getvalue()


def reopen(blob, scope, password):
    return recovery.drill(BytesIO(blob), scope, password)


def fixture(rows):
    return patch.object(recovery, "records", lambda store, tenant="": iter(rows))


class Offline(unittest.TestCase):
    def test_complete_drill_and_missing_or_changed_scope(self):
        secret = uuid4().hex
        with TemporaryDirectory() as temp:
            root = Path(temp) / "set"

            def export(name, handle):
                with fixture([("fixture", {"value": "synthetic private marker"})]):
                    recovery.archive(None, offline.PROJECT + "/" + name, secret, handle)

            result = offline.save_set(
                root, [offline.PRIMARY, offline.OWNERS], export, secret
            )
            self.assertEqual(result["namespaces"], 2)
            self.assertEqual(offline.verify(root, secret), result)
            with self.assertRaises(InvalidToken):
                offline.verify(root, uuid4().hex)
            member = root / (offline.PRIMARY + ".acbak")
            self.assertNotIn(b"synthetic private marker", member.read_bytes())
            member.write_bytes(member.read_bytes()[:-5])
            with self.assertRaises(ValueError):
                offline.verify(root, secret)
            with self.assertRaises(FileExistsError):
                offline.save_set(root, [offline.PRIMARY], export, secret)

    def test_more_records_than_the_old_limit(self):
        secret = uuid4().hex
        rows = [(f"audit-{i:06}", {"n": i, "at": "2026-12-31"}) for i in range(25000)]
        with fixture(rows), patch.object(recovery, "PART", 100_000):
            blob = saved(None, SCOPE, secret)
        self.assertEqual(reopen(blob, SCOPE, secret)["records"], 25000)
        lock = recovery.cipher(secret, blob[15:31])
        source = BytesIO(blob[31:])
        parts = list(recovery.unseal(source, lock))
        self.assertGreater(len(parts), 10)
        lines = [json.loads(x) for p in parts[1:-1] for x in p.split(b"\n")]
        self.assertEqual(lines, [list(row) for row in rows])

    def test_damaged_files_are_refused(self):
        secret = uuid4().hex
        rows = [(f"audit-{i}", {"n": i}) for i in range(40)]
        with fixture(rows), patch.object(recovery, "PART", 200):
            blob = saved(None, SCOPE, secret)
        start = len(recovery.HEADER) + recovery.SALT
        parts, at = [], start
        while at < len(blob):
            end = at + 4 + recovery.SIZE.unpack(blob[at : at + 4])[0]
            parts.append(blob[at:end])
            at = end
        self.assertGreater(len(parts), 4)
        head = blob[:start]
        whole = head + b"".join(parts)
        self.assertEqual(reopen(whole, SCOPE, secret)["records"], 40)
        for label, damaged in (
            ("last part missing", parts[:-1]),
            ("middle part missing", parts[:2] + parts[3:]),
            ("parts swapped", [parts[0], parts[2], parts[1], *parts[3:]]),
            ("part repeated", [*parts[:2], parts[1], *parts[2:]]),
            ("only the header", []),
            ("extra data", [*parts, b"x"]),
        ):
            with self.subTest(label), self.assertRaises(ValueError):
                reopen(head + b"".join(damaged), SCOPE, secret)
        for label, damaged in (
            ("cut short", whole[:-9]),
            ("changed byte", whole[:-9] + b"!" + whole[-8:]),
        ):
            with self.subTest(label), self.assertRaises(InvalidToken):
                reopen(damaged, SCOPE, secret)
        with self.assertRaises(ValueError):
            reopen(whole, "test/another", secret)

    def test_stops_before_a_backup_that_would_cost_money(self):
        def clinic(count):
            reads = SimpleNamespace(value=count)
            query = SimpleNamespace(get=lambda: [[reads]])
            return SimpleNamespace(docs=SimpleNamespace(count=lambda: query))

        out = StringIO()
        with redirect_stdout(out):
            recovery.afford(recovery.size(clinic(40000)), False)
            with self.assertRaises(SystemExit):
                recovery.afford(recovery.size(clinic(40001)), False)
            recovery.afford(recovery.size(clinic(90000)), True)
        self.assertIn("40,001 records", out.getvalue())

    def test_unusable_clinics_are_refused(self):
        for rows in ([], [("a", {}), ("a", {})], [("a", ["not a record"])]):
            with self.subTest(rows), fixture(rows), self.assertRaises(ValueError):
                saved(None, SCOPE, uuid4().hex)

    def test_first_format_still_opens(self):
        secret = uuid4().hex
        salt = b"0" * recovery.SALT
        old = dict(scope=SCOPE, created="2026-12-30", data={"audit-1": {"n": 1}})
        old["controls"] = recovery.control_totals(old["data"])
        token = recovery.cipher(secret, salt).encrypt(json.dumps(old).encode())
        result = reopen(recovery.FIRST + salt + token, SCOPE, secret)
        self.assertEqual((result["records"], result["compared"]), (1, True))


if __name__ == "__main__":
    unittest.main()
