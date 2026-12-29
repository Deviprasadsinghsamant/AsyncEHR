from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Key = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Label = Annotated[
    str, StringConstraints(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
]
Clock = Annotated[
    str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):(?:00|15|30|45)$")
]


class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Item(Model):
    id: Key | None = None
    active: bool = Field(default=True, strict=True)


class Named(Item):
    name: Label


class Facility(Named):
    kind: Literal["facility"]
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    currency: Literal["INR"] = "INR"


class DoctorInvitation(Model):
    name: Label
    phone: str = Field(min_length=10, max_length=24)


class Specialty(Named):
    kind: Literal["specialty"]


class Department(Named):
    kind: Literal["department"]
    facility: Key


class Room(Named):
    kind: Literal["room"]
    facility: Key
    resource: Literal["Room", "Chair", "Equipment"] = "Room"


class Service(Named):
    kind: Literal["service"]
    facility: Key
    department: Key
    specialty: Key
    duration: Literal[15, 30, 45, 60, 90] = 30
    fee: int | None = Field(None, ge=0, le=100000000, strict=True)
    intake: bool = Field(False, strict=True)
    setup: Literal[0, 15, 30] = 0
    cleanup: Literal[0, 15, 30] = 0
    equipment: list[Key] = Field(default_factory=list, max_length=4)


class Practitioner(Item):
    kind: Literal["practitioner"]
    id: Key
    account: Key
    authority: Label | None = None
    registration: Label | None = None
    validThrough: date | None = None

    @model_validator(mode="after")
    def credential(self):
        if bool(self.registration) != bool(self.authority) or (
            self.validThrough and not self.registration
        ):
            raise ValueError("Incomplete credential")
        return self


class Assignment(Item):
    kind: Literal["assignment"]
    practitioner: Key
    facility: Key
    room: Key
    service: Key
    start: date
    end: date | None = None
    weekdays: list[Annotated[int, Field(strict=True, ge=0, le=6)]] = Field(
        min_length=1, max_length=7
    )
    opens: Clock
    closes: Clock
    leaveFrom: date | None = None
    leaveThrough: date | None = None

    @model_validator(mode="after")
    def valid_interval(self):
        if (
            (self.end and self.end < self.start)
            or self.opens >= self.closes
            or len(set(self.weekdays)) != len(self.weekdays)
        ):
            raise ValueError("Invalid duty window")
        if (self.leaveFrom or self.leaveThrough) and not (
            self.leaveFrom
            and self.leaveThrough
            and self.start
            <= self.leaveFrom
            <= self.leaveThrough
            <= (self.end or date.max)
        ):
            raise ValueError("Leave must be within this assignment")
        return self


Row = Annotated[
    Facility | Department | Room | Specialty | Service | Assignment | Practitioner,
    Field(discriminator="kind"),
]


class Command(Model):
    request_id: UUID
    revision: int = Field(ge=0, strict=True)
    action: Literal["initialize", "save"]
    solo: bool = Field(True, strict=True)
    preview: str = Field("", max_length=64)
    item: Row | None = None

    @model_validator(mode="after")
    def check_action(self):
        if (self.action == "save") != (self.item is not None):
            raise ValueError("Expected a directory item")
        return self
