"""Request and response bodies (API_CONTRACT.md, Customer booking; `model.ts`).

`Selection` in the contract is `{salon_id, service_ids, stylist_id?, date}` plus a `slot_id`
resolved by `POST /booking/availability`. That endpoint does not exist yet (sprint 4 task
S4-03 in `docs/sprints/sprint-04/TASK_QUEUE.md`), so `HoldCreateRequest` takes `starts_at`
directly instead of `slot_id` + `date`. This is a deliberate, temporary gap: once slots are
resolved server-side, this request should go back to taking an opaque `slot_id` and recompute
`starts_at` itself, exactly as DATABASE_DESIGN.md 4.3 and BACKEND_API_DESIGN.md 7.2 describe
("the server recomputes and rechecks everything at hold time"). See the PR description.

`salon_id` is the branch id (BACKEND_API_DESIGN.md A2: "one listing per branch").
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HoldCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    salon_id: UUID
    stylist_id: UUID | None = None  # None: "any available" (design 4.2, 4.3)
    service_ids: list[UUID] = Field(min_length=1, max_length=20)
    starts_at: datetime  # stand-in for slot_id + date until S4-03 exists; see module docstring
    request_id: UUID

    @field_validator("service_ids")
    @classmethod
    def _unique(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("service_ids must be unique")
        return value

    @field_validator("starts_at")
    @classmethod
    def _offset_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("starts_at needs a UTC offset")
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
