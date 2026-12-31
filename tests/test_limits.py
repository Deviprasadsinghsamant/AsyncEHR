"""Request limits are shared fairly between visitors behind Firebase Hosting."""

import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch

from argon2 import PasswordHasher
from starlette.datastructures import Headers

from backend.auth import guard
from backend.auth.staff import hasher

GOOGLE = "66.249.93.7"
EDGE = "151.101.2.9"


def request(*forwarded):
    raw = [(b"x-forwarded-for", v.encode()) for v in forwarded]
    return SimpleNamespace(headers=Headers(raw=raw))


class Limits(unittest.TestCase):
    def test_visitor_address(self):
        for forwarded, expected in (
            (["203.0.113.5"], "203.0.113.5"),
            # A caller of the direct address can only add entries before their own.
            (["198.51.100.1, 203.0.113.5"], "203.0.113.5"),
            (["198.51.100.1", "203.0.113.5"], "203.0.113.5"),
            ([f"{GOOGLE}, 203.0.113.5"], "203.0.113.5"),
            # Through the custom domain, step back over the hosting networks.
            ([f"203.0.113.5, {GOOGLE}"], "203.0.113.5"),
            ([f"198.51.100.1, 203.0.113.5, {GOOGLE}"], "203.0.113.5"),
            ([f"203.0.113.5, {EDGE}, {GOOGLE}"], "203.0.113.5"),
            ([f"198.51.100.1, 203.0.113.5, {EDGE}, {GOOGLE}"], "203.0.113.5"),
            # Hosting networks alone name nobody, so those callers share one limit.
            ([f"{EDGE}, {GOOGLE}"], GOOGLE),
            # An edge address is only skipped when Google delivered the request.
            ([f"203.0.113.5, {EDGE}"], EDGE),
            (["2001:db8:1:2:3:4:5:6"], "2001:db8:1:2::/64"),
            (["::ffff:203.0.113.5"], "203.0.113.5"),
            ([GOOGLE], GOOGLE),
            ([f"nonsense, {GOOGLE}"], GOOGLE),
            (["nonsense"], "unknown"),
            ([], "unknown"),
        ):
            with self.subTest(forwarded):
                self.assertEqual(guard.visitor(request(*forwarded)), expected)

    def test_forwarding_path_is_logged_once_without_addresses(self):
        with patch.object(guard, "paths_seen", set()):
            with self.assertLogs(level="WARNING") as logs:
                for _ in range(3):
                    guard.visitor(request(f"203.0.113.5, {EDGE}, {GOOGLE}"))
        self.assertEqual(
            [r.getMessage() for r in logs.records],
            ["Forwarding path: visitor > edge > google"],
        )

    def test_two_password_checks_at_a_time(self):
        running, most, lock = 0, 0, Lock()

        def slow(self, *args):
            nonlocal running, most
            with lock:
                running += 1
                most = max(most, running)
            time.sleep(0.05)
            with lock:
                running -= 1
            return True

        with (
            patch.object(PasswordHasher, "verify", slow),
            patch.object(PasswordHasher, "hash", slow),
            ThreadPoolExecutor(8) as pool,
        ):
            jobs = [pool.submit(hasher.verify, "a", "b") for _ in range(6)]
            jobs += [pool.submit(hasher.hash, "a") for _ in range(6)]
            self.assertTrue(all(job.result() for job in jobs))
        self.assertEqual(most, 2)

    def test_one_visitor_cannot_use_every_attempt(self):
        limit = guard.Shares(each=3, total=5, seconds=60)
        with patch.object(guard.time, "monotonic", return_value=100) as clock:
            self.assertEqual(
                [limit.permit("a") for _ in range(5)], [True] * 3 + [False] * 2
            )
            self.assertTrue(limit.permit("b"))
            self.assertTrue(limit.permit("c"))
            self.assertFalse(limit.permit("d"))  # The container's own ceiling.
            clock.return_value = 161
            self.assertTrue(limit.permit("a"))
            self.assertEqual(dict(limit.counts), {"a": 1})


if __name__ == "__main__":
    unittest.main()
