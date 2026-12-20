"""Response schemas for dashboard and status-update routes (S5-T2)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class OwnerDashboard(BaseModel):
    today_count: int
    next_7_days_count: int
    month_completed: int
    month_cancelled: int
    month_no_show: int
    month_booked_value: Decimal
    currency: str = "INR"


class StylistDashboard(BaseModel):
    today_count: int
    next_7_days_count: int


class AdminDashboard(BaseModel):
    salons_pending: int
    salons_active: int
    salons_suspended: int
    total_customers: int
    bookings_last_30_days: int


class StatusUpdate(BaseModel):
    status: str  # "completed" | "no_show" — validated in service


class CustomerRow(BaseModel):
    id: UUID
    name: str
    email: str | None
    appointment_count: int
    last_appointment_at: datetime
