"""Bounded, encrypted clinic snapshots. The drill never writes to a cloud store."""

import argparse
import base64
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from time import perf_counter

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from backend.clinical.records import Batch, catalogue, phone_index
from backend.documents.reports import pages
from backend.infrastructure.storage import CloudStore, LocalStore
from backend.infrastructure.tenants import CODE
from operations.control_totals import totals as control_totals

LIMIT = 10000
MAX = 128 * 1024 * 1024
HEADER = b"AsyncClinic-v1\0"
LIVE = "asyncclinicehr/asyncbros"


def bounded(rows):
    data = {}
    size = 0
    for key, value in rows:
        size += len(key.encode()) + len(json.dumps(value).encode()) + 8
        if size > MAX or len(data) >= LIMIT:
            raise ValueError("Snapshot exceeds pilot limits. Use a managed backup.")
        if key in data or not isinstance(value, dict):
            raise ValueError("Unexpected record.")
        data[key] = value
    if not data:
        raise ValueError("Empty snapshot refused.")
    return data


def records(store, tenant=""):
    if isinstance(store, LocalStore):
        with closing(sqlite3.connect(store.path)) as db:
            return bounded(
                (key.removeprefix(tenant + ":") if tenant else key, json.loads(body))
                for key, body in db.execute("SELECT id,body FROM docs")
                if (
                    key.startswith(tenant + ":")
                    if tenant
                    else not CODE.fullmatch(key.partition(":")[0])
                )
            )
    from google.cloud import firestore

    @firestore.transactional
    def read(tx):
        query = store.docs.limit(LIMIT + 1)
        return bounded((row.id, row.to_dict()) for row in query.stream(transaction=tx))

    return read(store.client.transaction(read_only=True))


def cipher(password, salt):
    if len(password) < 20:
        raise ValueError("Use a long unique passphrase.")
    material = Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(password.encode())
    return Fernet(base64.urlsafe_b64encode(material))


def archive(store, scope, password):
    tenant = scope.partition("/")[2]
    rows = records(store, tenant if CODE.fullmatch(tenant) else "")
    # Always preserve the encrypted evidence, even if integrity checks fail.
    try:
        controls = control_totals(rows)
    except (ValueError, KeyError, TypeError, AttributeError):
        controls = {"invalid": True}
    obj = {
        "scope": scope,
        "created": datetime.now(timezone.utc).isoformat(),
        "data": rows,
        "controls": controls,
    }
    salt = os.urandom(16)
    return HEADER + salt + cipher(password, salt).encrypt(json.dumps(obj).encode())


def validate(get, keys):
    totals = {"charts": 0, "documents": 0, "ledger_entries": 0, "report_pages": 0}
    tx = Batch(get)
    catalogue(tx)
    postings = {}
    occupied = set()
    book = get("ward-directory") or {}
    for wid in book.get("wards", {}):
        ward = get("ward-" + wid)
        if not ward or ward["id"] != wid:
            raise ValueError("Missing ward.")
        for bed in ward["beds"].values():
            if bed["state"] != "Occupied":
                continue
            aid = bed["admission"]
            stay = get("admission-" + aid)
            if not stay or aid in occupied or stay["status"] != "Admitted":
                raise ValueError("Invalid bed assignment.")
            occupied.add(aid)
            claim = get("admission-claim-" + stay["patient"]) or {}
            account = get(stay["account"]) or {}
            if (
                claim.get("id") != aid
                or claim.get("stay") != stay["stay"]
                or claim.get("bed") != bed["id"]
                or claim.get("ward") != wid
                or stay["ward"] != wid
                or stay["bed"] != bed["id"]
                or account.get("inpatientStay") != stay["stay"]
            ):
                raise ValueError("Broken stay, bed or account link.")
            for case, module in stay.get("unitCases", {}).items():
                row = get("hospital-" + case) or {}
                if row.get("stay") != stay["stay"] or row.get("module") != module:
                    raise ValueError("Broken specialist unit link.")
    totals["occupied_beds"] = len(occupied)
    for key in keys:
        if key.startswith("posting-"):
            entry = get(key)
            if entry["kind"] in ("Invoice", "Receipt", "Credit", "Refund"):
                postings.setdefault("money-" + entry["time"][:10], []).append(entry)
            elif entry["kind"] not in (
                "Pricing",
                "Statement",
                "Allocation",
                "Reversal",
            ):
                raise ValueError("Unknown facility posting.")
        if key.startswith("admission-") and not key.startswith("admission-claim-"):
            r = get(key)
            if r.get("status") == "Admitted" and r["id"] not in occupied:
                raise ValueError("Occupied bed missing.")
    if not set(postings).issubset(keys):
        raise ValueError("Missing financial day.")
    for key in keys:
        if key.startswith("patient-"):
            p = get(key)
            if not any(
                i["id"] == p["id"] for i in get(phone_index(p["phone"]))["people"]
            ):
                raise ValueError("Broken contact index.")
            totals["charts"] += 1
            for m in p["timeline"]:
                doc = get("document-" + m["id"])
                if doc["subject"]["id"] != p["id"] or doc["kind"] != m["kind"]:
                    raise ValueError("Document mismatch.")
                totals["documents"] += 1
                if m["kind"] == "Report":
                    for encoded in pages(tx, doc):
                        if not encoded:
                            raise ValueError("Empty page.")
                        totals["report_pages"] += 1
        if key.startswith("money-"):
            day = get(key)
            cols = {
                "Invoice": "billed",
                "Receipt": "captured",
                "Credit": "credits",
                "Refund": "refunded",
            }
            amounts = dict.fromkeys(cols.values(), 0)
            for entry in day["entries"] + postings.get(key, []):
                doc = get("document-" + entry["id"])
                if (
                    doc["subject"]["id"] != entry["patient"]
                    or doc["kind"] != entry["kind"]
                ):
                    raise ValueError("Ledger mismatch.")
                if entry["kind"] in cols:
                    amounts[cols[entry["kind"]]] += entry["amount"]
                elif entry["kind"] not in ("Allocation", "Reversal"):
                    raise ValueError("Unknown ledger event.")
                totals["ledger_entries"] += 1
            if any(day[k] != v for k, v in amounts.items()):
                raise ValueError("Ledger totals differ.")
    return totals


def drill(blob, scope, password):
    start = perf_counter()
    if len(blob) > 2 * MAX or not blob.startswith(HEADER):
        raise ValueError("Invalid snapshot.")
    offset = len(HEADER)
    obj = json.loads(
        cipher(password, blob[offset : offset + 16]).decrypt(blob[offset + 16 :])
    )
    if obj["scope"] != scope:
        raise ValueError("Clinic mismatch.")
    data = bounded(obj["data"].items())
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE docs(id TEXT PRIMARY KEY,body TEXT)")
        for key, value in data.items():
            if key.startswith("push-"):
                continue
            if key.startswith(("staff-", "portal-")):
                value.update(enabled=False, session="", sessions={}, mfa_sessions=[])
                for k in ("invite", "totp", "password"):
                    value.pop(k, None)
            if key.startswith("patient-"):
                for grant in value["grants"]:
                    grant["enabled"] = False
                for m in value["timeline"]:
                    m["released"] = False
            db.execute("INSERT INTO docs VALUES(?,?)", (key, json.dumps(value)))
        db.commit()

        def get(key):
            row = db.execute("SELECT body FROM docs WHERE id=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

        checks = validate(get, data)
        recovered = control_totals(
            {key: get(key) for key in data if not key.startswith("push-")}
        )
        if "controls" in obj and recovered != obj["controls"]:
            raise ValueError("Restored control totals differ.")
        return dict(
            created=obj["created"],
            records=len(data),
            **checks,
            controls=recovered,
            compared="controls" in obj,
            recoveryMs=max(1, round((perf_counter() - start) * 1000)),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["snapshot", "drill"])
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use asyncclinicehr/asyncbros. A snapshot incurs reads.",
    )
    parser.add_argument(
        "--clinic", help="Exact org-… clinic ID. Defaults to the original clinic."
    )
    args = parser.parse_args()
    if args.clinic and not CODE.fullmatch(args.clinic):
        raise ValueError("Invalid clinic identifier.")
    scope = LIVE if args.live else "local/demo"
    if args.clinic:
        scope = scope.split("/")[0] + "/" + args.clinic
    path = args.file.resolve()
    if path.suffix != ".acbak" or path.is_relative_to(
        Path(__file__).resolve().parents[1]
    ):
        raise ValueError("Choose an .acbak outside the workspace.")
    password = getpass("Recovery passphrase (20+ characters): ")
    if len(password) < 20:
        raise ValueError("Use a long unique passphrase.")
    if args.action == "snapshot":
        if path.exists() or password != getpass("Confirm passphrase: "):
            raise ValueError("Choose a new file and matching passphrases.")
        if args.live and os.getenv("FIRESTORE_EMULATOR_HOST"):
            raise ValueError("Unset emulator host first.")
        store = (
            CloudStore(*scope.split("/"))
            if args.live
            else LocalStore("data/demo.sqlite3")
        )
        blob = archive(store, scope, password)
        with path.open("xb") as f:
            f.write(blob)
    if path.stat().st_size > 2 * MAX:
        raise ValueError("Oversize archive.")
    print(json.dumps(drill(path.read_bytes(), scope, password)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, InvalidToken, OSError):
        raise SystemExit(
            "Recovery check failed. Verify the file, clinic, passphrase and integrity before proceeding."
        ) from None
