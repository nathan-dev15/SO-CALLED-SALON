"""Hold, confirm, release, cancel and the two reads, wrapping `app.db.booking` (design 7.2).

Every write here needs `app.tenant_id` set correctly before it touches `booking.stylist_claims`,
because that table's row security checks `tenant_id = app.current_tenant_id()` on insert,
update and delete (migration 0005's `OWN_TENANT`). `app.db.booking`'s functions all take
`tenant_id` as an explicit argument for the same reason. But the client never sends a tenant
id (the contract's booking calls carry `salon_id` only on `POST /booking/holds`; every other
call carries only `hold_id` or `appointment_id`), so each function below resolves the tenant
first and sets the scope before calling into `app.db.booking`:

    "A customer's `app.tenant_id` is taken from a branch the server has checked is bookable,
    or from the customer's own hold or appointment." (DATABASE_DESIGN.md 6)

`booking.holds` and `booking.appointments` SELECT for `salon_customer` is `customer_id =
app.current_user_id()` only (migration 0005's `OWN_CUSTOMER`) -- not tenant-scoped -- so the
lookups below that resolve a tenant from a hold or appointment id need no tenant context of
their own, and `_active_hold`/`_appointment_by_id` can read across tenants directly instead of
going through `app.db.booking.get_active_hold`/`get_appointment`, which both require a
tenant id the caller does not have yet. See the PR description for this gap.
"""

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.scope import CallerDatabase
from app.core.caller import Caller
from app.core.errors import AppError
from app.db import booking as booking_db
from app.db.models.booking import Appointment, Hold, HoldStatus
from app.db.models.salon import Branch, Tenant
from app.db.session import Scope, set_scope
from app.modules.booking.schemas import (
    AppointmentResponse,
    CancelRequest,
    ConfirmRequest,
    HoldCreateRequest,
    HoldResponse,
    ReleaseRequest,
    ReleaseResponse,
)

_HASH_SEPARATOR = "\x1f"  # ASCII unit separator: none of these fields can contain it


def not_found() -> AppError:
    return AppError(404)


def conflict() -> AppError:
    return AppError(409)


def unprocessable() -> AppError:
    return AppError(422)


def compute_request_hash(
    *,
    salon_id: UUID,
    service_ids: Sequence[UUID],
    stylist_id: UUID | None,
    starts_at: datetime,
) -> str:
    """BOOKING_SCENARIOS.md G8: salon id, sorted service ids, stylist id as sent, slot id,
    reschedule id. Neither slot id nor reschedule id exist yet (no availability endpoint, no
    reschedule flow: see `schemas.py`'s module docstring), so `starts_at` stands in for the
    slot id and there is no reschedule id term. A documented, temporary gap.
    """
    parts = [
        str(salon_id),
        ",".join(sorted(str(service_id) for service_id in service_ids)),
        str(stylist_id) if stylist_id is not None else "",
        starts_at.astimezone(UTC).isoformat(),
    ]
    return hashlib.sha256(_HASH_SEPARATOR.join(parts).encode()).hexdigest()


def _tenant_of_branch(session: Session, branch_id: UUID) -> UUID | None:
    """The branch's tenant, only if this branch is one `salon_customer` may see (active and

    published; migration 0003's row policy) -- the "branch the server has checked is
    bookable" the database design calls for.
    """
    return session.execute(
        select(Branch.tenant_id).where(Branch.id == branch_id)
    ).scalar_one_or_none()


def _tenant_of_hold(session: Session, customer_id: UUID, hold_id: UUID) -> UUID | None:
    return session.execute(
        select(Hold.tenant_id).where(Hold.customer_id == customer_id, Hold.id == hold_id)
    ).scalar_one_or_none()


def _tenant_of_appointment(
    session: Session, customer_id: UUID, appointment_id: UUID
) -> UUID | None:
    return session.execute(
        select(Appointment.tenant_id).where(
            Appointment.customer_id == customer_id, Appointment.id == appointment_id
        )
    ).scalar_one_or_none()


def _hold_response(hold: Hold) -> HoldResponse:
    return HoldResponse(id=hold.id, expires_at=hold.expires_at, total=float(hold.total))


def _appointment_response(session: Session, appointment: Appointment) -> AppointmentResponse:
    """`can_cancel` reuses `app.db.booking`'s own cutoff constant, not a second copy of it."""
    can_cancel: bool = session.execute(
        text(
            "SELECT status = 'confirmed'"
            f" AND clock_timestamp() <= starts_at - {booking_db.CANCEL_CUTOFF_SQL}"
            " FROM booking.appointments WHERE tenant_id = :tenant_id AND id = :id"
        ),
        {"tenant_id": appointment.tenant_id, "id": appointment.id},
    ).scalar_one()
    salon_name = session.execute(
        select(Tenant.name).where(Tenant.id == appointment.tenant_id)
    ).scalar_one()
    return AppointmentResponse(
        id=appointment.id,
        salon_id=appointment.branch_id,
        salon_name=salon_name,
        start=appointment.starts_at,
        status=appointment.status,
        total=float(appointment.total),
        can_cancel=bool(can_cancel),
        can_reschedule=bool(can_cancel),  # see schemas.py's AppointmentResponse docstring
    )


def create_hold(db: CallerDatabase, *, customer_id: UUID, body: HoldCreateRequest) -> HoldResponse:
    with db.transaction() as session:
        # A replay of an earlier `request_id` must be resolved in that hold's own tenant, not
        # necessarily `body.salon_id`'s: `holds_customer_request_key` is unique on
        # `(customer_id, request_id)` alone, with no tenant in it. Checking the replay case
        # first (same tenant-independent read as `_tenant_of_hold`) keeps a stale or mismatched
        # `request_id` from being scoped to the wrong tenant and failing as 409 "slot
        # unavailable" instead of the 422 `RequestMismatch` it should be.
        replayed_tenant = session.execute(
            select(Hold.tenant_id).where(
                Hold.customer_id == customer_id, Hold.request_id == body.request_id
            )
        ).scalar_one_or_none()
        tenant_id = (
            replayed_tenant
            if replayed_tenant is not None
            else _tenant_of_branch(session, body.salon_id)
        )
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        request_hash = compute_request_hash(
            salon_id=body.salon_id,
            service_ids=body.service_ids,
            stylist_id=body.stylist_id,
            starts_at=body.starts_at,
        )
        try:
            hold = booking_db.create_hold(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                branch_id=body.salon_id,
                stylist_id=body.stylist_id,
                service_ids=body.service_ids,
                starts_at=body.starts_at,
                request_id=body.request_id,
                request_hash=request_hash,
            )
        except booking_db.SlotUnavailable as error:
            raise conflict() from error
        except booking_db.RequestMismatch as error:
            raise unprocessable() from error
        except booking_db.RequestNoLongerLive as error:
            raise conflict() from error
        return _hold_response(hold)


def confirm_hold(
    db: CallerDatabase, *, customer_id: UUID, caller: Caller, body: ConfirmRequest
) -> AppointmentResponse:
    with db.transaction() as session:
        tenant_id = _tenant_of_hold(session, customer_id, body.hold_id)
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        try:
            appointment = booking_db.confirm_hold(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                hold_id=body.hold_id,
                confirm_request_id=body.request_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
        except booking_db.HoldNotFound as error:
            raise not_found() from error
        except booking_db.SlotUnavailable as error:
            raise conflict() from error
        except booking_db.ConfirmRequestReused as error:
            raise unprocessable() from error
        except booking_db.HoldNotLive as error:
            raise conflict() from error
        return _appointment_response(session, appointment)


def release_hold(db: CallerDatabase, *, customer_id: UUID, body: ReleaseRequest) -> ReleaseResponse:
    with db.transaction() as session:
        tenant_id = _tenant_of_hold(session, customer_id, body.hold_id)
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        try:
            booking_db.release_hold(
                session, tenant_id=tenant_id, customer_id=customer_id, hold_id=body.hold_id
            )
        except booking_db.HoldNotFound as error:
            raise not_found() from error

        # Read after the call, inside the same transaction and advisory lock, so this reflects
        # whatever actually happened (BOOKING_SCENARIOS E7-E9) and not a stale pre-call status.
        status = session.execute(
            select(Hold.status).where(Hold.id == body.hold_id)
        ).scalar_one()
        return ReleaseResponse(released=status != HoldStatus.CONFIRMED)


def cancel_appointment(
    db: CallerDatabase, *, customer_id: UUID, caller: Caller, body: CancelRequest
) -> AppointmentResponse:
    with db.transaction() as session:
        tenant_id = _tenant_of_appointment(session, customer_id, body.appointment_id)
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        try:
            appointment = booking_db.cancel_appointment(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                appointment_id=body.appointment_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
        except booking_db.AppointmentNotFound as error:
            raise not_found() from error
        except booking_db.AppointmentNotCancellable as error:
            raise unprocessable() from error
        return _appointment_response(session, appointment)


def active_hold(db: CallerDatabase, *, customer_id: UUID) -> HoldResponse | None:
    """The caller's own live hold, with any salon -- see the module docstring for why this

    does not call `app.db.booking.get_active_hold` (which needs a tenant id up front).
    """
    with db.transaction() as session:
        hold = session.execute(
            select(Hold).where(
                Hold.customer_id == customer_id,
                Hold.status == HoldStatus.ACTIVE,
                Hold.expires_at > text("clock_timestamp()"),
            )
        ).scalar_one_or_none()
        return _hold_response(hold) if hold is not None else None


def get_appointment(
    db: CallerDatabase, *, customer_id: UUID, appointment_id: UUID
) -> AppointmentResponse | None:
    """A single appointment of the caller's own -- see the module docstring for why this does

    not call `app.db.booking.get_appointment` directly (same reason as `active_hold`).
    """
    with db.transaction() as session:
        appointment = session.execute(
            select(Appointment).where(
                Appointment.customer_id == customer_id, Appointment.id == appointment_id
            )
        ).scalar_one_or_none()
        return _appointment_response(session, appointment) if appointment is not None else None
