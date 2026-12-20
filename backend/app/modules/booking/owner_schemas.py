"""Response schemas for owner appointment and calendar routes (S5-T1)."""

from datetime import datetime
from decimal import Decimal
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
