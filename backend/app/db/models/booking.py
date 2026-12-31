"""Schema `booking`: holds, appointments, their items and the stylist claims.

The exclusion constraints, check constraints and triggers live in migration 0007 only;
autogenerate does not compare them. `stylist_claims` is the one list of occupied stylist time.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, Numeric, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TSTZRANGE
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key


class AppointmentStatus(StrEnum):
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class HoldStatus(StrEnum):
    ACTIVE = "active"
    CONFIRMED = "confirmed"
    RELEASED = "released"


def _fk(table: str, column: str, target: str, **options) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", column],
        [f"{target}.tenant_id", f"{target}.id"],
        name=f"{table}_{column}_fkey",
        **options,
    )


def _tenant() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("salon.tenants.id"))


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="appointments_tenant_id_id_key"),
        _fk("appointments", "branch_id", "salon.branches"),
        _fk("appointments", "stylist_id", "salon.stylists"),
        Index("appointments_customer_id_idx", "customer_id", text("starts_at DESC")),
        Index("appointments_tenant_id_starts_at_idx", "tenant_id", "starts_at"),
        Index("appointments_stylist_id_idx", "tenant_id", "stylist_id", "starts_at"),
        Index("appointments_branch_id_idx", "tenant_id", "branch_id"),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    branch_id: Mapped[uuid.UUID]
    stylist_id: Mapped[uuid.UUID]
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    # Minutes kept free after `ends_at`; the claim covers them. CHECK in migration 0046.
    buffer_minutes: Mapped[int] = mapped_column(server_default=text("0"))
    status: Mapped[str] = mapped_column(server_default=text("'confirmed'"))
    cancelled_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class AppointmentItem(Base):
    """A snapshot of a service as booked; a later price change does not alter it."""

    __tablename__ = "appointment_items"
    __table_args__ = (
        _fk("appointment_items", "appointment_id", "booking.appointments", ondelete="CASCADE"),
        _fk("appointment_items", "service_id", "salon.services"),
        Index("appointment_items_service_id_idx", "tenant_id", "service_id"),
        {"schema": "booking"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    appointment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_name: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    created_at: Mapped[datetime] = created_at()


class Hold(Base):
    """Stylist time kept for 120 seconds. One active hold per customer."""

    __tablename__ = "holds"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="holds_tenant_id_id_key"),
        UniqueConstraint("customer_id", "request_id", name="holds_request_key"),
        UniqueConstraint("customer_id", "confirm_request_id", name="holds_confirm_request_key"),
        _fk("holds", "branch_id", "salon.branches"),
        _fk("holds", "stylist_id", "salon.stylists"),
        _fk("holds", "reschedule_id", "booking.appointments"),
        _fk("holds", "appointment_id", "booking.appointments"),
        Index(
            "holds_one_active_key",
            "customer_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("holds_branch_id_idx", "tenant_id", "branch_id"),
        Index("holds_stylist_id_idx", "tenant_id", "stylist_id"),
        Index("holds_reschedule_id_idx", "tenant_id", "reschedule_id"),
        Index("holds_appointment_id_idx", "tenant_id", "appointment_id"),
        Index("holds_expires_at_idx", "expires_at"),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    branch_id: Mapped[uuid.UUID]
    stylist_id: Mapped[uuid.UUID]
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    buffer_minutes: Mapped[int] = mapped_column(server_default=text("0"))
    status: Mapped[str] = mapped_column(server_default=text("'active'"))
    request_id: Mapped[uuid.UUID]
    request_hash: Mapped[str]
    confirm_request_id: Mapped[uuid.UUID | None]
    reschedule_id: Mapped[uuid.UUID | None]
    appointment_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class HoldItem(Base):
    __tablename__ = "hold_items"
    __table_args__ = (
        _fk("hold_items", "hold_id", "booking.holds", ondelete="CASCADE"),
        _fk("hold_items", "service_id", "salon.services"),
        Index("hold_items_service_id_idx", "tenant_id", "service_id"),
        {"schema": "booking"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    hold_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_name: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    created_at: Mapped[datetime] = created_at()


class StylistClaim(Base):
    """Occupied stylist time of a hold (until `expires_at`) or of an appointment."""

    __tablename__ = "stylist_claims"
    __table_args__ = (
        _fk("stylist_claims", "stylist_id", "salon.stylists"),
        _fk("stylist_claims", "hold_id", "booking.holds", ondelete="CASCADE"),
        _fk("stylist_claims", "appointment_id", "booking.appointments"),
        Index(
            "stylist_claims_hold_key",
            "booking_key",
            unique=True,
            postgresql_where=text("hold_id IS NOT NULL"),
        ),
        Index(
            "stylist_claims_appointment_key",
            "appointment_id",
            unique=True,
            postgresql_where=text("appointment_id IS NOT NULL"),
        ),
        Index("stylist_claims_hold_id_idx", "tenant_id", "hold_id"),
        Index("stylist_claims_stylist_id_idx", "tenant_id", "stylist_id"),
        Index(
            "stylist_claims_expires_at_idx",
            "expires_at",
            postgresql_where=text("expires_at IS NOT NULL"),
        ),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    stylist_id: Mapped[uuid.UUID]
    during: Mapped[object] = mapped_column(TSTZRANGE)
    booking_key: Mapped[uuid.UUID]
    hold_id: Mapped[uuid.UUID | None]
    appointment_id: Mapped[uuid.UUID | None]
    expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
