"""Run the API suites against a local, disposable Firestore process with no Google login."""

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from backend.infrastructure.storage import CloudStore


class IsolatedCloudStore(CloudStore):
    """Each test owns a unique root, including tenant-scoped document keys."""

    def __init__(self, _):
        if not os.environ.get("FIRESTORE_EMULATOR_HOST", "").startswith("127.0.0.1:"):
            raise RuntimeError("A loopback emulator is required")
        super().__init__("demo-asyncclinic", uuid4().hex)

    def ref(self, key):
        if isinstance(key, tuple):
            tenant, name = key
            return self.docs.document(tenant).collection("records").document(name)
        return super().ref(key)


PHASES = [
    "facilities",
    "outpatient",
    "display",
    "clinical_phase",
    "private",
    "operations",
    "bookings",
    "transfers",
    "safety",
    "library",
    "implants",
    "packages",
    "pharmacy",
    "housekeeping",
    "rota",
    "wards",
    "ward_care",
    "inpatient_continuity",
    "expansion",
    "rollout",
    "actions",
    "workflow",
    "registration",
    "visit_summary",
    "reconciliation",
    "partner_review",
    "interoperability",
    "clinical_quality",
    "business",
    "support",
    "features",
    "showcase",
    "jobs",
]
LEGACY = ["clinic", "records", "notifications", "pilot", "continuity", "organisation"]


def check_emulator():
    jars = list(
        (Path.home() / ".cache/firebase/emulators").glob(
            "cloud-firestore-emulator-*.jar"
        )
    )
    if not jars:
        raise SystemExit("Install the local Firebase Firestore emulator first.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    os.environ["FIRESTORE_EMULATOR_HOST"] = f"127.0.0.1:{port}"
    os.environ["NO_PROXY"] = "localhost,127.0.0.1"
    with tempfile.TemporaryDirectory() as folder:
        process = subprocess.Popen(
            [
                "java",
                "-jar",
                str(sorted(jars)[-1]),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=folder,
        )
        try:
            for _ in range(150):
                if process.poll() is not None:
                    raise SystemExit("Local Firestore emulator failed to start.")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                        break
                except OSError:
                    time.sleep(0.2)
            else:
                raise SystemExit("Local Firestore emulator timed out.")
            from backend import (
                demo_housekeeping,
                demo_outpatient,
                demo_pharmacy,
                demo_roster,
            )
            from backend.wards import rollout
            from tests import (
                test_clinic,
                test_facilities,
                test_jobs,
                test_outpatient,
                test_records,
                test_showcase,
            )

            store = IsolatedCloudStore

            with (
                patch("backend.demo.LocalStore", store),
                patch.object(test_clinic, "LocalStore", store),
                patch.object(test_records, "LocalStore", store),
                patch.object(test_facilities, "LocalStore", store),
                patch.object(test_outpatient, "LocalStore", store),
                patch.object(test_showcase, "LocalStore", store),
                patch.object(test_jobs, "LocalStore", store),
                patch.object(demo_outpatient, "LocalStore", store),
                patch.object(demo_pharmacy, "LocalStore", store),
                patch.object(demo_housekeeping, "LocalStore", store),
                patch.object(demo_roster, "LocalStore", store),
                patch.object(rollout, "LocalStore", store),
            ):
                if "--load" in sys.argv:
                    from tests.emulator_load import run

                    return run()
                suite = unittest.defaultTestLoader.loadTestsFromNames(
                    [
                        "tests.test_" + name
                        for name in (
                            ["pharmacy"]
                            if "--pharmacy" in sys.argv
                            else ["housekeeping"]
                            if "--housekeeping" in sys.argv
                            else ["rota"]
                            if "--roster" in sys.argv
                            else ["showcase"]
                            if "--showcase" in sys.argv
                            else ["jobs", "organisation"]
                            if "--jobs" in sys.argv
                            else ["clinical_quality"]
                            if "--quality" in sys.argv
                            else ["interoperability"]
                            if "--interop" in sys.argv
                            else ["partner_review"]
                            if "--pilot" in sys.argv
                            else ["reconciliation"]
                            if "--reconciliation" in sys.argv
                            else ["visit_summary"]
                            if "--summary" in sys.argv
                            else ["registration"]
                            if "--registration" in sys.argv
                            else ["workflow", "actions", "operations", "notifications"]
                            if "--workflow" in sys.argv
                            else PHASES
                            if "--phases" in sys.argv
                            else LEGACY + PHASES
                        )
                    ]
                )
                result = unittest.TextTestRunner(verbosity=2).run(suite)
                if not result.wasSuccessful():
                    raise SystemExit(1)
        finally:
            process.terminate()
            process.wait(timeout=15)


if __name__ == "__main__":
    check_emulator()
