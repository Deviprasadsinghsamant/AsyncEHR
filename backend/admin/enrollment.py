"""Owner enrollment is issued by a trusted operator. There is no self-registration."""

import re
import time
from uuid import uuid4

import pyotp
from argon2.exceptions import VerifyMismatchError

from backend.auth.staff import (
    OWNER_REJECTED,
    authenticate,
    digest,
    hasher,
    placeholder,
    staff_key,
)
from backend.clinical.records import require, string
from backend.scheduling.queue import check, phone_number


def email_key(email):
    return "owner-email-" + digest(email.strip().lower())


def owner_mobile(store, identifier):
    identity = string(identifier, 254)
    if "@" not in identity:
        return phone_number(identity)
    entry = store.run(lambda get, put: get(email_key(identity)))
    if not entry:
        # Spend the same effort as a real sign-in so timing does not reveal accounts.
        try:
            hasher.verify(placeholder, identity)
        except VerifyMismatchError:
            pass
    check(entry, OWNER_REJECTED, 401)
    return entry["phone"]


def invite_owner(store, phone, email, token, recover=False):
    """Issue a first invitation, or lock and re-enrol an existing owner with recover."""
    mobile = phone_number(phone)
    email = string(email, 254).lower()
    require(
        re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) and len(token) >= 32,
        "Invalid invitation.",
    )
    name = staff_key(mobile)
    alias = email_key(email)

    def issue(get, put):
        old = get(name)
        mapping = get(alias)
        if recover:
            check(
                old
                and old["role"] == "Owner"
                and old.get("email", email) == email
                and (not mapping or mapping["phone"] == mobile),
                "No owner matches this mobile and email.",
                404,
            )
        else:
            check(
                not old
                or (
                    not old["enabled"]
                    and old.get("email") == email
                    and old.get("expires", 0) <= time.time()
                ),
                "Owner already enrolled or pending.",
            )
        check(not mapping or mapping["phone"] == mobile, "Email already linked.")
        # Replacing the record drops the old password, authenticator and sessions.
        account = dict(
            id=old["id"] if recover else uuid4().hex,
            name=old["name"] if recover else "Organisation owner",
            email=email,
            role="Owner",
            enabled=False,
            sessions={},
            failures=[],
            password=placeholder,
            invite=digest(token),
            seed=pyotp.random_base32(),
            expires=int(time.time()) + 86400,
        )
        put(name, account)
        put(alias, {"phone": mobile})
        if recover:
            put(
                "security-" + uuid4().hex,
                dict(
                    actor="operator",
                    action="owner-recovery",
                    target=account["id"],
                    at=int(time.time()),
                ),
            )

    store.run(issue)


def rotate(store, cookie, data):
    current = string(data.get("current"), 128)
    new = string(data.get("password"), 128)
    require(
        len(new) >= 15 and new == data.get("password") and new != current,
        "Choose a different password of 15–128 characters without surrounding spaces.",
    )
    name = cookie.partition(".")[0]

    def read(get):
        actor = authenticate(get, cookie, owner=True)
        check(actor["role"] == "Owner", "Administrator required.", 403)
        return get(name)

    user = store.run(lambda get, put: read(get))
    now = int(time.time())
    attempts = [t for t in user.get("change_attempts", []) if t > now - 900]
    check(len(attempts) < 5, "Too many attempts. Wait 15 minutes.", 429)
    try:
        valid = hasher.verify(user["password"], current)
    except VerifyMismatchError:
        valid = False
    encoded = hasher.hash(new) if valid else None

    def save(get, put):
        account = read(get)
        check(account == user, "Session changed. Try again.")
        if not valid:
            account["change_attempts"] = attempts + [now]
        else:
            account.update(
                password=encoded,
                sessions={},
                mfa_sessions=[],
                failures=[],
                change_attempts=[],
            )
            put(
                "security-" + uuid4().hex,
                dict(actor=account["id"], action="password-change", at=now),
            )
        put(name, account)

    store.run(save)
    check(valid, "Current password is incorrect.", 403)


if __name__ == "__main__":
    import json
    import os
    import sys

    from backend.infrastructure.storage import configured_store
    from backend.infrastructure.tenants import OWNERS, scope

    if not os.getenv("FIRESTORE_PROJECT") or not os.getenv("CLINIC_ID"):
        raise SystemExit("Set the production project and clinic.")
    invite_owner(scope(configured_store(), OWNERS), **json.load(sys.stdin))
