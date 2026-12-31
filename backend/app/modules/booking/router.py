"""`POST /api/v1/booking/*` and `GET /api/v1/customer/appointments` (T3/T4/T5).

Rate limits (design 9, `app/core/rate_limit.py`): availability, hold and confirm/release/
cancel each get a booking-specific per-account limit, counted in addition to (and tighter
than) the generic `ACCOUNT_READS`/`ACCOUNT_WRITES` that `current_principal` already counts
for every signed-in call. `/customer/appointments` and `/customer/account` are not in design
9's table, so they keep only that generic default.
"""

from collections.abc import Callable

from fastapi import APIRouter, Depends, Request

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database
from app.api.services import get_services
from app.core.permissions import Role
from app.core.rate_limit import (
    BOOKING_AVAILABILITY,
    BOOKING_DATES,
    BOOKING_HOLD,
    BOOKING_MUTATE,
    Limit,
)
from app.modules.booking import service
from app.modules.booking.schemas import (
    AppointmentResponse,
    AvailabilityRequest,
    AvailableDatesRequest,
    AvailableDatesResponse,
    CancelRequest,
    ConfirmRequest,
    HoldRequest,
    HoldResponse,
    ReleaseRequest,
    ReleaseResponse,
    SlotResponse,
)
from app.modules.identity.principal import Principal

router = APIRouter(prefix="/api/v1/booking")
# Separate router for /api/v1/customer routes added in T5
customer_router = APIRouter(prefix="/api/v1/customer")

_customer_access = allow(Role.CUSTOMER)


def _account_limit(limit: Limit) -> Callable[..., None]:
    """A route-level check for one booking-specific limit, keyed by the caller's account id.

    Depends on the same `_customer_access` singleton every route here already depends on, so
    FastAPI's per-request dependency cache (keyed by callable identity) reuses the already-
    authenticated principal instead of running authentication -- and the generic
    `ACCOUNT_READS`/`ACCOUNT_WRITES` count inside `current_principal` -- a second time.
    """

    def check(request: Request, principal: Principal = Depends(_customer_access)) -> None:
        services = get_services(request)
        if services is not None and services.limiter is not None:
            services.limiter.count([(limit, str(principal.user_id))])

    return check


@router.post(
    "/availability",
    dependencies=[Depends(_customer_access), Depends(_account_limit(BOOKING_AVAILABILITY))],
)
def booking_availability(
    body: AvailabilityRequest,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_access),
) -> list[SlotResponse]:
    with db.transaction() as session:
        return service.availability(
            session,
            customer_id=principal.user_id,
            branch_id=body.salon_id,
            service_ids=list(dict.fromkeys(body.service_ids)),
            stylist_id=body.stylist_id,
            date_str=body.date,
            reschedule_id=body.reschedule_id,
        )


@router.post(
    "/available-dates",
    dependencies=[Depends(_customer_access), Depends(_account_limit(BOOKING_DATES))],
)
def booking_available_dates(
    body: AvailableDatesRequest,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_access),
) -> AvailableDatesResponse:
    with db.transaction() as session:
        return service.available_dates(
            session,
            customer_id=principal.user_id,
            branch_id=body.salon_id,
            service_ids=list(dict.fromkeys(body.service_ids)),
            stylist_id=body.stylist_id,
            reschedule_id=body.reschedule_id,
        )


@router.post(
    "/holds",
    dependencies=[Depends(_customer_access), Depends(_account_limit(BOOKING_HOLD))],
)
def booking_hold(
    body: HoldRequest,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_access),
) -> HoldResponse:
    service_ids = list(dict.fromkeys(body.service_ids))
    with db.transaction() as session:
        return service.hold(
            session,
            customer_id=principal.user_id,
            branch_id=body.salon_id,
            service_ids=service_ids,
            stylist_id=body.stylist_id,
            date_str=body.date,
            slot_id_str=body.slot_id,
            request_id=body.request_id,
            reschedule_id=body.reschedule_id,
        )


@router.post(
    "/confirm",
    dependencies=[Depends(_customer_access), Depends(_account_limit(BOOKING_MUTATE))],
)
def booking_confirm(
    body: ConfirmRequest,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_access),
) -> AppointmentResponse:
    with db.transaction() as session:
        return service.confirm(
            session,
            customer_id=principal.user_id,
            hold_id=body.hold_id,
            request_id=body.request_id,
        )


@router.post(
    "/release",
    dependencies=[Depends(_customer_access), Depends(_account_limit(BOOKING_MUTATE))],
)
def booking_release(
    body: ReleaseRequest,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_access),
) -> ReleaseResponse:
    with db.transaction() as session:
        return service.release(
            session,
            customer_id=principal.user_id,
            hold_id=body.hold_id,
        )


@router.post(
    "/cancel",
    dependencies=[Depends(_customer_access), Depends(_account_limit(BOOKING_MUTATE))],
)
def booking_cancel(
    body: CancelRequest,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_access),
) -> AppointmentResponse:
    with db.transaction() as session:
        return service.cancel(
            session,
            customer_id=principal.user_id,
            appointment_id=body.appointment_id,
        )


# ---------------------------------------------------------------------------
# Customer appointment list (T5)
# ---------------------------------------------------------------------------

_customer_list_access = allow(Role.CUSTOMER)


@customer_router.get(
    "/appointments",
    dependencies=[Depends(_customer_list_access)],
)
def customer_appointments(
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_list_access),
) -> list[AppointmentResponse]:
    with db.transaction() as session:
        return service.list_appointments(session, customer_id=principal.user_id)
