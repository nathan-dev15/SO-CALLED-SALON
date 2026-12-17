"""`POST /api/v1/booking/availability`, `/holds`, `/confirm`, `/release` (T3/T4)."""

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database
from app.core.permissions import Role
from app.modules.booking import service
from app.modules.booking.schemas import (
    AppointmentResponse,
    AvailabilityRequest,
    ConfirmRequest,
    HoldRequest,
    HoldResponse,
    ReleaseRequest,
    ReleaseResponse,
    SlotResponse,
)
from app.modules.identity.principal import Principal

router = APIRouter(prefix="/api/v1/booking")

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
