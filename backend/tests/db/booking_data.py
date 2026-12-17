"""Helpers that write booking rows with the administrator connection."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

BASE = datetime(2027, 3, 1, 10, 0, tzinfo=UTC)


def at(minutes: int) -> datetime:
    return BASE + timedelta(minutes=minutes)


def appointment(
    data, salon, customer: UUID, start: int = 0, length: int = 30, *, stylist: UUID | None = None,
    status: str = "confirmed", claim: bool = True, tenant: UUID | None = None,
    branch: UUID | None = None,
) -> UUID:
    """An appointment and its claim, in the caller's transaction."""
    stylist = stylist or salon.stylist
    tenant = tenant or salon.tenant
    branch = branch or salon.branch
    appointment_id = uuid4()
    with data.connection.transaction():  # the claim is checked at commit
        _appointment(data, appointment_id, tenant, customer, branch, stylist, start, length,
                     status, claim)
    return appointment_id


def _appointment(data, appointment_id, tenant, customer, branch, stylist, start, length, status,
                 claim) -> None:
    data.connection.execute(
        "INSERT INTO booking.appointments (id, tenant_id, customer_id, branch_id, stylist_id,"
        " starts_at, ends_at, total, status, cancelled_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, %s, CASE WHEN %s = 'cancelled' THEN now() END)",
        (appointment_id, tenant, customer, branch, stylist, at(start), at(start + length),
         status, status),
    )
    if claim and status != "cancelled":
        data.connection.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            " appointment_id) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (tenant, stylist, at(start), at(start + length), appointment_id, appointment_id),
        )


def hold(
    data, salon, customer: UUID, start: int = 0, length: int = 30, *, stylist: UUID | None = None,
    expires: str = "120 seconds", status: str = "active", claim: bool = True,
) -> UUID:
    stylist = stylist or salon.stylist
    hold_id = uuid4()
    data.connection.execute(
        "INSERT INTO booking.holds (id, tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, status, request_id, request_hash)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, clock_timestamp() + %s::interval, 300, %s, %s, 'h')",
        (hold_id, salon.tenant, customer, salon.branch, stylist, at(start), at(start + length),
         expires, status, uuid4()),
    )
    if claim:
        data.connection.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            " hold_id, expires_at) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s,"
            " clock_timestamp() + %s::interval)",
            (salon.tenant, stylist, at(start), at(start + length), hold_id, hold_id, expires),
        )
    return hold_id


def standalone_appointment(data, tenant: UUID, customer: UUID) -> UUID:
    """An appointment at a bare tenant, with the branch and stylist it needs."""
    branch = data.scalar(
        "INSERT INTO salon.branches (tenant_id, name, city) VALUES (%s, %s, 'C') RETURNING id",
        (tenant, f"B {uuid4().hex}"),
    )
    stylist = data.stylist(tenant, data.membership(tenant))
    return appointment(
        data, None, customer, uuid4().int % 10_000_000, 30, stylist=stylist, tenant=tenant,
        branch=branch,
    )
