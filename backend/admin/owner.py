"""Bootstrap the private organisation console from a trusted operator terminal."""

from getpass import getpass

from backend.auth.staff import provision
from backend.infrastructure.storage import configured_store
from backend.infrastructure.tenants import OWNERS, scope


def bootstrap(root, phone, name, password):
    provision(scope(root, OWNERS), phone, name, "Owner", password, owner=True)


if __name__ == "__main__":
    import os

    if not os.getenv("FIRESTORE_PROJECT") or not os.getenv("CLINIC_ID"):
        raise SystemExit(
            "Set FIRESTORE_PROJECT and CLINIC_ID for the existing clinic first."
        )
    name = input("Organisation administrator name: ")
    phone = input("Mobile: ")
    password = getpass("Administrator passphrase (15-128 characters): ")
    if password != getpass("Confirm passphrase: "):
        raise SystemExit("Passwords did not match.")
    bootstrap(configured_store(), phone, name, password)
    print("Private administrator created. Open /admin on the private service.")
