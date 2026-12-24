"""SQL queries for dashboard metrics, appointment status update, and customer list (S5-T2)."""

from __future__ import annotations

from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

_IST = ZoneInfo("Asia/Kolkata")


# ---------------------------------------------------------------------------
# Owner dashboard
# ---------------------------------------------------------------------------

_OWNER_DASHBOARD_SQL = text(
    """
    WITH base AS (
        SELECT starts_at, status, total
        FROM booking.appointments
        WHERE tenant_id = :tenant_id
    ),
    today AS (
        SELECT COUNT(*) AS cnt
        FROM base
        WHERE (starts_at AT TIME ZONE 'Asia/Kolkata')::date = :today
          AND status NOT IN ('cancelled')
    ),
    next7 AS (
        SELECT COUNT(*) AS cnt
        FROM base
        WHERE starts_at >= now()
          AND starts_at <  now() + interval '7 days'
          AND status NOT IN ('cancelled')
    ),
    month_stats AS (
        SELECT
            COUNT(*) FILTER (WHERE status = 'completed')                      AS completed,
            COUNT(*) FILTER (WHERE status = 'cancelled')                      AS cancelled,
            COUNT(*) FILTER (WHERE status = 'no_show')                        AS no_show,
            COALESCE(SUM(total) FILTER (WHERE status NOT IN ('cancelled')), 0) AS booked_value
        FROM base
        WHERE (starts_at AT TIME ZONE 'Asia/Kolkata')::date
                >= date_trunc('month', now() AT TIME ZONE 'Asia/Kolkata')::date
          AND (starts_at AT TIME ZONE 'Asia/Kolkata')::date
                <  (date_trunc('month', now() AT TIME ZONE 'Asia/Kolkata')
                    + interval '1 month')::date
    )
    SELECT
        (SELECT cnt        FROM today)       AS today_count,
        (SELECT cnt        FROM next7)       AS next_7_days_count,
        (SELECT completed  FROM month_stats) AS month_completed,
        (SELECT cancelled  FROM month_stats) AS month_cancelled,
        (SELECT no_show    FROM month_stats) AS month_no_show,
        (SELECT booked_value FROM month_stats) AS month_booked_value
    """
)


def owner_dashboard(session: Session, tenant_id: UUID) -> dict[str, Any]:
    from datetime import datetime

    today_india = datetime.now(_IST).date()
    row = session.execute(
        _OWNER_DASHBOARD_SQL,
        {"tenant_id": str(tenant_id), "today": today_india},
    ).mappings().one()
    return dict(row)


# ---------------------------------------------------------------------------
# Stylist dashboard
# The stylist role reads only its own appointments (row security on booking.appointments).
# It has no SELECT on booking.stylist_claims, so the query must not join that table.
# ---------------------------------------------------------------------------

_STYLIST_DASHBOARD_SQL = text(
    """
    WITH base AS (
        SELECT a.starts_at, a.status
        FROM booking.appointments a
    ),
    today AS (
        SELECT COUNT(*) AS cnt
        FROM base
        WHERE (starts_at AT TIME ZONE 'Asia/Kolkata')::date = :today
          AND status NOT IN ('cancelled')
    ),
    next7 AS (
        SELECT COUNT(*) AS cnt
        FROM base
        WHERE starts_at >= now()
          AND starts_at <  now() + interval '7 days'
          AND status NOT IN ('cancelled')
    )
    SELECT
        (SELECT cnt FROM today) AS today_count,
        (SELECT cnt FROM next7) AS next_7_days_count
    """
)


def stylist_dashboard(session: Session, stylist_id: UUID) -> dict[str, Any]:
    from datetime import datetime

    today_india = datetime.now(_IST).date()
    row = session.execute(
        _STYLIST_DASHBOARD_SQL,
        {"today": today_india},
    ).mappings().one()
    return dict(row)


# ---------------------------------------------------------------------------
# Admin dashboard (salon_platform role — no tenant filter needed; RLS = true)
# ---------------------------------------------------------------------------

_ADMIN_DASHBOARD_SQL = text(
    """
    WITH salon_stats AS (
        SELECT
            COUNT(*) FILTER (WHERE approved_at IS NULL
                               AND rejected_at IS NULL)                       AS pending,
            COUNT(*) FILTER (WHERE approved_at IS NOT NULL
                               AND subscription_status IN ('trial','active')) AS active,
            COUNT(*) FILTER (WHERE subscription_status = 'suspended')         AS suspended
        FROM salon.tenants
    ),
    cust AS (
        SELECT COUNT(DISTINCT customer_id) AS total_customers
        FROM booking.appointments
    ),
    bk30 AS (
        SELECT COUNT(*) AS cnt
        FROM booking.appointments
        WHERE created_at >= now() - interval '30 days'
    )
    SELECT
        (SELECT pending         FROM salon_stats) AS salons_pending,
        (SELECT active          FROM salon_stats) AS salons_active,
        (SELECT suspended       FROM salon_stats) AS salons_suspended,
        (SELECT total_customers FROM cust)        AS total_customers,
        (SELECT cnt             FROM bk30)        AS bookings_last_30_days
    """
)


def admin_dashboard(session: Session) -> dict[str, Any]:
    row = session.execute(_ADMIN_DASHBOARD_SQL).mappings().one()
    return dict(row)


# ---------------------------------------------------------------------------
# Appointment status update (owner marks completed / no_show)
# ---------------------------------------------------------------------------

_UPDATE_STATUS_SQL = text(
    """
    UPDATE booking.appointments
       SET status = :new_status
     WHERE id     = :appt_id
       AND status = 'confirmed'
       AND ends_at <= now()
    RETURNING id
    """
)


def update_appointment_status(
    session: Session,
    appt_id: UUID,
    new_status: str,
) -> bool:
    """Mark a past confirmed appointment as completed or no_show.

    RLS (salon_tenant OWN_TENANT) already restricts to the caller's tenant.
    Returns True when one row was updated, False when not found / wrong state.
    """
    result = session.execute(
        _UPDATE_STATUS_SQL,
        {"new_status": new_status, "appt_id": str(appt_id)},
    )
    return result.rowcount == 1


# ---------------------------------------------------------------------------
# Owner customer list (customers who've booked at this tenant)
# ---------------------------------------------------------------------------

_OWNER_CUSTOMERS_SQL = text(
    """
    SELECT
        u.id,
        u.name,
        u.email,
        COUNT(a.id)      AS appointment_count,
        MAX(a.starts_at) AS last_appointment_at
    FROM booking.appointments a
    JOIN identity.users u ON u.id = a.customer_id
    WHERE a.tenant_id = :tenant_id
    GROUP BY u.id, u.name, u.email
    ORDER BY last_appointment_at DESC
    LIMIT  :limit
    OFFSET :offset
    """
)


def list_owner_customers(
    session: Session,
    tenant_id: UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    rows = session.execute(
        _OWNER_CUSTOMERS_SQL,
        {"tenant_id": str(tenant_id), "limit": limit, "offset": offset},
    ).mappings().all()
    return [dict(r) for r in rows]
