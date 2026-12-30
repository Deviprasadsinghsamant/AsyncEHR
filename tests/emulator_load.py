"""Synthetic two-room workload. Run with python -m tests.emulator_tests --load."""

import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from math import ceil
from statistics import median
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

from tests import test_display as display
from tests.test_outpatient import BASE, fx

usage = ContextVar("counts", default=None)


def run():
    case = display.DisplayTests("test_same_order_and_safe_handoff")
    try:
        case.setUp()
        root = case.store.root
        if not root.client._emulator_host.startswith("127.0.0.1:"):
            raise RuntimeError("Emulator required")
        portal = case.login(account="demo-patient")
        nurse = case.login(phone="9000000077")
        screens = []
        for index in range(2):
            case.screen = TestClient(fx.main.app, headers=fx.H)
            pair = case.challenge()
            pair.update(rooms={case.first: "01", case.second: "02"}, name=f"TV {index}")
            case.post(case.a, "v2/display-pairings", **pair)
            case.post(case.screen, "v2/display-claims")
            screens.append(case.screen)
        original = root.run

        def sample(callback):
            def counted(get, put):
                totals = usage.get()
                visited = set()
                changed = set()

                def read(key):
                    visited.add(key)
                    return get(key)

                def many(keys):
                    visited.update(keys)
                    return get.many(keys)

                def write(key, value):
                    changed.add(key)
                    put(key, value)

                read.many = many
                try:
                    return callback(read, write)
                finally:
                    if totals is not None:
                        totals.update(
                            reads=len(visited), writes=len(changed), attempts=1
                        )

            return original(counted)

        def measure(task):
            label, fn = task
            counts = Counter()
            token = usage.set(counts)
            try:
                start = perf_counter()
                result = fn()
                elapsed = (perf_counter() - start) * 1000
                if hasattr(result, "raise_for_status"):
                    result.raise_for_status()
                return label, elapsed, counts, result
            finally:
                usage.reset(token)

        samples = defaultdict(list)

        def add(batch):
            for key, ms, n, _ in batch:
                samples[key].append((ms, n))

        def reader(label, c, path):
            client = TestClient(fx.main.app, headers=fx.H, cookies=c.cookies)
            return (label, lambda: client.get(BASE + path))

        with (
            patch.object(root, "run", sample),
            ThreadPoolExecutor(max_workers=17) as pool,
        ):
            reads = [
                reader("desk", c, "board")
                for c in (case.desk, case.desk, case.a, case.b)
            ]
            reads += [reader("intake", nurse, "v2/intakes")]
            reads += [reader("tv", tv, "v2/display/board") for tv in screens]
            reads += [reader("portal", portal, "v2/me/queue") for _ in range(10)]

            def enter(lane, i):
                return case.command(
                    case.desk,
                    "walkin",
                    lane,
                    i,
                    name="Mira Example" if i == 0 else f"Example {i}",
                    phone="9000000119" if i == 0 else str(9000001000 + i),
                )

            first = measure(("walkin", lambda: enter(case.second, 0)))
            add([first])
            for label, user in (
                ("desk", case.desk),
                ("clinician", case.a),
                ("nurse", nurse),
            ):
                result = measure(reader("actions_" + label, user, "v2/actions"))
                if result[2]["writes"] > 1:
                    raise RuntimeError(
                        "An action snapshot should only record the access audit"
                    )
                add([result])
            for i in range(1, 5):
                # Keep one patient's queue status visible during simultaneous reads.
                batch = list(pool.map(measure, reads))
                for key, _, n, response in batch:
                    if key == "portal" and not response.json()["tickets"]:
                        raise RuntimeError("Missing queue ticket")
                    if key == "tv" and len(response.json()["rooms"]) != 2:
                        raise RuntimeError("Missing rooms")
                    if n["writes"]:
                        raise RuntimeError("Polling must not write")
                add(batch)
                row = measure(("walkin", lambda: enter(case.first, 3 * (i - 1))))
                add([row])
                ticket = row[-1]["record"]
                add(
                    [
                        measure(
                            (
                                "start",
                                lambda: case.command(
                                    case.a, "start", case.first, 3 * i - 2, id=ticket
                                ),
                            )
                        )
                    ]
                )
                case.command(
                    case.a,
                    "return",
                    case.first,
                    3 * i - 1,
                    id=ticket,
                    reason="Rehearsal",
                )
        report = {}
        for key, values in samples.items():
            durations = sorted(ms for ms, n in values)
            report[key] = dict(
                requests=len(values),
                p50_ms=round(median(durations)),
                p95_ms=round(durations[ceil(0.95 * len(values)) - 1]),
                max_reads=max(n["reads"] for _, n in values),
                max_writes=max(n["writes"] for _, n in values),
                attempts=sum(n["attempts"] for _, n in values),
            )
        print(json.dumps(report, indent=2))
    finally:
        case.doCleanups()
