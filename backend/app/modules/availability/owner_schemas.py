"""Shapes of `/api/v1/partner/availability` (owner availability, stage 1 contract).

`weekday` is ISO 1 (Monday) to 7 (Sunday); minutes are counted from midnight in India.
"""

import datetime as dt
import re
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

MAX_RANGES = 28
LEAVE_DAYS = 62


def _written_as_date(value: object) -> object:
    """YYYY-MM-DD only: on its own, `date` also reads timestamps and date-times."""
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return value
    if isinstance(value, dt.date) and not isinstance(value, datetime):
        return value
    raise ValueError("expected YYYY-MM-DD")


Day = Annotated[dt.date, BeforeValidator(_written_as_date)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hours(_Body):
    weekday: int = Field(ge=1, le=7)
    start_minute: int = Field(ge=0, le=1439)
    end_minute: int = Field(ge=1, le=1440)


def _a_week(hours: list[Hours]) -> list[Hours]:
    """At least one range (none would mean the salon's hours), and no overlap on a day."""
    if not hours:
        raise ValueError("a week needs at least one open day")
    ordered = sorted(hours, key=lambda h: (h.weekday, h.start_minute))
    if any(h.end_minute <= h.start_minute for h in ordered):
        raise ValueError("the end must be after the start")
    for first, second in zip(ordered, ordered[1:], strict=False):
        if first.weekday == second.weekday and second.start_minute < first.end_minute:
            raise ValueError("periods of one day must not overlap")
    return ordered


class _OptionalWeek(_Body):
    """`null` means the salon's hours."""

    hours: list[Hours] | None = Field(default=None, max_length=MAX_RANGES)

    @model_validator(mode="after")
    def check_week(self) -> Self:
        if self.hours is not None:
            self.hours = _a_week(self.hours)
        return self


class SaveHours(_OptionalWeek):
    version: str = Field(max_length=64)
    hours: list[Hours] | None = Field(max_length=MAX_RANGES)  # required, may be null


class DateRange(_Body):
    first: Day = Field(alias="from")
    last: Day = Field(alias="to")


class NewLeave(DateRange):
    reason: Reason = ""

    @model_validator(mode="after")
    def no_nul(self) -> Self:
        if "\x00" in self.reason:  # PostgreSQL text refuses it
            raise ValueError("a character is not allowed")
        return self


class Check(_OptionalWeek):
    """Exactly one of `hours` (null: the salon's) and `leave`."""

    leave: DateRange | None = None

    @model_validator(mode="after")
    def one_of_them(self) -> Self:
        given = self.model_fields_set & {"hours", "leave"}
        if len(given) != 1 or ("leave" in given and self.leave is None):
            raise ValueError("give either `hours` or `leave`")
        return self


class Preview(_OptionalWeek):
    """Without `hours` the stored hours apply."""

    date: Day
    service_id: UUID


class Branch(BaseModel):
    id: UUID
    name: str


class Service(BaseModel):
    id: UUID
    name: str
    duration_minutes: int


class Closure(BaseModel):
    date: dt.date
    name: str


class LeaveDay(BaseModel):
    date: dt.date
    reason: str


class Stylist(BaseModel):
    id: UUID
    name: str
    specialty: str
    branch_ids: list[UUID]
    own_hours: bool
    version: str
    hours: list[Hours]
    leave: list[LeaveDay]


class Booking(BaseModel):
    id: UUID
    stylist_id: UUID
    customer_name: str
    starts_at: datetime
    ends_at: datetime
    status: Literal["confirmed", "completed", "no_show"]


class Availability(BaseModel):
    today: dt.date
    now_minute: int
    salon_name: str
    branches: list[Branch]
    services: list[Service]
    salon_hours: list[Hours]
    closures: list[Closure]
    stylists: list[Stylist]
    bookings: list[Booking]


class Saved(BaseModel):
    version: str
    changed: bool


class Added(BaseModel):
    added: int


class Removed(BaseModel):
    removed: int


class Conflict(BaseModel):
    id: UUID
    customer_name: str
    starts_at: datetime
    ends_at: datetime


class Conflicts(BaseModel):
    conflicts: list[Conflict]


class Slot(BaseModel):
    start_minute: int
    reason: Literal["past", "too_soon", "booked", "break"] | None


class PreviewAnswer(BaseModel):
    slots: list[Slot]
    closed_reason: Literal["past", "too_far", "holiday", "leave", "closed"] | None
