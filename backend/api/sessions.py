from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.auth.staff import SESSION_AGE, authenticate, lock, login, unlock
from backend.infrastructure.tenants import cookie_name


def sessions(store, staff_cookie, portal_cookie, cloud):
    router = APIRouter()

    class Credentials(BaseModel):
        phone: str = Field(max_length=24)
        code: str = Field(default="", max_length=6)
        password: str = Field(max_length=128)

    class SignOut(BaseModel):
        everywhere: bool = False

    @router.post("/api/login")
    def sign_in(data: Credentials, response: Response):
        cookie = login(store(), data.phone, data.password, data.code)
        response.set_cookie(
            cookie_name(staff_cookie),
            cookie,
            max_age=SESSION_AGE,
            httponly=True,
            secure=cloud,
            samesite="strict",
        )
        return {"ok": True}

    class Password(BaseModel):
        password: str = Field(max_length=128)

    @router.post("/api/lock")
    def pause(request: Request):
        cookie = request.cookies.get(cookie_name(staff_cookie), "")
        return {"name": lock(store(), cookie)}

    @router.post("/api/unlock")
    def resume(request: Request, data: Password):
        cookie = request.cookies.get(cookie_name(staff_cookie), "")
        unlock(store(), cookie, data.password)
        return {"ok": True}

    @router.post("/api/logout")
    def sign_out(request: Request, response: Response, data: SignOut | None = None):
        everywhere = bool(data and data.everywhere)

        def end(get, put):
            def save(key, user):
                if everywhere:
                    # Reminders also stop, because each one needs a live session.
                    user.update(sessions={}, mfa_sessions=[])
                put(key, user)

            authenticate(get, request.cookies.get(cookie_name(staff_cookie), ""), save)

        try:
            store().run(end)
        except HTTPException as exc:
            # Never imply that other devices were signed out when they were not.
            if exc.status_code != 401 or everywhere:
                raise
        response.delete_cookie(
            cookie_name(staff_cookie), secure=cloud, httponly=True, samesite="strict"
        )
        return {"ok": True}

    return router
