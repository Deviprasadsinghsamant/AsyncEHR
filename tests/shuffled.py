"""Run the local API tests on a store that returns map entries in random order.

Firestore does not keep the order of entries within a record, but SQLite does. Code
that relies on the order passes the normal local tests and fails in the cloud.

    python -m tests.shuffled 1                          every test, with seed 1
    python -m tests.shuffled 1 tests.test_pharmacy      one file
"""

import json
import random
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.infrastructure import storage


def main(seed, *names):
    rng = random.Random(int(seed))

    def mixed(pairs):
        rng.shuffle(pairs)
        return dict(pairs)

    reader = SimpleNamespace(
        loads=lambda body: json.loads(body, object_pairs_hook=mixed), dumps=json.dumps
    )
    load = unittest.defaultTestLoader
    with patch.object(storage, "json", reader):
        suite = (
            load.loadTestsFromNames(names)
            if names
            else load.discover("tests", top_level_dir=".")
        )
        result = unittest.TextTestRunner().run(suite)
    return not result.wasSuccessful()


if __name__ == "__main__":
    raise SystemExit(main(*(sys.argv[1:] or ["1"])))
