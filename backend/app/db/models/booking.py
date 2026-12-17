"""Schema `booking`: holds, appointments, items and the stylist claim list (design 2.3, 4.1).

`stylist_claims` is the single list of occupied stylist time; holds and appointments stay
separate but each must own exactly one claim (constraints, not modelled here: see migration
0005 for the exclusion constraint and the two deferred constraint triggers that keep them in
sync at commit time).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, Numeric, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TSTZRANGE
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, uuid_key


class HoldStatus(StrEnum):
    ACTIVE = "active"
    CONFIRMED = "confirmed"
    RELEASED = "released"


class AppointmentStatus(StrEnum):
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


def _tenant_fk() -> ForeignKey:
    return ForeignKey("salon.tenants.id")


def _tenant_key(table: str) -> UniqueConstraint:
    return UniqueConstraint("tenant_id", "id", name=f"{table}_tenant_id_id_key")


def _within(
    table: str, column: str, schema: str, target: str, *, ondelete: str | None = None
) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", column],
        [f"{schema}.{target}.tenant_id", f"{schema}.{target}.id"],
        name=f"{table}_{column}_fkey",
        ondelete=ondelete,
    )


# `updated_at` here has no server_onupdate marker: only `appointments` and `holds` carry the
# trigger (migration 0005's UPDATED_AT); items and claims are write-once or worker-managed.
class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        _tenant_key("appointments"),
        _within("appointments", "branch_id", "salon", "branches"),
        _within("appointments", "stylist_id", "salon", "stylists"),
        Index(
            "appointments_customer_id_starts_at_idx", "customer_id", text("starts_at DESC")
        ),
        Index("appointments_tenant_id_starts_at_idx", "tenant_id", "starts_at"),
        Index(
            "appointments_tenant_stylist_starts_at_idx", "tenant_id", "stylist_id", "starts_at"
        ),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    branch_id: Mapped[uuid.UUID]
    stylist_id: Mapped[uuid.UUID]
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(server_default=text("'confirmed'"))
    cancelled_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class AppointmentItem(Base):
    __tablename__ = "appointment_items"
    __table_args__ = (
        _within("appointment_items", "appointment_id", "booking", "appointments"),
        _within("appointment_items", "service_id", "salon", "services"),
        Index("appointment_items_service_id_idx", "tenant_id", "service_id"),
        {"schema": "booking"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    appointment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_name: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    created_at: Mapped[datetime] = created_at()


class Hold(Base):
    __tablename__ = "holds"
    __table_args__ = (
        _tenant_key("holds"),
        _within("holds", "branch_id", "salon", "branches"),
        _within("holds", "stylist_id", "salon", "stylists"),
        _within("holds", "appointment_id", "booking", "appointments"),
        _within("holds", "reschedule_id", "booking", "appointments"),
        UniqueConstraint("customer_id", "request_id", name="holds_customer_request_key"),
        UniqueConstraint(
            "customer_id", "confirm_request_id", name="holds_customer_confirm_request_key"
        ),
        Index(
            "holds_one_active_per_customer_key",
            "customer_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    branch_id: Mapped[uuid.UUID]
    stylist_id: Mapped[uuid.UUID]
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(server_default=text("'active'"))
    request_id: Mapped[uuid.UUID]
    request_hash: Mapped[str]
    confirm_request_id: Mapped[uuid.UUID | None]
    reschedule_id: Mapped[uuid.UUID | None]
    appointment_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class HoldItem(Base):
    __tablename__ = "hold_items"
    __table_args__ = (
        _within("hold_items", "hold_id", "booking", "holds", ondelete="CASCADE"),
        _within("hold_items", "service_id", "salon", "services"),
        Index("hold_items_service_id_idx", "tenant_id", "service_id"),
        {"schema": "booking"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    hold_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_name: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    created_at: Mapped[datetime] = created_at()


class StylistClaim(Base):
    """The single list of occupied stylist time; not an appointment (design 4.1)."""

    __tablename__ = "stylist_claims"
    __table_args__ = (
        _within("stylist_claims", "stylist_id", "salon", "stylists"),
        _within("stylist_claims", "hold_id", "booking", "holds", ondelete="CASCADE"),
        _within("stylist_claims", "appointment_id", "booking", "appointments"),
        UniqueConstraint("appointment_id", name="stylist_claims_appointment_id_key"),
        Index(
            "stylist_claims_booking_key_key",
            "booking_key",
            unique=True,
            postgresql_where=text("hold_id IS NOT NULL"),
        ),
        Index(
            "stylist_claims_expires_at_idx",
            "expires_at",
            postgresql_where=text("expires_at IS NOT NULL"),
        ),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    stylist_id: Mapped[uuid.UUID]
    during: Mapped[str] = mapped_column(TSTZRANGE)
    booking_key: Mapped[uuid.UUID]
    hold_id: Mapped[uuid.UUID | None]
    appointment_id: Mapped[uuid.UUID | None]
    expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
