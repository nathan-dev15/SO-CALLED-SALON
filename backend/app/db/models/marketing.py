"""Schema `marketing`: offers and promotions.

One table holds both scopes. `tenant_id IS NULL` is a platform-funded campaign that
Super Admin owns ("Pongal offer / Chennai / ₹10 off / Draft"); a row that names a
tenant is that salon's own service offer, which Super Admin only moderates.

The check constraints and the row-security policies live in migration 0022 only;
autogenerate does not compare them. Exactly one of `amount_off`, `percent_off` and
`fixed_price` is set, and it is the one `discount_type` names.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, Numeric, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key


class OfferStatus(StrEnum):
    """`Draft` and `Active` come from the platform offer list, `Paused` from a salon's."""

    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"


class OfferModeration(StrEnum):
    """Super Admin's verdict, independent of the salon's own status."""

    APPROVED = "approved"
    BLOCKED = "blocked"


class OfferDiscountType(StrEnum):
    """The prototype's `kind`: 'Flat', 'Percent' and 'Fixed price'."""

    AMOUNT = "amount"
    PERCENT = "percent"
    FIXED_PRICE = "fixed_price"


def _within_tenant(table: str, column: str, target: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", column],
        [f"{target}.tenant_id", f"{target}.id"],
        name=f"{table}_{column}_fkey",
    )


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="offers_tenant_id_id_key"),
        _within_tenant("offers", "stylist_id", "salon.stylists"),
        Index("offers_tenant_id_idx", "tenant_id", "status", text("ends_on DESC")),
        Index(
            "offers_live_idx",
            "starts_on",
            "ends_on",
            postgresql_where=text("status = 'active' AND moderation = 'approved'"),
        ),
        Index(
            "offers_platform_idx",
            "status",
            text("ends_on DESC"),
            postgresql_where=text("tenant_id IS NULL"),
        ),
        Index(
            "offers_stylist_id_idx",
            "tenant_id",
            "stylist_id",
            postgresql_where=text("stylist_id IS NOT NULL"),
        ),
        {"schema": "marketing"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    # Null for a platform-funded campaign; the owning salon otherwise.
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("salon.tenants.id"))
    # Null means "Any stylist". Never set on a platform campaign.
    stylist_id: Mapped[uuid.UUID | None]
    name: Mapped[str]
    # Free text, as the prototype's "Eligibility" column is: 'Chennai',
    # 'Verified customers', 'All marketplace bookings'.
    eligibility: Mapped[str] = mapped_column(server_default=text("''"))
    discount_type: Mapped[str]
    amount_off: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    percent_off: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fixed_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(server_default=text("'draft'"))
    moderation: Mapped[str] = mapped_column(server_default=text("'approved'"))
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    # The "Happy Hours" window, in local minutes like salon.working_hours. 0 to 1440 is
    # all day; the prototype's form defaults to 09:00-20:00.
    daily_from_minute: Mapped[int] = mapped_column(server_default=text("0"))
    daily_to_minute: Mapped[int] = mapped_column(server_default=text("1440"))
    # Null is unlimited. Redemptions themselves are not counted here; see 0022.
    redemption_limit: Mapped[int | None]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class OfferService(Base):
    """The services a salon's offer applies to. A platform campaign has none."""

    __tablename__ = "offer_services"
    __table_args__ = (
        _within_tenant("offer_services", "offer_id", "marketing.offers"),
        _within_tenant("offer_services", "service_id", "salon.services"),
        Index("offer_services_service_id_idx", "tenant_id", "service_id"),
        {"schema": "marketing"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("salon.tenants.id"), primary_key=True
    )
    offer_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = created_at()
