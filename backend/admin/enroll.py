"""Operator-only staff authenticator enrollment. Run on a trusted private terminal."""

import time
from getpass import getpass

import pyotp

from backend.auth.staff import staff_key
from backend.infrastructure.storage import CloudStore


def enroll(store, key):
    user = store.run(lambda get, put: get(key))
    if not user or not user["enabled"]:
        raise SystemExit("Create or enable the named staff account first.")
    if (
        user.get("totp")
        and input(
            "Replace the existing authenticator and revoke sessions? Type REPLACE: "
        )
        != "REPLACE"
    ):
        return
    seed = pyotp.random_base32()
    print("On the staff phone add a time-based authenticator account for AsyncClinic.")
    print("Private setup key (do not share or capture terminal output):", seed)
    code = getpass("Enter the current six-digit authenticator code: ").strip()
    if not pyotp.TOTP(seed).verify(code):
        raise SystemExit("Code did not match. No change made.")

    def save(get, put):
        current = get(key)
        if user != current:
            raise SystemExit("Account changed. Start again.")
        current.update(
            totp=seed, last_totp=int(time.time()) // 30, sessions={}, mfa_sessions=[]
        )
        put(key, current)

    store.run(save)
    print("Authenticator paired. Wait for the next code before signing in.")


if __name__ == "__main__":
    enroll(
        CloudStore("asyncclinicehr", "asyncbros"), staff_key(input("Staff mobile: "))
    )
