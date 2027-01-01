"""Provision named staff from a trusted terminal. No public self-registration."""

import argparse
import hashlib
import secrets
import time
from getpass import getpass
from threading import BoundedSemaphore
from uuid import uuid4

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

from backend.auth import jobs
from backend.auth.guard import external
from backend.auth.permissions import LEGACY, STAFF_ROLES, workspace
from backend.infrastructure.storage import configured_store
from backend.scheduling.queue import phone_number, today


class Hasher(PasswordHasher):
    """Each check needs 64 MB of the service's 512 MB, so two run at a time."""

    slots = BoundedSemaphore(2)

    def hash(self, *args, **kwargs):
        with self.slots:
            return super().hash(*args, **kwargs)

    def verify(self, *args, **kwargs):
        with self.slots:
            return super().verify(*args, **kwargs)


hasher = Hasher()
placeholder = hasher.hash(secrets.token_urlsafe())
SESSION_AGE = 8 * 3600
WAIT = " After five failed attempts, wait 15 minutes."
OWNER_REJECTED = "Check your administrator login, password and authenticator code." + WAIT


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def staff_key(phone):
    return "staff-" + digest(phone_number(phone))


def provision(store, phone, name, role, password, replace=False, *, owner=False):
    if len(password) < 15 or len(password) > 128 or not password.strip():
        raise ValueError("Choose 15–128 characters.")
    if role not in (("Owner",) if owner else STAFF_ROLES) or not name.strip():
        raise ValueError("Enter staff name and role.")
    key = staff_key(phone)
    password_hash = hasher.hash(password)

    def save(get, put):
        old = get(key)
        if bool(old) != replace:
            raise ValueError("Account already exists." if old else "Unknown account.")
        roster = get("org-staff") or {}
        user = dict(
            id=old["id"] if old else uuid4().hex,
            name=name.strip(),
            role=role,
            password=password_hash,
            sessions={},
            failures=[],
            enabled=True,
        )
        if old and old.get("jobs"):
            user["jobs"] = old["jobs"]
        if old and role == old["role"] and "directoryScope" in old:
            user["directoryScope"] = old["directoryScope"]
        elif role == "Facility admin":
            user["directoryScope"] = "" if old else "*"
        put(key, user)
        if not owner:
            roster[phone_number(phone)] = {
                k: user[k]
                for k in ("id", "name", "role", "enabled", "directoryScope", "jobs")
                if k in user
            }
            put("org-staff", roster)

    store.run(save)


def login(store, phone, password, code="", *, owner=False):
    key = staff_key(phone)
    now = int(time.time())
    user = store.run(lambda get, put: get(key))
    # A locked account is refused below with the same reply as an unknown one.
    try:
        valid = hasher.verify(user["password"] if user else placeholder, password)
    except VerifyMismatchError:
        valid = False
    seed = user.get("totp") if user else None
    step = now // 30
    if owner and user and user["role"] != "Owner":
        valid = False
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
            active[digest(token)] = now + (1800 if owner else SESSION_AGE)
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
        raise HTTPException(
            401,
            OWNER_REJECTED
            if owner
            else "Check your mobile, password and authenticator code." + WAIT,
        )
    return key + "." + token


def session(get, cookie):
    """The live session behind a cookie: its key, account and token digest."""
    key, _, token = cookie.partition(".")
    if key.startswith("staff-") and len(key) == 70 and key[6:].isalnum() and token:
        user = get(key)
        mark = digest(token)
        if (
            user
            and user["enabled"]
            and (
                not external()
                or (user.get("totp") and mark in user.get("mfa_sessions", []))
            )
            and user["sessions"].get(mark, 0) > time.time()
        ):
            return key, user, mark
    raise HTTPException(401, "Sign in to continue.")


def lock(store, cookie):
    """Pause this session. Every request is refused until the password is entered."""

    def save(get, put):
        key, user, mark = session(get, cookie)
        held = [m for m in user.get("locked", []) if m in user["sessions"]]
        if mark not in held:
            put(key, dict(user, locked=[*held, mark]))
        return user["name"]

    return store.run(save)


def unlock(store, cookie, password):
    """Resume with the same person's password. Wrong tries count as failed sign-ins."""
    key, user, _ = store.run(lambda get, put: session(get, cookie))
    try:
        valid = hasher.verify(user["password"], password)
    except VerifyMismatchError:
        valid = False
    now = int(time.time())

    def save(get, put):
        _, current, mark = session(get, cookie)
        failures = [t for t in current["failures"] if t > now - 900]
        if len(failures) >= 5 or current["password"] != user["password"]:
            return False
        if valid:
            current["locked"] = [m for m in current.get("locked", []) if m != mark]
            failures = []
        else:
            failures.append(now)
        current["failures"] = failures
        put(key, current)
        return valid

    if not store.run(save):
        raise HTTPException(403, "Check your password." + WAIT)


def authenticate(get, cookie, logout=None, *, directory=False, owner=False):
    key, user, mark = session(get, cookie)
    if not logout and mark in user.get("locked", []):
        raise HTTPException(423, "Screen locked. Enter your password to continue.")
    actor = {
        k: user[k]
        for k in ("id", "name", "role", "registration", "directoryScope")
        if user.get(k)
    }
    day = str(today().date())
    extra = jobs.current(user.get("jobs"), day)
    if extra:
        actor["jobs"] = extra
    if logout:
        del user["sessions"][mark]
        logout(key, user)
    elif owner:
        if user["role"] != "Owner":
            raise HTTPException(403, "Administrator required.")
    elif directory:
        if user["role"] not in STAFF_ROLES:
            raise HTTPException(403, "Staff access required.")
        return jobs.at_desk(actor, day)
    elif user["role"] not in LEGACY:
        # The patient list and the ledger cover the whole clinic.
        actor = jobs.front(actor, day)
        if actor["role"] in LEGACY and "*" in actor["where"]:
            return actor
        raise HTTPException(
            403,
            "Workspace unavailable.",
            headers={
                "X-Workspace": workspace(user["role"])
                if workspace(user["role"])
                else "desk"
                if user["role"] == "Doctor"
                and (get("live") or {}).get("outpatientV2")
                else "directory"
            },
        )
    return actor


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
            roster = get("org-staff") or {}
            user.update(enabled=False, sessions={})
            user.pop("invite", None)
            user.pop("expires", None)
            roster[phone_number(mobile)] = {
                k: user[k] for k in ("id", "name", "role", "enabled")
            }
            put("org-staff", roster)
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
