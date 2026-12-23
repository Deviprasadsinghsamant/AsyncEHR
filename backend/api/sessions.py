from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.auth.staff import SESSION_AGE, authenticate, login
from backend.infrastructure.tenants import cookie_name


def sessions(store, staff_cookie, portal_cookie, cloud):
    router = APIRouter()

    class Credentials(BaseModel):
        phone: str = Field(max_length=24)
        code: str = Field(default="", max_length=6)
        password: str = Field(max_length=128)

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

    @router.post("/api/logout")
    def sign_out(request: Request, response: Response):
        try:
            store().run(
                lambda get, put: authenticate(
                    get, request.cookies.get(cookie_name(staff_cookie), ""), put
                )
            )
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
        response.delete_cookie(
            cookie_name(staff_cookie), secure=cloud, httponly=True, samesite="strict"
        )
        return {"ok": True}

    return router
