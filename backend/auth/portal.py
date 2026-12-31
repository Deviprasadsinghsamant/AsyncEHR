"""Auth portal."""

import secrets
import time
from datetime import timedelta
from uuid import uuid4

from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

from backend.auth.staff import SESSION_AGE, WAIT, digest, hasher, placeholder
from backend.clinical.records import (
    as_date,
    check,
    ref,
    require,
    string,
)


def portal_login(store, credentials):
    account = string(credentials.get("account"), 32).lower()
    password = string(credentials.get("password"), 128)
    invite = credentials.get("invite")
    key = "portal-" + digest(account)
    user = store.run(lambda get, put: get(key))
    now = int(time.time())
    if invite:
        require(len(password) >= 15, "Use at least 15 characters.")
        check(
            user
            and user.get("invite") == digest(string(invite, 100))
            and user["until"] > now,
            "Invitation is invalid or expired.",
            403,
        )
        new_hash = hasher.hash(password)
    else:
        new_hash = None
        locked = user and sum(t > now - 900 for t in user["failures"]) >= 5
        try:
            valid = hasher.verify(
                user.get("password", placeholder) if user else placeholder, password
            )
        except VerifyMismatchError:
            valid = False
        # Reply identically for wrong, locked and unknown access IDs.
        if locked or not valid:

            def fail(get, put):
                current = get(key)
                if current:
                    current["failures"] = (
                        [t for t in current["failures"] if t > now - 900] + [now]
                    )[-5:]
                    put(key, current)

            if user and not locked:
                store.run(fail)
            raise HTTPException(401, "Check your access ID and password." + WAIT)
    token = secrets.token_urlsafe()

    def open_session(get, put):
        current = get(key)
        check(
            current
            and current == user
            and current["enabled"]
            and current["expires"] > now,
            "Access is unavailable. Request a new invitation.",
            403,
        )
        if new_hash:
            current["password"] = new_hash
            current.pop("invite")
        current.update(session=digest(token), expiry=now + SESSION_AGE, failures=[])
        put(key, current)

    store.run(open_session)
    return account + "." + token


def portal_actor(tx, cookie, now):
    account, _, token = cookie.partition(".")
    user = tx.get("portal-" + digest(account)) if account else None
    check(
        user
        and user["enabled"]
        and token
        and user.get("session") == digest(token)
        and min(user["expires"], user["expiry"]) > now.timestamp(),
        "Patient sign-in required.",
        401,
    )
    return {
        "id": user["id"],
        "name": user["name"],
        "role": "Patient",
        "patient": user["patient"],
        "scope": user["scope"],
        "account": account,
    }


def grant(tx, p, d, now):
    scope = d.get("scope")
    require(
        scope in ("Patient", "Family", "Scheduling", "Billing")
        and d.get("verified") is True,
        "Verify identity and authority first.",
    )
    account = secrets.token_hex(6)
    expiry = as_date(d.get("expires"))
    require(
        now.date() < expiry <= now.date() + timedelta(days=366),
        "Choose an expiry within one year.",
    )
    info = dict(
        id=uuid4().hex,
        name=string(d.get("name"), 80),
        scope=scope,
        account=account,
        expires=str(expiry),
        evidence=string(d.get("evidence"), 300),
        enabled=True,
    )
    p["grants"].append(info)
    tx.put(
        "portal-" + digest(account),
        dict(
            id=info["id"],
            patient=p["id"],
            scope=scope,
            name=info["name"],
            invite=digest(ref(d.get("secret"))),
            until=int(now.timestamp()) + 900,
            failures=[],
            enabled=True,
            expires=int(
                now.replace(
                    year=expiry.year,
                    month=expiry.month,
                    day=expiry.day,
                    hour=0,
                    minute=0,
                    second=0,
                    microsecond=0,
                ).timestamp()
            ),
        ),
    )
    return {"account": account}
