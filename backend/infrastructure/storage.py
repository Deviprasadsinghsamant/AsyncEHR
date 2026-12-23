"""Transactional, small-clinic document store. Firestore and local tests share semantics."""

import json
import os
import re
import sqlite3
from contextlib import closing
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
            def get(key):
                return self.ref(key).get(transaction=tx).to_dict()

            def many(keys):
                refs = {self.ref(key): key for key in keys}
                return {
                    refs[doc.reference]: doc.to_dict()
                    for doc in self.client.get_all(list(refs), transaction=tx)
                    if doc.exists
                }

            get.many = many

            def put(key, body):
                tx.set(self.ref(key), body)

            return callback(get, put)

        return execute(self.client.transaction())


def configured_store():
    if os.getenv("FIRESTORE_PROJECT"):
        return CloudStore(os.environ["FIRESTORE_PROJECT"], os.environ["CLINIC_ID"])
    if os.getenv("K_SERVICE"):
        raise RuntimeError("Cloud Run requires FIRESTORE_PROJECT and CLINIC_ID")
    return LocalStore(os.getenv("LOCAL_DB", "data/local.sqlite3"))
