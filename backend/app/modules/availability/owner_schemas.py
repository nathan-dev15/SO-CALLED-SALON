"""Shapes of `/api/v1/partner/availability` (owner availability, stage 1 contract).

`weekday` is ISO 1 (Monday) to 7 (Sunday); minutes are counted from midnight in India.
"""

import datetime as dt
import re
from collections import Counter
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

MAX_RANGES = 28
MAX_PERIODS = 4  # open periods of one day
LEAVE_DAYS = 62
MAX_DATES = 31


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


def _no_nul(value: str) -> str:
    if "\x00" in value:  # PostgreSQL text refuses it
        raise ValueError("a character is not allowed")
    return value


def _unique(days: list[dt.date]) -> list[dt.date]:
    if len(set(days)) != len(days):
        raise ValueError("a date is repeated")
    return sorted(days)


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
    if max(Counter(h.weekday for h in ordered).values()) > MAX_PERIODS:
        raise ValueError("too many periods on one day")
    return ordered


class _OptionalWeek(_Body):
    """`null` means the salon's hours."""

    hours: list[Hours] | None = Field(default=None, max_length=MAX_RANGES)

    @model_validator(mode="after")
    def check_week(self) -> Self:
        if self.hours is not None:
            self.hours = _a_week(self.hours)
        return self


SlotInterval = Literal[5, 10, 15, 20, 30, 60]
Notice = Literal[0, 5, 10, 15, 30, 60, 120]
MAX_SERVICES = 500


class SaveHours(_OptionalWeek):
    version: str = Field(max_length=64)
    hours: list[Hours] | None = Field(max_length=MAX_RANGES)  # required, may be null
    slot_interval_minutes: SlotInterval | None = None  # left out: the stored one stays


class DateRange(_Body):
    first: Day = Field(alias="from")
    last: Day = Field(alias="to")


class Period(_Body):
    start_minute: int = Field(ge=0, le=1439)
    end_minute: int = Field(ge=1, le=1440)

    @model_validator(mode="after")
    def in_order(self) -> Self:
        if self.end_minute <= self.start_minute:
            raise ValueError("the end must be after the start")
        return self


def _a_day(periods: list[Period]) -> list[Period]:
    ordered = sorted(periods, key=lambda p: p.start_minute)
    for first, second in zip(ordered, ordered[1:], strict=False):
        if second.start_minute < first.end_minute:
            raise ValueError("periods of one day must not overlap")
    return ordered


Dates = Annotated[list[Day], Field(min_length=1, max_length=MAX_DATES), AfterValidator(_unique)]
DayPeriods = Annotated[
    list[Period], Field(min_length=1, max_length=MAX_PERIODS), AfterValidator(_a_day)
]


class DateHours(_Body):
    """`hours` of `null` returns the dates to the weekly schedule."""

    dates: Dates
    hours: DayPeriods | None


class SaveDateHours(DateHours):
    version: str = Field(max_length=64)
    slot_interval_minutes: SlotInterval | None = None


class SaveRules(_Body):
    version: str = Field(max_length=64)
    slot_interval_minutes: SlotInterval
    advance_notice_minutes: Notice
    accepts_bookings: StrictBool
    excluded_service_ids: list[UUID] = Field(max_length=MAX_SERVICES)

    @field_validator("excluded_service_ids")
    @classmethod
    def once_each(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("a service is repeated")
        return sorted(value)


class SaveSettings(_Body):
    """At least one. `advance_booking_weeks` of `null` is the rolling 60 days."""

    stylists_can_edit: StrictBool | None = None
    advance_booking_weeks: Annotated[int, Field(strict=True, ge=1, le=4)] | None = None

    @model_validator(mode="after")
    def something(self) -> Self:
        given = self.model_fields_set
        if not given or ("stylists_can_edit" in given and self.stylists_can_edit is None):
            raise ValueError("give a setting to change")
        return self


class LeaveDays(_Body):
    """Every day `from` one `to` another, or the chosen `dates`."""

    first: Day | None = Field(default=None, alias="from")
    last: Day | None = Field(default=None, alias="to")
    dates: (
        Annotated[list[Day], Field(min_length=1, max_length=LEAVE_DAYS), AfterValidator(_unique)]
        | None
    ) = None

    @model_validator(mode="after")
    def one_form(self) -> Self:
        given = self.model_fields_set & {"first", "last", "dates"}
        ranged = given == {"first", "last"} and None not in (self.first, self.last)
        listed = given == {"dates"} and self.dates is not None
        if not (ranged or listed):
            raise ValueError("give `from` and `to`, or `dates`")
        return self


Note = Annotated[Reason, AfterValidator(_no_nul)]


class NewLeave(LeaveDays):
    reason: Note = ""


class BlockSpan(Period):
    first: Day = Field(alias="from")
    last: Day = Field(alias="to")


class NewBlock(BlockSpan):
    reason: Note = ""


class Check(_OptionalWeek):
    """Exactly one of `hours` (null: the salon's), `leave`, `date_hours` and `block`."""

    leave: LeaveDays | None = None
    date_hours: DateHours | None = None
    block: BlockSpan | None = None

    @model_validator(mode="after")
    def one_of_them(self) -> Self:
        given = self.model_fields_set
        if len(given) != 1 or any(
            name != "hours" and getattr(self, name) is None for name in given
        ):
            raise ValueError("give one change to check")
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


class DatePeriod(BaseModel):
    date: dt.date
    start_minute: int
    end_minute: int


class Block(DatePeriod):
    group_id: UUID
    reason: str


class BookingRules(BaseModel):
    slot_interval_minutes: int
    advance_notice_minutes: int
    accepts_bookings: bool
    excluded_service_ids: list[UUID]
    version: str


class BookingWindow(BaseModel):
    weeks: int | None
    open_until: dt.date
    next_opening: dt.date | None


class AdvanceBooking(BookingWindow):
    choices: list[BookingWindow]


class Stylist(BaseModel):
    id: UUID
    name: str
    specialty: str
    branch_ids: list[UUID]
    own_hours: bool
    version: str
    hours: list[Hours]
    leave: list[LeaveDay]
    date_hours: list[DatePeriod]
    blocks: list[Block]
    rules: BookingRules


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
    stylists_can_edit: bool
    advance_booking: AdvanceBooking
    closures: list[Closure]
    stylists: list[Stylist]
    bookings: list[Booking]


class Saved(BaseModel):
    version: str
    changed: bool


class HoursSaved(Saved):
    rules_version: str


class SettingsSaved(BaseModel):
    changed: bool


class Added(BaseModel):
    added: int


class Removed(BaseModel):
    removed: int


class BlockAdded(BaseModel):
    added: int
    group_id: UUID


class Conflict(BaseModel):
    id: UUID
    customer_name: str
    starts_at: datetime
    ends_at: datetime


class Conflicts(BaseModel):
    conflicts: list[Conflict]


class Slot(BaseModel):
    start_minute: int
    reason: Literal["past", "too_soon", "booked", "break", "blocked"] | None


class PreviewAnswer(BaseModel):
    slots: list[Slot]
    closed_reason: (
        Literal[
            "past",
            "too_far",
            "holiday",
            "leave",
            "closed",
            "not_accepting",
            "service_not_offered",
        ]
        | None
    )
