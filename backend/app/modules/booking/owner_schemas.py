"""Response schemas for owner appointment and calendar routes (S5-T1)."""

import datetime as dt
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class OwnerAppointmentRow(BaseModel):
    id: UUID
    starts_at: datetime
    ends_at: datetime
    status: str
    total: Decimal
    currency: str = "INR"
    stylist_name: str
    customer_name: str
    customer_email: str | None
    services: list[str]


class OwnerCalendarEvent(BaseModel):
    id: UUID
    title: str  # "{customer_name} — {services joined}"
    starts_at: datetime
    ends_at: datetime
    stylist_id: UUID
    stylist_name: str
    status: str


class StylistAppointmentRow(BaseModel):
    id: UUID
    starts_at: datetime
    ends_at: datetime
    status: str
    customer_first_name: str
    services: list[str]


class StylistCalendarEvent(BaseModel):
    id: UUID
    title: str  # "{first_name} — {services joined}"
    starts_at: datetime
    ends_at: datetime
    status: str


class BoardBranch(BaseModel):
    id: UUID
    name: str


class BoardStylist(BaseModel):
    id: UUID
    name: str
    specialty: str
    branch_ids: list[UUID]


class BoardBooking(BaseModel):
    id: UUID
    stylist_id: UUID
    branch_id: UUID
    customer_name: str
    services: list[str]
    starts_at: datetime
    ends_at: datetime
    total: Decimal
    status: Literal["confirmed", "completed", "no_show"]


class BoardLeave(BaseModel):
    stylist_id: UUID
    date: dt.date


class BoardClosure(BaseModel):
    date: dt.date
    name: str


class BoardHours(BaseModel):
    weekday: int  # ISO: 1 Monday, 7 Sunday
    start_minute: int
    end_minute: int


class BoardLater(BaseModel):
    stylist_id: UUID
    branch_id: UUID
    date: dt.date


class CalendarBoard(BaseModel):
    salon_name: str
    branches: list[BoardBranch]
    stylists: list[BoardStylist]
    bookings: list[BoardBooking]
    leave: list[BoardLeave]
    closures: list[BoardClosure]
    working_hours: list[BoardHours]
    later: list[BoardLater]
