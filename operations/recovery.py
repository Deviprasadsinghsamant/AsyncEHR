"""Encrypted clinic snapshots, saved in parts. The drill never writes to a cloud store."""

import argparse
import base64
import json
import os
import sqlite3
import struct
import zlib
from collections.abc import Mapping
from contextlib import closing
from datetime import UTC, datetime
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

PART = 4 * 1024 * 1024
PAGE = 1000
FIRST = b"AsyncClinic-v1\0"
HEADER = b"AsyncClinic-v2\0"
SALT = 16
SIZE = struct.Struct(">I")
# Google gives the whole project 50,000 free reads a day. Leave some for the clinics.
FREE_READS = 40000
PLACE = struct.Struct(">Q?")
LIVE = "asyncclinicehr/asyncbros"


class Rows(Mapping):
    """One clinic's records in memory, never on disk, without unpacking them all."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA temp_store=MEMORY")
        self.db.execute("CREATE TABLE docs(id TEXT PRIMARY KEY, body TEXT)")

    def close(self):
        self.db.close()

    def add(self, key, value):
        if not isinstance(value, dict):
            raise ValueError("Unexpected record.")
        try:
            self.db.execute("INSERT INTO docs VALUES(?,?)", (key, json.dumps(value)))
        except sqlite3.IntegrityError:
            raise ValueError("Unexpected record.") from None

    def __getitem__(self, key):
        row = self.db.execute("SELECT body FROM docs WHERE id=?", (key,)).fetchone()
        if not row:
            raise KeyError(key)
        return json.loads(row[0])

    def __contains__(self, key):
        return bool(self.db.execute("SELECT 1 FROM docs WHERE id=?", (key,)).fetchone())

    def __iter__(self):
        return (row[0] for row in self.db.execute("SELECT id FROM docs"))

    def __len__(self):
        return self.db.execute("SELECT count(*) FROM docs").fetchone()[0]


def records(store, tenant=""):
    """Yield every record as it was at one moment."""
    if isinstance(store, LocalStore):
        with closing(sqlite3.connect(store.path)) as db:
            for key, body in db.execute("SELECT id,body FROM docs"):
                if tenant and key.startswith(tenant + ":"):
                    yield key.removeprefix(tenant + ":"), json.loads(body)
                elif not tenant and not CODE.fullmatch(key.partition(":")[0]):
                    yield key, json.loads(body)
        return
    first = next(iter(store.docs.limit(1).stream()), None)
    if first is None:
        return
    # Every page reads the same instant, which Firestore keeps for one hour. A single
    # transaction would expire after 270 seconds.
    moment = datetime.fromtimestamp(first.read_time.timestamp(), UTC)
    query = store.docs.order_by("__name__").limit(PAGE)
    seen = 0
    last = None
    while True:
        page = query.start_after(last) if last else query
        count = 0
        for last in page.stream(read_time=moment):
            count += 1
            yield last.id, last.to_dict()
        seen += count
        if count < PAGE:
            break
    if store.docs.count().get(read_time=moment)[0][0].value != seen:
        raise ValueError("Incomplete snapshot.")


def afford(total, allow):
    """Stop before a backup that would go past the free daily reads."""
    print(f"This backup reads {total:,} records.")
    if total > FREE_READS and not allow:
        raise SystemExit(
            f"Stopped before reading. Up to {FREE_READS:,} reads a day are kept free for "
            "backups. Save one clinic a day with operations.recovery, or add "
            "--allow-charges to pay for the extra reads."
        )


def size(store):
    return store.docs.count().get()[0][0].value


def cipher(password, salt):
    if len(password) < 20:
        raise ValueError("Use a long unique passphrase.")
    material = Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(password.encode())
    return Fernet(base64.urlsafe_b64encode(material))


def seal(out, lock, number, payload, final=False):
    # Numbering is encrypted with the content, so a missing, repeated or reordered
    # part cannot pass as a complete file.
    token = lock.encrypt(PLACE.pack(number, final) + zlib.compress(payload))
    out.write(SIZE.pack(len(token)) + token)


def unseal(source, lock):
    number = 0
    final = False
    while not final:
        size = source.read(SIZE.size)
        if len(size) != SIZE.size:
            raise ValueError("Incomplete snapshot.")
        token = source.read(SIZE.unpack(size)[0])
        body = lock.decrypt(token)
        place, final = PLACE.unpack_from(body)
        if place != number:
            raise ValueError("Snapshot parts are out of order.")
        number += 1
        yield zlib.decompress(body[PLACE.size :])
    if source.read(1):
        raise ValueError("Unexpected data after the snapshot.")


def archive(store, scope, password, out):
    """Write an encrypted snapshot to an open file without holding it all as one block."""
    tenant = scope.partition("/")[2]
    salt = os.urandom(SALT)
    lock = cipher(password, salt)
    out.write(HEADER + salt)
    head = {"scope": scope, "created": datetime.now(UTC).isoformat()}
    seal(out, lock, 0, json.dumps(head).encode())
    with closing(Rows()) as rows:
        part = []
        size = 0
        number = 1
        for key, value in records(store, tenant if CODE.fullmatch(tenant) else ""):
            rows.add(key, value)
            line = json.dumps([key, value]).encode()
            part.append(line)
            size += len(line)
            if size >= PART:
                seal(out, lock, number, b"\n".join(part))
                part = []
                size = 0
                number += 1
        if not len(rows):
            raise ValueError("Empty snapshot refused.")
        if part:
            seal(out, lock, number, b"\n".join(part))
            number += 1
        # Always preserve the encrypted evidence, even if integrity checks fail.
        try:
            controls = control_totals(rows)
        except (ValueError, KeyError, TypeError, AttributeError):
            controls = {"invalid": True}
        tail = {"controls": controls, "records": len(rows)}
        seal(out, lock, number, json.dumps(tail).encode(), final=True)


def opened(source, scope, password):
    """Return the header, a stream of records, and totals that fill in at the end."""
    header = source.read(len(HEADER))
    if header not in (HEADER, FIRST):
        raise ValueError("Invalid snapshot.")
    lock = cipher(password, source.read(SALT))
    if header == FIRST:
        # Older files are one encrypted block.
        old = json.loads(lock.decrypt(source.read()))
        head, tail = old, {"records": len(old["data"])}
        if "controls" in old:
            tail["controls"] = old["controls"]
        lines = iter(old["data"].items())
    else:
        parts = unseal(source, lock)
        head = json.loads(next(parts))
        tail = {}

        def unpack():
            waiting = next(parts)
            for part in parts:
                yield from (json.loads(line) for line in waiting.split(b"\n"))
                waiting = part
            tail.update(json.loads(waiting))

        lines = unpack()
    if head["scope"] != scope:
        raise ValueError("Clinic mismatch.")
    return head, lines, tail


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


def drill(source, scope, password):
    """Rebuild an open snapshot file in memory and check it."""
    start = perf_counter()
    head, lines, tail = opened(source, scope, password)
    with closing(Rows()) as rows:
        count = 0
        for key, value in lines:
            count += 1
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
            rows.add(key, value)
        if not count or count != tail["records"]:
            raise ValueError("Incomplete snapshot.")
        checks = validate(rows.get, rows)
        recovered = control_totals(rows)
        if "controls" in tail and recovered != tail["controls"]:
            raise ValueError("Restored control totals differ.")
        return dict(
            created=head["created"],
            records=count,
            **checks,
            controls=recovered,
            compared="controls" in tail,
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
    parser.add_argument(
        "--allow-charges",
        action="store_true",
        help="Read past the free daily allowance.",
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
        if args.live:
            afford(size(store), args.allow_charges)
        with path.open("xb") as f:
            try:
                archive(store, scope, password, f)
            except BaseException:
                f.close()
                path.unlink()
                raise
    with path.open("rb") as f:
        print(json.dumps(drill(f, scope, password)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, InvalidToken, OSError):
        raise SystemExit(
            "Recovery check failed. Verify the file, clinic, passphrase and integrity before proceeding."
        ) from None
