"""Pages served by Firebase Hosting must match the app, and clinic data must not be."""

import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import main

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "firebase.json").read_text(encoding="utf8"))["hosting"]
SITE = ROOT / CONFIG["public"]
CLINIC = "/c/org-0123456789ab"
PAGES = (
    "desk",
    "desk/settings",
    "registration",
    "nursing",
    "diagnostics",
    "bookings",
    "transfers",
    "safety",
    "library",
    "pharmacy",
    "housekeeping",
    "roster",
    "billing",
    "activate",
    "care",
    "portal",
    "display",
)


def rules(path):
    return [r for r in CONFIG["headers"] if re.search(r["regex"], path)]


def served(path):
    """Follow Hosting's order: an exact file first, then the first matching rewrite."""
    exact = SITE / (path.lstrip("/") or "index.html")
    if exact.is_file():
        return exact
    for rule in CONFIG["rewrites"]:
        if "regex" not in rule or re.search(rule["regex"], path):
            return (
                SITE / rule["destination"].lstrip("/")
                if "destination" in rule
                else None
            )


class Hosting(unittest.TestCase):
    def setUp(self):
        self.app = TestClient(main.app)

    def test_pages_and_protection_match_the_app(self):
        paths = ["/", "/sw.js", CLINIC + "/"]
        paths += [prefix + "/" + p for prefix in ("", CLINIC) for p in PAGES]
        paths += [
            "/static/" + f.name
            for f in main.WEB.iterdir()
            if f.is_file() and f.suffix != ".html"
        ]
        with patch.object(main, "CLOUD", True):
            for path in paths:
                with self.subTest(path):
                    answer = self.app.get(path)
                    self.assertEqual(answer.status_code, 200)
                    self.assertEqual(served(path).read_bytes(), answer.content)
                    found = rules(path)
                    self.assertEqual(len(found), 1)
                    headers = {h["key"]: h["value"] for h in found[0]["headers"]}
                    self.assertEqual(
                        headers, {k: answer.headers.get(k) for k in headers}
                    )
                    self.assertEqual(len(headers), 7)

    def test_data_and_gated_pages_always_reach_the_app(self):
        for path in (
            "/api/access",
            "/api/board",
            CLINIC + "/api/care",
            "/api/portal/reports/desk",
            "/internal/reminders",
            "/admin",
            "/wards",
            "/hospital",
            CLINIC + "/wards",
            CLINIC + "/admin",
            "/manifest.webmanifest",
            CLINIC + "/manifest.webmanifest",
            CLINIC + "/portal.webmanifest",
            "/c/another/desk",
            CLINIC,
            "/desk/other",
            "/static/missing.js",
        ):
            with self.subTest(path):
                self.assertIsNone(served(path))
                if "/static/" not in path:
                    self.assertEqual(rules(path), [])

    def test_built_page_names_are_not_addresses(self):
        # Opened directly, these files would arrive without the security headers.
        moved = {r["source"]: r["destination"] for r in CONFIG["redirects"]}
        self.assertEqual(set(moved), {"/" + f.name for f in SITE.glob("*.html")})
        for source, page in moved.items():
            self.assertEqual(served(page), SITE / source.lstrip("/"))
            self.assertEqual(len(rules(page)), 1)

    def test_only_built_files_are_published(self):
        names = {str(f.relative_to(SITE).as_posix()) for f in SITE.rglob("*")}
        pages = {n for n in names if "/" not in n}
        self.assertEqual(
            pages,
            {
                "static",
                "index.html",
                "app.html",
                "portal.html",
                "display.html",
                "sw.js",
            },
        )
        self.assertEqual(
            {n for n in names if n.startswith("static/")},
            {"static/" + f.name for f in main.WEB.iterdir() if f.suffix != ".html"},
        )


if __name__ == "__main__":
    unittest.main()
