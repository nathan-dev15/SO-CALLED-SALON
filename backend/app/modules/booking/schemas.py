"""Request and response bodies (API_CONTRACT.md, Customer booking; `model.ts`).

`Selection` in the contract is `{salon_id, service_ids, stylist_id?, date}`. `salon_id` is the
branch id (BACKEND_API_DESIGN.md A2: "one listing per branch").

`HoldCreateRequest.slot_id` is the opaque value `POST /booking/availability` hands back on
each `Slot`: see `service.py`'s `encode_slot_id`/`decode_slot_id`. It carries only the start
instant -- `create_hold` still independently recomputes and rechecks everything else (branch,
services, stylist, overlap) from the rest of the request body, exactly as
BACKEND_API_DESIGN.md 7.2 says a hold must ("the server recomputes and rechecks everything at
hold time").
"""

from datetime import date as date_
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HoldCreateRequest(BaseModel):
    """The contract's `Selection` (`salon_id, service_ids, stylist_id?, date`) plus `slot_id`,
    `request_id`, `reschedule_id?` (API_CONTRACT.md: "`Selection` + `slot_id`, `request_id`
    (UUID), `reschedule_id?`"). `extra="forbid"` means every one of those fields must be
    declared here even though `create_hold` itself doesn't read `date` or `reschedule_id`:
    `slot_id` already carries the authoritative start instant (`decode_slot_id`), and
    `reschedule_id` has no effect yet -- the reschedule flow (sprint-04 S4-05) doesn't exist.
    """

    model_config = ConfigDict(extra="forbid")

    salon_id: UUID
    stylist_id: UUID | None = None  # None: "any available" (design 4.2, 4.3)
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    date: date_
    slot_id: str
    request_id: UUID
    reschedule_id: UUID | None = None

    @field_validator("service_ids")
    @classmethod
    def _unique(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("service_ids must be unique")
        return value


class HoldResponse(BaseModel):
    """The contract's `Hold`: `{id, expires_at, total, currency}`."""

    id: UUID
    expires_at: datetime
    total: float
    currency: Literal["INR"] = "INR"


class ConfirmRequest(BaseModel):
    """The contract's confirm body is `{hold_id, request_id}`: a second idempotency key,

    distinct from the hold's own `request_id`, enforced by `confirm_request_id` (DB design
    4.4). Named `request_id` here, matching the wire shape, not the hold's `request_id`.
    """

    model_config = ConfigDict(extra="forbid")

    hold_id: UUID
    request_id: UUID


class ReleaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hold_id: UUID


class ReleaseResponse(BaseModel):
    """`released: true` unless the hold had already turned into an appointment (BOOKING_SCENARIOS E7-E9)."""

    released: bool


class CancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    appointment_id: UUID


class AppointmentResponse(BaseModel):
    """The contract's `Appointment`.

    `can_reschedule` mirrors `can_cancel` for now: the reschedule flow (sprint-04 task S4-05)
    does not exist yet, so there is no extra "salon still taking bookings" check to add on top
    of the cancellation window. Documented gap; see the PR description.
    """

    id: UUID
    salon_id: UUID
    salon_name: str
    start: datetime
    status: str
    total: float
    can_cancel: bool
    can_reschedule: bool


class AvailabilityRequest(BaseModel):
    """The contract's `Selection`: `{salon_id, service_ids, stylist_id?, date}`."""

    model_config = ConfigDict(extra="forbid")

    salon_id: UUID
    stylist_id: UUID | None = None
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    date: date_  # the India calendar date; pydantic rejects an impossible one (422) for free

    @field_validator("service_ids")
    @classmethod
    def _unique(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("service_ids must be unique")
        return value


class Slot(BaseModel):
    """The contract's `Slot`: `{id, start, end}`. `id` is the opaque slot id for `holds`."""

    id: str
    start: datetime
    end: datetime
