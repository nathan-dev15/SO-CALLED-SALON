"""Request and response schemas for the booking routes (BOOKING_API_PREP.md T3/T4)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field  # noqa: E402

# ---------------------------------------------------------------------------
# Availability
# ---------------------------------------------------------------------------


class AvailabilityRequest(BaseModel):
    salon_id: UUID  # branch id
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    stylist_id: UUID | None = None
    date: str  # YYYY-MM-DD in India timezone
    reschedule_id: UUID | None = None  # the caller's appointment being moved


class SlotResponse(BaseModel):
    id: str  # slot_id e.g. "20270115T0630Z"
    start: datetime
    end: datetime
    total: Decimal  # with the stylist a hold on this time would pick


class AvailableDatesRequest(BaseModel):
    salon_id: UUID  # branch id
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    stylist_id: UUID | None = None
    reschedule_id: UUID | None = None


class AvailableDatesResponse(BaseModel):
    dates: list[date]  # India dates with at least one free time
    open_until: date
    next_opening: date | None  # the Monday more dates open; None for the rolling 60 days


# ---------------------------------------------------------------------------
# Hold
# ---------------------------------------------------------------------------


class HoldRequest(BaseModel):
    salon_id: UUID
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    stylist_id: UUID | None = None
    date: str
    slot_id: str
    request_id: UUID
    reschedule_id: UUID | None = None


class HoldResponse(BaseModel):
    id: UUID
    expires_at: datetime
    total: Decimal
    currency: str = "INR"


# ---------------------------------------------------------------------------
# Confirm
# ---------------------------------------------------------------------------


class ConfirmRequest(BaseModel):
    hold_id: UUID
    request_id: UUID


class AppointmentResponse(BaseModel):
    id: UUID
    salon_id: UUID  # branch id
    salon_name: str
    start: datetime
    status: str
    total: Decimal
    can_cancel: bool
    can_reschedule: bool
    stylist_name: str | None = None
    services: list[str] | None = None


# ---------------------------------------------------------------------------
# Release
# ---------------------------------------------------------------------------


class ReleaseRequest(BaseModel):
    hold_id: UUID


class ReleaseResponse(BaseModel):
    released: bool


# ---------------------------------------------------------------------------
# Cancel (T5)
# ---------------------------------------------------------------------------


class CancelRequest(BaseModel):
    appointment_id: UUID
