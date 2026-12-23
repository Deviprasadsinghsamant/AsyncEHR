"""Provision named staff from a trusted terminal. No public self-registration."""

import argparse
import hashlib
import secrets
import time
from getpass import getpass
from uuid import uuid4

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

from backend.auth.guard import external
from backend.infrastructure.storage import configured_store
from backend.scheduling.queue import phone_number

hasher = PasswordHasher()
placeholder = hasher.hash(secrets.token_urlsafe())
SESSION_AGE = 8 * 3600


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def staff_key(phone):
    return "staff-" + digest(phone_number(phone))


def provision(store, phone, name, role, password, replace=False):
    if len(password) < 15 or len(password) > 128 or not password.strip():
        raise ValueError("Choose 15–128 characters.")
    if role not in ("Dentist", "Reception") or not name.strip():
        raise ValueError("Enter staff name and role.")
    key = staff_key(phone)
    password_hash = hasher.hash(password)

    def save(get, put):
        old = get(key)
        if bool(old) != replace:
            raise ValueError("Account already exists." if old else "Unknown account.")
        put(
            key,
            dict(
                id=old["id"] if old else uuid4().hex,
                name=name.strip(),
                role=role,
                password=password_hash,
                sessions={},
                failures=[],
                enabled=True,
            ),
        )

    store.run(save)


def login(store, phone, password, code=""):
    key = staff_key(phone)
    now = int(time.time())
    user = store.run(lambda get, put: get(key))
    if user and sum(t > now - 900 for t in user["failures"]) >= 5:
        raise HTTPException(429, "Too many attempts. Wait 15 minutes.")
    try:
        valid = hasher.verify(user["password"] if user else placeholder, password)
    except VerifyMismatchError:
        valid = False
    seed = user.get("totp") if user else None
    step = now // 30
    if seed or external():
        valid = bool(
            valid
            and seed
            and len(code) == 6
            and code.isascii()
            and code.isdecimal()
            and pyotp.TOTP(seed).verify(code, for_time=now)
        )
    token = secrets.token_urlsafe(32)

    def update(get, put):
        current = get(key)
        if (
            not user
            or not current
            or not current["enabled"]
            or current["password"] != user["password"]
            or current.get("totp") != seed
        ):
            return False
        failures = [t for t in current["failures"] if t > now - 900]
        if len(failures) >= 5:
            return False
        if valid and seed and current.get("last_totp", 0) >= step:
            return False
        current["failures"] = [] if valid else failures + [now]
        if valid:
            active = {k: v for k, v in current["sessions"].items() if v > now}
            if len(active) >= 4:
                del active[min(active, key=active.get)]
            active[digest(token)] = now + SESSION_AGE
            current["sessions"] = active
            if seed:
                current["last_totp"] = step
                current["mfa_sessions"] = [
                    key
                    for key in active
                    if key in current.get("mfa_sessions", []) or key == digest(token)
                ]
        put(key, current)
        return valid

    if not store.run(update):
        raise HTTPException(401, "Check your mobile, password and authenticator code.")
    return key + "." + token


def authenticate(get, cookie, logout=None):
    key, _, token = cookie.partition(".")
    if key.startswith("staff-") and len(key) == 70 and key[6:].isalnum() and token:
        user = get(key)
        if (
            user
            and user["enabled"]
            and (
                not external()
                or (user.get("totp") and digest(token) in user.get("mfa_sessions", []))
            )
            and user["sessions"].get(digest(token), 0) > time.time()
        ):
            if logout:
                del user["sessions"][digest(token)]
                logout(key, user)
            return {k: user[k] for k in ("id", "name", "role")}
    raise HTTPException(401, "Sign in to continue.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["create", "reset", "disable"])
    action = parser.parse_args().action
    store = configured_store()
    mobile = input("Staff mobile: ")
    if action == "disable":

        def disable(get, put):
            key = staff_key(mobile)
            user = get(key)
            if not user:
                raise ValueError("Unknown account.")
            user.update(enabled=False, sessions={})
            put(key, user)

        store.run(disable)
    else:
        name = input("Staff name: ")
        role = input("Role (Dentist or Reception): ")
        password = getpass("New password (15–128 characters): ")
        if password != getpass("Confirm: "):
            raise ValueError("Passwords differ.")
        provision(store, mobile, name, role, password, action == "reset")
    print("Staff account updated.")
