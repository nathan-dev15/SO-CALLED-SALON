"""Direct-insert helpers for booking rows: set up state the API itself does not expose yet."""

from datetime import datetime
from uuid import UUID, uuid4


def insert_hold(
    data,
    salon,
    *,
    customer: UUID,
    starts: datetime,
    ends: datetime,
    status: str = "active",
    request_id: UUID | None = None,
    confirm_request_id: UUID | None = None,
    stylist: UUID | None = None,
    branch: UUID | None = None,
) -> UUID:
    return data.scalar(
        "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, status, request_id, request_hash, confirm_request_id)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, 100, %s, %s, 'h', %s) RETURNING id",
        (
            salon.tenant, customer, branch or salon.branch, stylist or salon.stylist,
            starts, ends, ends, status, request_id or uuid4(), confirm_request_id,
        ),
    )


def insert_appointment(
    data,
    salon,
    *,
    customer: UUID,
    starts: datetime,
    ends: datetime,
    status: str = "confirmed",
    stylist: UUID | None = None,
    branch: UUID | None = None,
) -> UUID:
    """A confirmed appointment needs a matching claim in the same transaction (design 4.1):

    under the admin connection's autocommit, each bare statement is its own transaction, so a
    plain INSERT of a confirmed appointment trips the deferred sync trigger immediately. One
    combined statement creates both rows atomically. Any other status needs no claim.
    """
    stylist = stylist or salon.stylist
    branch = branch or salon.branch
    if status != "confirmed":
        cancelled_at = "clock_timestamp()" if status == "cancelled" else "NULL"
        return data.scalar(
            "INSERT INTO booking.appointments (tenant_id, customer_id, branch_id, stylist_id,"
            f" starts_at, ends_at, total, status, cancelled_at)"
            f" VALUES (%s, %s, %s, %s, %s, %s, 100, %s, {cancelled_at}) RETURNING id",
            (salon.tenant, customer, branch, stylist, starts, ends, status),
        )
    return data.scalar(
        "WITH appt AS ("
        " INSERT INTO booking.appointments (tenant_id, customer_id, branch_id, stylist_id,"
        " starts_at, ends_at, total, status)"
        " VALUES (%s, %s, %s, %s, %s, %s, 100, 'confirmed')"
        " RETURNING id, tenant_id, stylist_id, starts_at, ends_at"
        "), claim AS ("
        " INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
        " appointment_id)"
        " SELECT tenant_id, stylist_id, tstzrange(starts_at, ends_at, '[)'), id, id FROM appt"
        ") SELECT id FROM appt",
        (salon.tenant, customer, branch, stylist, starts, ends),
    )


def insert_claim(
    data,
    salon,
    *,
    stylist: UUID,
    starts: datetime,
    ends: datetime,
    booking_key: UUID,
    hold_id: UUID | None = None,
    appointment_id: UUID | None = None,
    expires_at: datetime | None = None,
) -> UUID:
    return data.scalar(
        "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
        " hold_id, appointment_id, expires_at) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s,"
        " %s, %s, %s) RETURNING id",
        (salon.tenant, stylist, starts, ends, booking_key, hold_id, appointment_id, expires_at),
    )
