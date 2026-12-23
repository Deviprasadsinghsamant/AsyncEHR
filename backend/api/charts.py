from fastapi import APIRouter, Request, Response

from backend.auth.portal import portal_login
from backend.auth.staff import SESSION_AGE, digest
from backend.clinical.privacy import privacy
from backend.clinical.records import Action
from backend.clinical.service import perform
from backend.infrastructure.tenants import cookie_name


def charts(store, staff_cookie, portal_cookie, demo, cloud):
    router = APIRouter()

    @router.post("/api/care")
    def care(request: Request, data: Action):
        return perform(
            store(),
            request.cookies.get(cookie_name(staff_cookie), ""),
            data,
            demo=demo(),
        )

    @router.post("/api/portal/login")
    def patient_login(data: dict, response: Response):
        value = portal_login(store(), data)
        response.set_cookie(
            cookie_name(portal_cookie),
            value,
            max_age=SESSION_AGE,
            httponly=True,
            secure=cloud,
            samesite="strict",
        )
        return {"ok": True}

    @router.post("/api/portal/logout")
    def patient_logout(request: Request, response: Response):
        account, _, token = request.cookies.get(
            cookie_name(portal_cookie), ""
        ).partition(".")

        def revoke(get, put):
            key = "portal-" + digest(account)
            user = get(key)
            if user and user.get("session") == digest(token):
                user["session"] = ""
                put(key, user)

        store().run(revoke)
        response.delete_cookie(
            cookie_name(portal_cookie), secure=cloud, httponly=True, samesite="strict"
        )
        return {"ok": True}

    @router.post("/api/portal/privacy")
    def account(request: Request, data: dict, response: Response):
        result = privacy(
            store(), request.cookies.get(cookie_name(portal_cookie), ""), data
        )
        if data["action"] == "change-password":
            response.delete_cookie(
                cookie_name(portal_cookie),
                secure=cloud,
                httponly=True,
                samesite="strict",
            )
        return result

    @router.post("/api/portal")
    def patient_records(request: Request, data: Action):
        return perform(
            store(),
            request.cookies.get(cookie_name(portal_cookie), ""),
            data,
            portal=True,
            demo=demo(),
        )

    return router
