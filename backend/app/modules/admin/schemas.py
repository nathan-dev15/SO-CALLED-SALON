"""Request and response shapes of the Super Admin management routes."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.errors import AppError
from app.core.schemas import Input, Name, Text

# A CSS hex colour: '#' and 3 or 6 hex digits, e.g. #d9f76e. Anything else is refused.
HexColour = Annotated[str, StringConstraints(pattern=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")]


class StatusChange(Input):
    status: Literal["active", "suspended", "rejected"]


def _gst_code_id_or_clear(value: str | None) -> str | None:
    """Keep `""`/`None`; otherwise require a valid UUID string. The service turns `""` into
    NULL and checks that the code is an active `salon_service` one."""
    if value in (None, ""):
        return value
    try:
        return str(UUID(value))
    except ValueError as bad:
        raise ValueError("not a valid GST code id") from bad


class NewCategory(Input):
    """`platform.categories`. The name is unique, ignoring case, retired rows included."""

    name: Name
    description: Text = ""
    # The id of a GST code to attach (an active `salon_service` code), or `""` for none.
    gst_code_id: str | None = None

    @field_validator("gst_code_id")
    @classmethod
    def _check_gst(cls, value: str | None) -> str | None:
        return _gst_code_id_or_clear(value)


class CategoryChanges(Input):
    """A category is retired with `active: false`; there is no delete."""

    name: Name | None = None
    description: Text | None = None
    active: bool | None = None
    gst_code_id: str | None = None

    @field_validator("gst_code_id")
    @classmethod
    def _check_gst(cls, value: str | None) -> str | None:
        return _gst_code_id_or_clear(value)


class StatusChanged(BaseModel):
    status: str


class SettingsChanges(Input):
    booking_hold_minutes: Annotated[int, Field(ge=1, le=60)] | None = None
    max_sessions: Annotated[int, Field(ge=1, le=20)] | None = None
    home_snow_enabled: bool | None = None
    home_theme_accent: HexColour | None = None
    home_hero_style: Literal["light", "dark"] | None = None
    # The id of an uploaded image to use as the promo banner. An empty string clears it; any
    # other value must be a UUID. The service turns "" into NULL and the UUID into the column.
    home_promo_banner_upload_id: str | None = None

    @field_validator("home_promo_banner_upload_id")
    @classmethod
    def _upload_id_or_clear(cls, value: str | None) -> str | None:
        if value in (None, ""):
            return value
        try:
            return str(UUID(value))
        except ValueError as bad:
            raise ValueError("not a valid upload id") from bad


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
