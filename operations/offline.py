"""One encrypted, self-checking directory per operator-initiated offline export."""

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from getpass import getpass
from pathlib import Path
from uuid import uuid4

from cryptography.fernet import InvalidToken

from backend.infrastructure.tenants import CODE, DIRECTORY, OWNERS
from operations.recovery import (
    LIVE,
    CloudStore,
    afford,
    archive,
    cipher,
    drill,
    size,
)

PROJECT, PRIMARY = LIVE.split("/")
MANIFEST = "verified.acmanifest"


def save_set(folder, namespaces, export, password):
    """Never replace a previous copy. A partial run cannot pass as a verified set."""
    folder.mkdir(mode=0o700, exist_ok=False)
    files = {}
    for name in namespaces:
        if name not in (PRIMARY, OWNERS) and not CODE.fullmatch(name):
            raise ValueError("Invalid scope")
        path = folder / (name + ".acbak")
        with path.open("xb") as handle:
            export(name, handle)
            handle.flush()
            os.fsync(handle.fileno())
        with path.open("rb") as handle:
            files[name] = hashlib.file_digest(handle, "sha256").hexdigest()
    salt = os.urandom(16)
    encrypted = salt + cipher(password, salt).encrypt(json.dumps(files).encode())
    result = verify(folder, password, encrypted)
    with (folder / MANIFEST).open("xb") as handle:
        handle.write(encrypted)
        handle.flush()
        os.fsync(handle.fileno())
    return result


def verify(folder, password, encrypted=None):
    if encrypted is None:
        manifest = folder / MANIFEST
        if manifest.stat().st_size > 1024 * 1024:
            raise ValueError("Invalid manifest")
        encrypted = manifest.read_bytes()
    files = json.loads(cipher(password, encrypted[:16]).decrypt(encrypted[16:]))
    if not {PRIMARY, OWNERS}.issubset(files):
        raise ValueError("Incomplete backup")
    count = 0
    for name, fingerprint in files.items():
        if name not in (PRIMARY, OWNERS) and not CODE.fullmatch(name):
            raise ValueError("Unknown namespace")
        path = folder / (name + ".acbak")
        if path.is_symlink():
            raise ValueError("Invalid archive")
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != fingerprint:
                raise ValueError("Wrong file")
            handle.seek(0)
            result = drill(handle, PROJECT + "/" + name, password)
        if not result["compared"]:
            raise ValueError("Missing control totals")
        count += result["records"]
    return {"verified": True, "namespaces": len(files), "documents": count}


def snapshot(root, password, allow=False):
    if os.getenv("FIRESTORE_EMULATOR_HOST"):
        raise ValueError("Unset emulator first")
    store = CloudStore(PROJECT, PRIMARY)

    def directory():
        return store.run(
            lambda get, put: sorted((get(DIRECTORY) or {}).get("codes", []))
        )

    codes = directory()
    names = [OWNERS, *codes, PRIMARY]
    afford(sum(size(CloudStore(PROJECT, name)) for name in names), allow)

    def export(name, handle):
        if name == PRIMARY and directory() != codes:
            raise ValueError("Directory changed")
        archive(CloudStore(PROJECT, name), PROJECT + "/" + name, password, handle)

    folder = root / (
        "clinic-" + datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:8]
    )
    result = save_set(folder, names, export, password)
    if directory() != codes:
        (folder / MANIFEST).rename(folder / "incomplete.acmanifest")
        raise ValueError("Clinic directory changed")
    return {**result, "folder": folder.name}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["snapshot", "verify"])
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--allow-charges",
        action="store_true",
        help="Read past the free daily allowance.",
    )
    args = parser.parse_args()
    root = args.folder.resolve(strict=True)
    if not root.is_dir() or root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Select an external folder")
    password = getpass("Offline recovery passphrase (20+ characters): ")
    if len(password.strip()) < 20:
        raise ValueError("Invalid passphrase")
    if args.action == "snapshot":
        if getpass("Repeat passphrase: ") != password:
            raise ValueError("Mismatch")
        result = snapshot(root, password, args.allow_charges)
    else:
        result = verify(root, password)
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, InvalidToken, OSError):
        raise SystemExit(
            "Offline verification failed. Keep earlier verified media and investigate before continuing."
        ) from None
