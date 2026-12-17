"""`POST /api/v1/booking/*` and `GET /api/v1/customer/appointments` (T3/T4/T5)."""

from fastapi import APIRouter, Depends, Response

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database
from app.core.permissions import Role
from app.modules.booking import service
from app.modules.booking.schemas import (
    AppointmentResponse,
    AvailabilityRequest,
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


@router.post("/availability", dependencies=[Depends(_customer_access)])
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
        )


@router.post("/holds", dependencies=[Depends(_customer_access)])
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


@router.post("/confirm", dependencies=[Depends(_customer_access)])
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


@router.post("/release", dependencies=[Depends(_customer_access)])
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


@router.post("/cancel", dependencies=[Depends(_customer_access)])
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


@customer_router.delete(
    "/account",
    status_code=204,
    dependencies=[Depends(_customer_list_access)],
)
def delete_account(
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_customer_list_access),
) -> Response:
    """D-018 rule 7: cancel all future confirmed bookings when a customer deletes their account."""
    with db.transaction() as session:
        service.cancel_future_bookings_for_user(session, customer_id=principal.user_id)
    return Response(status_code=204)
