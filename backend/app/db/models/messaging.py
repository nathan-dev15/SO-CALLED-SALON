"""Schema `messaging`: the email outbox. Write with `app.db.outbox.enqueue_email`."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, SmallInteger, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key

MAX_ATTEMPTS = 5


class EmailKind(StrEnum):
    BOOKING_CONFIRMED = "booking_confirmed"
    BOOKING_RESCHEDULED = "booking_rescheduled"
    BOOKING_CANCELLED = "booking_cancelled"
    INVITATION = "invitation"
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"
    ACCOUNT_EXISTS = "account_exists"
    SALON_REJECTED = "salon_rejected"
    SALON_APPROVED = "salon_approved"


class EmailStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"  # superseded or recipient anonymised: never sent or retried


class EmailOutbox(Base):
    """One row per event: `(kind, event_id)` is unique. No address, token or body is stored.

    `snapshot` holds the non-personal values of a booking email as they were at the change.
    """

    __tablename__ = "email_outbox"
    __table_args__ = (
        UniqueConstraint("kind", "event_id", name="email_outbox_event_key"),
        Index(
            "email_outbox_token_id_key",
            "token_id",
            unique=True,
            postgresql_where=text("token_id IS NOT NULL"),
        ),
        ForeignKeyConstraint(
            ["tenant_id", "appointment_id"],
            ["booking.appointments.tenant_id", "booking.appointments.id"],
            name="email_outbox_appointment_id_fkey",
        ),
        Index("email_outbox_user_id_idx", "user_id"),
        Index("email_outbox_tenant_id_idx", "tenant_id"),
        Index("email_outbox_appointment_id_idx", "appointment_id"),
        Index(
            "email_outbox_due_idx",
            "next_attempt_at",
            postgresql_where=text("status = 'pending'"),
        ),
        {"schema": "messaging", "implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("salon.tenants.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id", ondelete="CASCADE"))
    appointment_id: Mapped[uuid.UUID | None]
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("identity.one_time_tokens.id", ondelete="CASCADE")
    )
    kind: Mapped[str]
    event_id: Mapped[uuid.UUID]
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    next_attempt_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    sent_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
