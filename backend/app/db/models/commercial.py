"""Super Admin's commercial configuration and moderation tables (migrations 0029 to 0034).

Nothing here charges, grants points, sells or sends anything. Check constraints, triggers and the
row-security policies live in the migrations only; autogenerate does not compare them.

Offers, both kinds, are `marketing.Offer`.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, Numeric, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key


class PolicyStatus(StrEnum):
    """Reward policies and membership plans. At most one of each is active."""

    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class CampaignKind(StrEnum):
    REFERRAL = "referral"
    SPONSORED = "sponsored"
    PACKAGE = "package"


class ReviewStatus(StrEnum):
    VISIBLE = "visible"
    HIDDEN = "hidden"


def _one_active(table: str) -> Index:
    return Index(
        f"{table}_one_active_key",
        "status",
        unique=True,
        postgresql_where=text("status = 'active'"),
    )


class FeeSlab(Base):
    """Applies from `from_amount` up to the next slab's. The 0 slab stays."""

    __tablename__ = "fee_slabs"
    __table_args__ = (
        UniqueConstraint("from_amount", name="fee_slabs_from_amount_key"),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    from_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    fee: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class FeeSettings(Base):
    """One row (id='platform')."""

    __tablename__ = "fee_settings"
    __table_args__ = {"schema": "platform"}

    id: Mapped[str] = mapped_column(primary_key=True, server_default=text("'platform'"))
    launch_waiver: Mapped[bool] = mapped_column(server_default=text("true"))
    updated_at: Mapped[datetime] = updated_at()


class GstCode(Base):
    """A GST service code the Super Admin keeps. Configuration only: nothing is taxed.

    The CHECK constraints (six-digit `code`, `rate` 0..100, `used_for`) and the row-security
    policies live in the migration only; autogenerate does not compare them.
    """

    __tablename__ = "gst_codes"
    __table_args__ = (
        UniqueConstraint("code", name="gst_codes_code_key"),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    code: Mapped[str]
    name: Mapped[str]
    description: Mapped[str] = mapped_column(server_default=text("''"))
    rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    itc_allowed: Mapped[bool]
    used_for: Mapped[str]
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class RewardPolicy(Base):
    __tablename__ = "reward_policies"
    __table_args__ = (_one_active("reward_policies"), {"schema": "platform"})

    id: Mapped[uuid.UUID] = uuid_key()
    joining_points: Mapped[int]
    # Points per booking.
    max_redemption: Mapped[int]
    # Rupees per point.
    point_value: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    validity_days: Mapped[int]
    status: Mapped[str] = mapped_column(server_default=text("'draft'"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class MembershipPlan(Base):
    __tablename__ = "membership_plans"
    __table_args__ = (_one_active("membership_plans"), {"schema": "platform"})

    id: Mapped[uuid.UUID] = uuid_key()
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    credit_value: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_months: Mapped[int]
    status: Mapped[str] = mapped_column(server_default=text("'draft'"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class CampaignDraft(Base):
    __tablename__ = "campaign_drafts"
    __table_args__ = {"schema": "platform"}

    id: Mapped[uuid.UUID] = uuid_key()
    kind: Mapped[str]
    name: Mapped[str]
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Review(Base):
    """Super Admin changes `status` only."""

    __tablename__ = "reviews"
    __table_args__ = (
        Index("reviews_tenant_id_idx", "tenant_id", text("created_at DESC")),
        Index("reviews_customer_user_id_idx", "customer_user_id"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("salon.tenants.id"))
    customer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    rating: Mapped[int]
    body: Mapped[str] = mapped_column(server_default=text("''"))
    status: Mapped[str] = mapped_column(server_default=text("'visible'"))
    created_at: Mapped[datetime] = created_at()
