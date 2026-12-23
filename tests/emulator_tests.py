"""Run the API suites against a local, disposable Firestore process with no Google login."""

import os
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from backend.infrastructure.storage import CloudStore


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
            from tests import test_clinic, test_records

            def store(_):
                return CloudStore("demo-asyncclinic", uuid4().hex)

            with (
                patch.object(test_clinic, "LocalStore", store),
                patch.object(test_records, "LocalStore", store),
            ):
                suite = unittest.defaultTestLoader.loadTestsFromNames(
                    [
                        "tests.test_clinic",
                        "tests.test_records",
                        "tests.test_notifications",
                        "tests.test_pilot",
                        "tests.test_continuity",
                        "tests.test_organisation",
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
