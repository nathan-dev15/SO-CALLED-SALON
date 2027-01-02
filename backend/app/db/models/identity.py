"""Schema `identity`: accounts, credentials, sessions, one-time tokens and rate limits.

Roles are stored with the names of `app.core.permissions.Role`.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    SmallInteger,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key


class UserStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    DISABLED = "disabled"
    ANONYMISED = "anonymised"


class TokenKind(StrEnum):
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"
    INVITATION = "invitation"


def _user_fk() -> ForeignKey:
    return ForeignKey("identity.users.id", ondelete="CASCADE")


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_key()
    email: Mapped[str | None]
    login_id: Mapped[str | None]  # a branch account signs in with this instead of an email
    name: Mapped[str]
    phone: Mapped[str] = mapped_column(server_default=text("''"))
    avatar_upload_id: Mapped[uuid.UUID | None]
    status: Mapped[str]
    email_verified_at: Mapped[datetime | None]
    anonymised_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (
        Index("users_email_key", text("lower(email)"), unique=True),
        Index("users_login_id_key", text("lower(login_id)"), unique=True),
        {"schema": "identity"},
    )


class Credential(Base):
    __tablename__ = "credentials"
    __table_args__ = {"schema": "identity"}

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), primary_key=True)
    password_hash: Mapped[str]
    must_change: Mapped[bool] = mapped_column(server_default=text("false"))
    temporary_expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class EmailCode(Base):
    """A code that proves an address before a business is created for it. The email worker
    sets `code_hash` and `expires_at` when it sends the code, as it does for link tokens.
    """

    __tablename__ = "email_codes"
    __table_args__ = (
        Index("email_codes_user_id_idx", "user_id", "requested_by"),
        Index("email_codes_requested_by_idx", "requested_by"),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    requested_by: Mapped[uuid.UUID] = mapped_column(_user_fk())
    code_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    verified_at: Mapped[datetime | None]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()


class PlatformAdmin(Base):
    __tablename__ = "platform_admins"
    __table_args__ = {"schema": "identity"}

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), primary_key=True)
    created_at: Mapped[datetime] = created_at()


class MfaFactor(Base):
    __tablename__ = "mfa_factors"
    __table_args__ = (
        UniqueConstraint("user_id", name="mfa_factors_user_id_key"),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    secret_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
    confirmed_at: Mapped[datetime | None]
    last_used_step: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="sessions_token_hash_key"),
        Index("sessions_user_id_created_at_idx", "user_id", "created_at"),
        Index("sessions_membership_id_idx", "membership_id"),
        Index("sessions_expires_at_idx", "expires_at"),
        ForeignKeyConstraint(
            ["tenant_id", "membership_id"],
            ["salon.memberships.tenant_id", "salon.memberships.id"],
            name="sessions_membership_id_fkey",
            ondelete="CASCADE",
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    role: Mapped[str]
    audience: Mapped[str]
    membership_id: Mapped[uuid.UUID | None]
    tenant_id: Mapped[uuid.UUID | None]
    mfa_verified: Mapped[bool] = mapped_column(server_default=text("false"))
    expires_at: Mapped[datetime]
    last_seen_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()


class OneTimeToken(Base):
    """The API inserts the row; the email worker later sets `token_hash` and `expires_at`."""

    __tablename__ = "one_time_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="one_time_tokens_token_hash_key"),
        Index(
            "one_time_tokens_unused_key",
            "user_id",
            "kind",
            "membership_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("used_at IS NULL"),
        ),
        Index("one_time_tokens_user_id_idx", "user_id"),
        Index("one_time_tokens_expires_at_idx", "expires_at"),
        Index("one_time_tokens_membership_id_idx", "membership_id"),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    kind: Mapped[str]
    membership_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("salon.memberships.id", ondelete="CASCADE")
    )
    token_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime | None]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()


class RateLimit(Base):
    """One counter per keyed hash and fixed window. No tenant data, so no row security."""

    __tablename__ = "rate_limits"
    __table_args__ = (
        Index("rate_limits_expires_at_idx", "expires_at"),
        {"schema": "identity"},
    )

    key_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(primary_key=True)
    count: Mapped[int]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
