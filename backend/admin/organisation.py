"""Private organisation console and single-use staff enrolment. No chart data."""

import os
import secrets
import time
from datetime import timedelta
from uuid import uuid4

import pyotp
from fastapi import APIRouter, Request, Response

from backend.admin.enrollment import owner_mobile, rotate
from backend.admin.subscription import PLANS, policy
from backend.auth.guard import external
from backend.auth.permissions import STAFF_ROLES, workspace
from backend.auth.staff import (
    authenticate,
    digest,
    hasher,
    login,
    placeholder,
    staff_key,
)
from backend.clinical.records import Batch, as_date, require, string
from backend.facilities.directory import DIRECTORY_KEY
from backend.features import management
from backend.features import policy as features
from backend.infrastructure.tenants import DIRECTORY, OWNERS, default_id, key, scope
from backend.scheduling.queue import check, empty_live, phone_number, today

COOKIE = "__Host-org-console" if external() else "org_console"
ROSTER = "org-staff"


def summary(user):
    return {
        k: user[k]
        for k in (
            "id",
            "name",
            "role",
            "enabled",
            "registration",
            "expires",
            "directoryScope",
            "jobs",
        )
        if k in user
    }


def stage_invitation(user):
    token = secrets.token_urlsafe(24)
    user.update(
        enabled=False,
        sessions={},
        mfa_sessions=[],
        invite=digest(token),
        expires=int(time.time()) + 86400,
        seed=pyotp.random_base32(),
    )
    return token


def staff_account(name, role):
    require(role in STAFF_ROLES, "Choose a staff role.")
    return dict(
        id=uuid4().hex,
        name=string(name, 80),
        role=role,
        password=placeholder,
        failures=[],
    )


def dashboard(tx, code):
    clubs = tx.get(DIRECTORY, {"codes": []})["codes"]
    check(code in [default_id(), *clubs], "Unknown clinic.", 404)
    clinics = []
    for item in [default_id(), *clubs]:
        live = tx.get(key(item, "live"), empty_live())
        details = policy(live, today().date())
        limits = features.current(live, today())["limits"]
        clinics.append(
            dict(
                details,
                doctorLimit=limits.get("doctors"),
                support=live.get("support"),
                id=item,
                path="" if item == default_id() else "/c/" + item,
            )
        )
    roster = tx.get(key(code, ROSTER), {})
    directory = tx.get(key(code, DIRECTORY_KEY), {})
    return dict(
        directoryRevision=directory.get("revision", 0),
        directoryPaused=directory.get("paused", False),
        facilities=[
            dict(id=r["id"], name=r["name"])
            for r in directory.get("items", {}).values()
            if r["kind"] == "facility" and r["active"]
        ],
        origin=os.getenv(
            "CLINIC_PUBLIC_URL",
            "https://asyncclinic-phones-136071908493.asia-south1.run.app"
            if os.getenv("K_SERVICE")
            else "",
        ),
        clinics=clinics,
        selected=code,
        team=[dict(person, phone=number) for number, person in roster.items()],
        today=str(today().date()),
    )


def manage(tx, actor, data):
    action = data.get("action")
    code = data.get("clinic") or default_id()
    directory = tx.get(DIRECTORY, {"codes": []})
    check(code == default_id() or code in directory["codes"], "Unknown clinic.", 404)
    now = today()
    result = {}
    target = ""
    cover = ""
    if action in ("create", "update"):
        name = string(data.get("name"), 80)
        state = data.get("state", "trial")
        require(state in PLANS, "Choose a subscription state.")
        through = (
            as_date(data["through"])
            if data.get("through")
            else now.date() + timedelta(days=30)
        )
        if action == "create":
            code = "org-" + secrets.token_hex(6)
            check(
                not tx.get(key(code, "live")) and code not in directory["codes"],
                "Please retry.",
            )
            directory["codes"].append(code)
            tx.put(DIRECTORY, directory)
        live = tx.get(key(code, "live"), empty_live())
        if action == "create":
            live.update(managedFeatures=True, entitlements=management.initial())
        previous = live.get("subscription", {})
        check(
            previous.get("revision", 0) == data.get("revision", 0),
            "Refresh clinic settings first.",
        )
        settings = dict(
            name=name,
            state=state,
            through=str(through),
            grace=7,
            revision=previous.get("revision", 0) + 1,
        )
        live.update(subscription=settings, version=live["version"] + 1)
        hub = tx.get(key(code, "display-devices-v1"))
        if hub:
            tx.put(
                key(code, "display-devices-v1"),
                dict(hub, access=features.display_policy(live)),
            )
        tx.put(key(code, "live"), live)
        tx.put(
            key(code, "subscription-" + uuid4().hex),
            dict(
                before=previous,
                after=settings,
                reference=actor["id"],
                at=now.isoformat(),
            ),
        )
    elif action in ("pause-directory", "resume-directory"):
        plan = tx.get(key(code, DIRECTORY_KEY))
        check(
            plan and plan["revision"] == data.get("directoryRevision"),
            "Refresh this clinic before changing directory access.",
        )
        plan.update(paused=action == "pause-directory", revision=plan["revision"] + 1)
        tx.put(key(code, DIRECTORY_KEY), plan)
    elif action in ("invite", "disable", "reinvite", "prescriber", "directory-access"):
        mobile = phone_number(string(data.get("phone"), 24))
        roster = tx.get(key(code, ROSTER), {})
        user_key = key(code, staff_key(mobile))
        user = tx.get(user_key)
        if action == "invite":
            check(not user, "Staff account already exists.")
            user = staff_account(data.get("name"), data.get("role"))
        else:
            check(user and user["id"] == data.get("id"), "Refresh this staff member.")
        if (
            user["role"] in features.CLINICAL
            and action in ("invite", "reinvite")
            and not user.get("enabled")
        ):
            features.seats(tx.get(key(code, "live"), {}), roster, now)
        if (
            action in ("disable", "reinvite")
            and user.get("enabled")
            and user["role"] in features.CLINICAL
        ):
            limit = features.current(tx.get(key(code, "live"), {}), now)["limits"].get(
                "doctors"
            )
            active = {
                r["id"]
                for r in roster.values()
                if r["role"] in features.CLINICAL and r["enabled"]
            }
            if limit is not None and len(active) > limit:
                cover = data.get("cover")
                check(
                    isinstance(cover, str) and cover in active - {user["id"]},
                    "Choose another active doctor to cover outstanding work before reducing seats.",
                )
        target = user["id"]
        if action == "directory-access" or (
            action == "invite"
            and (
                user["role"] == "Facility admin"
                # A doctor who will also run the clinic.
                or user["role"] in features.CLINICAL
                and data.get("directoryScope")
            )
        ):
            check(
                not workspace(user["role"]),
                "Assign workspace coverage from Team & services.",
                403,
            )
            grant = data.get("directoryScope", "*" if action == "invite" else "")
            if grant not in ("", "*"):
                require(isinstance(grant, str), "Choose a facility.")
                site = tx.get(key(code, DIRECTORY_KEY), {}).get("items", {}).get(grant)
                check(
                    site and site["kind"] == "facility" and site["active"],
                    "Choose an active facility.",
                )
            if action == "directory-access":
                check(
                    user.get("directoryScope", "") == data.get("previous", ""),
                    "Access changed. Refresh the team.",
                )
            user["directoryScope"] = grant
        if action == "prescriber":
            require(user["role"] in ("Doctor", "Dentist"), "Select a clinician.")
            user["registration"] = string(data.get("registration", ""), 80, True)
        elif action != "directory-access":
            user.update(enabled=False, sessions={}, mfa_sessions=[])
            for field in ("invite", "expires", "seed", "totp", "last_totp"):
                user.pop(field, None)
            if action != "disable":
                result["invite"] = stage_invitation(user)
        roster[mobile] = summary(user)
        tx.put(user_key, user)
        tx.put(key(code, ROSTER), roster)
    else:
        require(False, "Unknown administration command.")
    tx.put(
        "org-audit-" + uuid4().hex,
        dict(
            actor=actor["id"],
            action=action,
            clinic=code,
            target=target,
            coverage=cover,
            scope=user.get("directoryScope", "") if target else "",
            at=now.isoformat(),
        ),
    )
    return {**result, **dashboard(tx, code)}


def activate(store, data, *, owner=False):
    mobile = phone_number(string(data.get("phone"), 24))
    token = digest(string(data.get("invite"), 128))

    def verify(get):
        user = get(staff_key(mobile))
        check(
            user
            and (user.get("role") == "Owner") == owner
            and not user["enabled"]
            and user.get("expires", 0) > time.time()
            and secrets.compare_digest(user["invite"], token),
            "Invalid or expired invitation.",
            403,
        )
        return user

    user = store.run(lambda get, put: verify(get))
    if data.get("action") == "prepare":
        return dict(name=user["name"], seed=user["seed"])
    require(data.get("action") == "finish", "Choose a staff activation step.")
    password = string(data.get("password"), 128)
    require(
        len(password) >= 15 and password == data.get("password"),
        "Use 15–128 characters without surrounding spaces.",
    )
    code = string(data.get("code"), 6)
    require(
        code.isascii() and code.isdecimal() and pyotp.TOTP(user["seed"]).verify(code),
        "Check your authenticator code.",
    )
    encoded = hasher.hash(password)

    def commit(get, put):
        current = verify(get)
        check(current == user, "Invitation changed.")
        roster = get(ROSTER) or {}
        if not owner and current["role"] in features.CLINICAL:
            features.seats(get("live") or {}, roster, today())
        current.update(
            enabled=True,
            password=encoded,
            totp=current.pop("seed"),
            failures=[],
            last_totp=int(time.time()) // 30,
        )
        del current["invite"], current["expires"]
        if not owner:
            roster[mobile] = summary(current)
            put(ROSTER, roster)
        put(staff_key(mobile), current)
        return {"ok": True}

    return store.run(commit)


def routes(root, store, admin_enabled, cloud):
    router = APIRouter()

    @router.get("/api/case-studies/{token}")
    def publication(token: str):
        from backend.admin.case_study import render

        return render(root(), token)

    @router.post("/api/activate")
    def setup(data: dict):
        return activate(store(), data)

    if not admin_enabled:
        return router

    def owners():
        return scope(root(), OWNERS)

    @router.post("/api/admin/activate")
    def enroll(data: dict):
        return activate(owners(), data, owner=True)

    @router.post("/api/admin/password")
    def change(data: dict, request: Request, response: Response):
        rotate(owners(), request.cookies.get(COOKIE, ""), data)
        response.delete_cookie(
            COOKIE,
            path="/",
            secure=cloud or external(),
            httponly=True,
            samesite="strict",
        )
        return {"ok": True}

    @router.post("/api/admin/login")
    def enter(data: dict, response: Response):
        session = login(
            owners(),
            owner_mobile(owners(), data.get("phone")),
            string(data.get("password"), 128),
            string(data.get("code", ""), 6, True),
            owner=True,
        )
        response.set_cookie(
            COOKIE,
            session,
            secure=cloud or external(),
            httponly=True,
            samesite="strict",
            path="/",
            max_age=1800,
        )
        return {"ok": True}

    @router.post("/api/admin")
    def console(request: Request, response: Response, data: dict):
        def run(get, put):
            tx = Batch(get)
            logout = data.get("action") == "logout"
            actor = authenticate(
                lambda k: tx.get(key(OWNERS, k)),
                request.cookies.get(COOKIE, ""),
                (lambda k, v: tx.put(key(OWNERS, k), v)) if logout else None,
                owner=True,
            )
            check(actor["role"] == "Owner", "Administrator required.", 403)
            if logout:
                response.delete_cookie(
                    COOKIE,
                    path="/",
                    secure=cloud or external(),
                    httponly=True,
                    samesite="strict",
                )
                result = {"ok": True}
            elif str(data.get("action", "")).startswith("ops-"):
                from backend.admin.operations import control as operations

                result = operations(tx, actor, data, today())
            elif str(data.get("action", "")).startswith("support-"):
                from backend.admin.support import control as assist

                result = assist(tx, actor, data, today())
            elif str(data.get("action", "")).startswith("partners-"):
                from backend.interop.partners import manage as manage_partners

                result = manage_partners(tx, actor, data, today())
            elif str(data.get("action", "")).startswith("pilot-"):
                from backend.admin.pilot import control

                result = control(tx, actor, data, today())
            elif str(data.get("action", "")).startswith("features"):
                handle, _, token = request.cookies[COOKIE].partition(".")
                expiry = tx.get(key(OWNERS, handle))["sessions"][digest(token)]
                result = management.control(
                    tx, actor, data, today(), expiry - time.time() > 1500
                )
            elif data.get("action") == "list":
                result = dashboard(tx, data.get("clinic") or default_id())
            else:
                result = manage(tx, actor, data)
            tx.flush(put)
            return result

        return root().run(run)

    return router
