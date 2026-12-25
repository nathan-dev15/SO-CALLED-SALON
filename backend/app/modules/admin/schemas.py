"""Request and response shapes of the Super Admin management routes."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import AppError
from app.core.schemas import Input, Name, Text


class StatusChange(Input):
    status: Literal["active", "suspended", "rejected"]


class NewCategory(Input):
    """`platform.categories`. The name is unique, ignoring case, retired rows included."""

    name: Name
    description: Text = ""


class CategoryChanges(Input):
    """A category is retired with `active: false`; there is no delete."""

    name: Name | None = None
    description: Text | None = None
    active: bool | None = None


class StatusChanged(BaseModel):
    status: str


class SettingsChanges(Input):
    booking_hold_minutes: Annotated[int, Field(ge=1, le=60)] | None = None
    max_sessions: Annotated[int, Field(ge=1, le=20)] | None = None
    home_snow_enabled: bool | None = None


class SettingsUpdate(BaseModel):
    """`PATCH {id, values}` where the one settings row is called `platform`, not a UUID."""

    model_config = ConfigDict(extra="forbid")

    id: Literal["platform"]
    values: SettingsChanges


# ── Query filters ─────────────────────────────────────────────────────────

AppointmentStatusFilter = Literal["confirmed", "completed", "cancelled", "no_show"]

# A range a report, an audit page or an appointment page may span. Longer is refused rather
# than silently cut, so a caller never mistakes a part of the answer for the whole of it.
MAX_RANGE_DAYS = 366


@dataclass(frozen=True)
class DateRange:
    """India dates (`Asia/Kolkata`), both ends included. `None` means "no bound"."""

    since: date | None = None
    until: date | None = None

    def days(self, default_span: int, *, today: date) -> tuple[date, date]:
        """The range to report on, filled in from `today` where an end was not given."""
        until = self.until or today
        since = self.since or until - timedelta(days=default_span - 1)
        if (until - since).days + 1 > MAX_RANGE_DAYS:
            raise AppError(422, message=f"A range covers at most {MAX_RANGE_DAYS} days")
        return since, until


NO_RANGE = DateRange()  # "no bound at either end"; a shared, immutable default


def date_range(
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
) -> DateRange:
    if date_from and date_to and date_from > date_to:
        raise AppError(422, message="`from` must not be after `to`")
    return DateRange(date_from, date_to)
