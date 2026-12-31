from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.admin.support import desk
from backend.auth.staff import authenticate
from backend.clinical.records import Batch
from backend.infrastructure.tenants import cookie_name
from backend.scheduling.queue import today


class SupportAction(BaseModel):
    model_config = ConfigDict(extra="ignore")
    action: Literal["view", "ask", "reply", "close"]
    request_id: str = Field(max_length=40)
    id: str = Field("", max_length=32)
    category: str = Field("", max_length=40)
    text: str = Field("", max_length=2000)
    urgent: bool = False


def support(store, staff_cookie):
    router = APIRouter(prefix="/api/v2/support")

    def run(request, payload=None):
        def execute(get, put):
            tx = Batch(get)
            actor = authenticate(
                tx.get,
                request.cookies.get(cookie_name(staff_cookie), ""),
                directory=True,
            )
            result = desk(tx, actor, payload, today())
            tx.flush(put)
            return result

        return store().run(execute)

    @router.get("")
    def requests(request: Request):
        return run(request)

    @router.post("")
    def send(request: Request, command: SupportAction):
        payload = command.model_dump()
        return run(request, None if command.action == "view" else payload)

    return router
