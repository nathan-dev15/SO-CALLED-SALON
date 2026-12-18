"""`/api/v1/booking/*` (API_CONTRACT.md, Customer booking; design 7.2).

`POST /booking/availability` (sprint-04 S4-03) does no DB writes, but it does read -- branch,
service, stylist, hours, closures and live claims -- so it uses the same `CallerDatabase`
transaction as every other route here rather than standing apart. `GET /booking/holds/active`
and `GET /booking/appointments/{appointment_id}` are not in the contract -- they were asked for
directly, for reading the caller's own state; the frontend does not call them today.

Rate limits (design 9, `app/core/rate_limit.py`): availability, hold and confirm/release/cancel
each get a booking-specific per-account limit, counted in addition to (and tighter than) the
generic `ACCOUNT_READS`/`ACCOUNT_WRITES` that `current_principal` already counts for every
signed-in call. `/holds/active` and `/appointments/{id}` are extras not in design 9's table, so
they keep only that generic default.
"""

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.access import allow, current_principal
from app.api.scope import CallerDatabase, caller_database
from app.api.services import get_caller, get_services
from app.core.caller import Caller
from app.core.permissions import Role
from app.core.rate_limit import (
    BOOKING_AVAILABILITY,
    BOOKING_HOLD,
    BOOKING_MUTATE,
    Limit,
)
from app.modules.booking import service
from app.modules.booking.schemas import (
    AppointmentResponse,
    AvailabilityRequest,
    CancelRequest,
    ConfirmRequest,
    HoldCreateRequest,
    HoldResponse,
    ReleaseRequest,
    ReleaseResponse,
    Slot,
)
from app.modules.identity.principal import Principal

router = APIRouter(prefix="/api/v1/booking")


def _account_limit(limit: Limit) -> Callable[..., None]:
    """A route-level check for one booking-specific limit, keyed by the caller's account id.

    Depends on `current_principal` directly, not `allow(...)`, so it reuses the same request's
    already-authenticated principal (FastAPI caches a dependency by callable identity) instead
    of running authentication -- and the generic `ACCOUNT_READS`/`ACCOUNT_WRITES` count -- a
    second time.
    """

    def check(request: Request, principal: Principal = Depends(current_principal)) -> None:
        services = get_services(request)
        if services is not None and services.limiter is not None:
            services.limiter.count([(limit, str(principal.user_id))])

    return check


@router.post("/availability", dependencies=[Depends(_account_limit(BOOKING_AVAILABILITY))])
def get_availability(
    body: AvailabilityRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> list[Slot]:
    return service.get_availability(db, customer_id=principal.user_id, body=body)


@router.post("/holds", dependencies=[Depends(_account_limit(BOOKING_HOLD))])
def create_hold(
    body: HoldCreateRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> HoldResponse:
    return service.create_hold(db, customer_id=principal.user_id, body=body)


@router.post("/confirm", dependencies=[Depends(_account_limit(BOOKING_MUTATE))])
def confirm_hold(
    body: ConfirmRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
    caller: Caller = Depends(get_caller),
) -> AppointmentResponse:
    return service.confirm_hold(db, customer_id=principal.user_id, caller=caller, body=body)


@router.post("/release", dependencies=[Depends(_account_limit(BOOKING_MUTATE))])
def release_hold(
    body: ReleaseRequest,
    principal: Principal = Depends(allow(Role.CUSTOMER)),
    db: CallerDatabase = Depends(caller_database),
) -> ReleaseResponse:
    return service.release_hold(db, customer_id=principal.user_id, body=body)


@router.post("/cancel", dependencies=[Depends(_account_limit(BOOKING_MUTATE))])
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
