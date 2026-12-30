"""`GET /api/v1/partner/*` and `GET /api/v1/stylist/*` appointment and calendar routes (S5-T1).

Owner routes use the salon_tenant database role; stylist routes use salon_stylist.
Both are scoped by RLS policies from migrations 0007 and 0008.
"""

import re
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database
from app.core.errors import AppError
from app.core.permissions import Role
from app.modules.booking import owner_repository as repo
from app.modules.booking.owner_schemas import (
    CalendarBoard,
    OwnerAppointmentRow,
    OwnerCalendarEvent,
    StylistAppointmentRow,
    StylistCalendarEvent,
)

owner_router = APIRouter(prefix="/api/v1/partner")
stylist_router = APIRouter(prefix="/api/v1/stylist")

_owner_access = allow(Role.TENANT_ADMIN)
_stylist_access = allow(Role.STYLIST)

_BOARD_MAX_DAYS = 62


def _written_as_date(value: object) -> object:
    """YYYY-MM-DD only: on its own, `date` also reads timestamps and date-times."""
    if isinstance(value, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("expected YYYY-MM-DD")
    return value


_CalendarDate = Annotated[date, BeforeValidator(_written_as_date)]


# ---------------------------------------------------------------------------
# Owner — appointment list
# ---------------------------------------------------------------------------


@owner_router.get(
    "/appointments",
    dependencies=[Depends(_owner_access)],
)
def owner_appointments(
    db: CallerDatabase = Depends(caller_database),
) -> list[OwnerAppointmentRow]:
    with db.transaction() as session:
        records = repo.list_owner_appointments(session)
    return [
        OwnerAppointmentRow(
            id=r.id,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
            total=r.total,
            stylist_name=r.stylist_name,
            customer_name=r.customer_name,
            customer_email=r.customer_email,
            services=r.services,
        )
        for r in records
    ]


# ---------------------------------------------------------------------------
# Owner — calendar (all appointments as events, ordered chronologically)
# ---------------------------------------------------------------------------


@owner_router.get(
    "/calendar",
    dependencies=[Depends(_owner_access)],
)
def owner_calendar(
    db: CallerDatabase = Depends(caller_database),
) -> list[OwnerCalendarEvent]:
    with db.transaction() as session:
        records = repo.list_owner_calendar(session)
    return [_to_owner_event(r) for r in records]


# ---------------------------------------------------------------------------
# Owner — stylist-calendar (optional stylist_id filter)
# ---------------------------------------------------------------------------


@owner_router.get(
    "/stylist-calendar",
    dependencies=[Depends(_owner_access)],
)
def owner_stylist_calendar(
    stylist_id: UUID | None = Query(default=None),
    db: CallerDatabase = Depends(caller_database),
) -> list[OwnerCalendarEvent]:
    with db.transaction() as session:
        records = repo.list_owner_stylist_calendar(session, stylist_id)
    return [_to_owner_event(r) for r in records]


def _to_owner_event(r: repo.OwnerAppointmentRecord) -> OwnerCalendarEvent:
    service_label = ", ".join(r.services) if r.services else ""
    title = f"{r.customer_name} — {service_label}" if service_label else r.customer_name
    return OwnerCalendarEvent(
        id=r.id,
        title=title,
        starts_at=r.starts_at,
        ends_at=r.ends_at,
        stylist_id=r.stylist_id,
        stylist_name=r.stylist_name,
        status=r.status,
    )


# ---------------------------------------------------------------------------
# Owner — calendar board (one date range, everything the calendar screen draws)
# ---------------------------------------------------------------------------


@owner_router.get(
    "/calendar-board",
    dependencies=[Depends(_owner_access)],
)
def owner_calendar_board(
    first: Annotated[_CalendarDate, Query(alias="from")],
    last: Annotated[_CalendarDate, Query(alias="to")],
    db: CallerDatabase = Depends(caller_database),
) -> CalendarBoard:
    if last < first:
        raise AppError(422, message="`from` must not be after `to`")
    if (last - first).days >= _BOARD_MAX_DAYS:
        raise AppError(422, message=f"A range covers at most {_BOARD_MAX_DAYS} days")
    with db.transaction() as session:
        board = repo.calendar_board(session, first, last)
    return CalendarBoard.model_validate(board)


# ---------------------------------------------------------------------------
# Stylist — appointment list (customer first name only, D-020)
# ---------------------------------------------------------------------------


@stylist_router.get(
    "/appointments",
    dependencies=[Depends(_stylist_access)],
)
def stylist_appointments(
    db: CallerDatabase = Depends(caller_database),
) -> list[StylistAppointmentRow]:
    with db.transaction() as session:
        records = repo.list_stylist_appointments(session)
    return [
        StylistAppointmentRow(
            id=r.id,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
            customer_first_name=r.customer_name,
            services=r.services,
        )
        for r in records
    ]


# ---------------------------------------------------------------------------
# Stylist — calendar
# ---------------------------------------------------------------------------


@stylist_router.get(
    "/calendar",
    dependencies=[Depends(_stylist_access)],
)
def stylist_calendar(
    db: CallerDatabase = Depends(caller_database),
) -> list[StylistCalendarEvent]:
    with db.transaction() as session:
        records = repo.list_stylist_calendar(session)
    return [
        StylistCalendarEvent(
            id=r.id,
            title=f"{r.customer_name} — {', '.join(r.services)}" if r.services else r.customer_name,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
        )
        for r in records
    ]
