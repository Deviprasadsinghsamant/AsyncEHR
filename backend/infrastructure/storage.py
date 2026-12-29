"""Transactional, small-clinic document store. Firestore and local tests share semantics."""

import json
import os
import random
import re
import sqlite3
import time
from contextlib import closing
from copy import deepcopy
from pathlib import Path


def local_key(key):
    return ":".join(key) if isinstance(key, tuple) else key


class LocalStore:
    def __init__(self, path):
        self.path = path
        Path(path).parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(path)) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, body TEXT NOT NULL)"
            )

    def run(self, callback):
        with closing(sqlite3.connect(self.path, timeout=10)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")

            def get(key):
                row = conn.execute(
                    "SELECT body FROM docs WHERE id=?", (local_key(key),)
                ).fetchone()
                return json.loads(row[0]) if row else None

            def put(key, body):
                conn.execute(
                    "INSERT OR REPLACE INTO docs VALUES (?, ?)",
                    (local_key(key), json.dumps(body)),
                )

            return callback(get, put)


class CloudStore:
    def __init__(self, project, namespace):
        from google.cloud import firestore

        if not re.fullmatch(r"[a-z0-9_-]{3,60}", namespace):
            raise ValueError("Invalid CLINIC_ID")
        self.client = firestore.Client(project=project)
        self.docs = (
            self.client.collection("asyncclinic_v1")
            .document(namespace)
            .collection("records")
        )

    def ref(self, key):
        if isinstance(key, tuple):
            clinic, name = key
            return (
                self.client.collection("asyncclinic_v1")
                .document(clinic)
                .collection("records")
                .document(name)
            )
        return self.docs.document(key)

    def run(self, callback):
        from google.cloud import firestore

        @firestore.transactional
        def execute(tx):
            # Retry-local snapshots. Stage writes until every Firestore read is done.
            # Copies preserve LocalStore's read-after-put and mutation semantics.
            cache, writes = {}, {}

            def get(key):
                ref = self.ref(key)
                if ref not in cache:
                    cache[ref] = ref.get(transaction=tx).to_dict()
                return deepcopy(cache[ref])

            def many(keys):
                refs = {key: self.ref(key) for key in keys}
                missing = list(
                    dict.fromkeys(r for r in refs.values() if r not in cache)
                )
                if missing:
                    cache.update(dict.fromkeys(missing))
                    for doc in self.client.get_all(missing, transaction=tx):
                        cache[doc.reference] = doc.to_dict()
                return {
                    k: deepcopy(cache[r])
                    for k, r in refs.items()
                    if cache[r] is not None
                }

            get.many = many

            def put(key, body):
                ref = self.ref(key)
                writes[ref] = cache[ref] = deepcopy(body)

            result = callback(get, put)
            for ref, body in writes.items():
                tx.set(ref, body)
            return result

        from google.api_core.exceptions import Aborted

        # The SDK retries commit conflicts, but an aborted transactional read
        # can escape the decorator. Only retry confirmed aborts, never ambiguous
        # timeouts or unavailability. Each attempt gets a fresh transaction.
        for attempt in range(3):
            try:
                return execute(self.client.transaction())
            except Aborted:
                if attempt == 2:
                    raise
                time.sleep(random.uniform(0.04, 0.1) * (2**attempt))
            except ValueError as exc:
                # Firestore wraps exhausted commit conflicts in ValueError.
                if isinstance(exc.__cause__, Aborted):
                    raise exc.__cause__ from None
                raise


def configured_store():
    if os.getenv("FIRESTORE_PROJECT"):
        return CloudStore(os.environ["FIRESTORE_PROJECT"], os.environ["CLINIC_ID"])
    if os.getenv("K_SERVICE"):
        raise RuntimeError("Cloud Run requires FIRESTORE_PROJECT and CLINIC_ID")
    return LocalStore(os.getenv("LOCAL_DB", "data/local.sqlite3"))
