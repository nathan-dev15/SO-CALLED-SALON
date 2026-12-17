"""`/api/v1/booking/*` (API_CONTRACT.md, Customer booking; design 7.2).

Availability (`POST /booking/availability`) is a separate, not-yet-built task (sprint-04
S4-03 proper, see the TASK_QUEUE); it does not touch the database, so it does not belong in
this module's transaction-wrapping style. `GET /booking/holds/active` and
`GET /booking/appointments/{appointment_id}` are not in the contract -- they were asked for
directly, for reading the caller's own state; the frontend does not call them today.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database
from app.api.services import get_caller
from app.core.caller import Caller
from app.core.permissions import Role
from app.modules.booking import service
from app.modules.booking.schemas import (
    AppointmentResponse,
    CancelRequest,
    ConfirmRequest,
    HoldCreateRequest,
    HoldResponse,
    ReleaseRequest,
    ReleaseResponse,
)
from app.modules.identity.principal import Principal

router = APIRouter(prefix="/api/v1/booking")


@router.post("/holds")
def create_hold(
    body: HoldCreateRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> HoldResponse:
    return service.create_hold(db, customer_id=principal.user_id, body=body)


@router.post("/confirm")
def confirm_hold(
    body: ConfirmRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
    caller: Caller = Depends(get_caller),
) -> AppointmentResponse:
    return service.confirm_hold(db, customer_id=principal.user_id, caller=caller, body=body)


@router.post("/release")
def release_hold(
    body: ReleaseRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> ReleaseResponse:
    return service.release_hold(db, customer_id=principal.user_id, body=body)


@router.post("/cancel")
def cancel_appointment(
    body: CancelRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
    caller: Caller = Depends(get_caller),
) -> AppointmentResponse:
    return service.cancel_appointment(db, customer_id=principal.user_id, caller=caller, body=body)


@router.get("/holds/active")
def active_hold(
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> HoldResponse:
    found = service.active_hold(db, customer_id=principal.user_id)
    if found is None:
        raise service.not_found()
    return found


@router.get("/appointments/{appointment_id}")
def get_appointment(
    appointment_id: UUID,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> AppointmentResponse:
    found = service.get_appointment(
        db, customer_id=principal.user_id, appointment_id=appointment_id
    )
    if found is None:
        raise service.not_found()
    return found
