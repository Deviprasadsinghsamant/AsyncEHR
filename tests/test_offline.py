"""Offline archive set verification never needs live project access."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import InvalidToken

from operations import offline
from operations.recovery import archive


class Offline(unittest.TestCase):
    def test_complete_drill_and_missing_or_changed_scope(self):
        secret = uuid4().hex
        with TemporaryDirectory() as temp:
            root = Path(temp) / "set"

            def export(name):
                with patch(
                    "operations.recovery.records",
                    return_value={"fixture": {"value": "synthetic private marker"}},
                ):
                    return archive(None, offline.PROJECT + "/" + name, secret)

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
