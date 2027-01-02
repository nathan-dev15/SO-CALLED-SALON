"""Schema `salon`: businesses, memberships, branches, services, stylists and schedules.

Every table is tenant owned. References between tenant tables are composite
`(tenant_id, x_id)` foreign keys, so a row cannot point at another tenant's parent.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from app.db.base import Base, created_at, updated_at, uuid_key


class Geography(UserDefinedType):
    """PostGIS `geography(Point,4326)`. Written and read with `ST_` functions."""

    cache_ok = True

    def __init__(self, *_: object) -> None:  # reflection passes the type modifiers
        pass

    def get_col_spec(self, **_: object) -> str:
        return "geography(Point,4326)"


ischema_names.setdefault("geography", Geography)


class MembershipRole(StrEnum):
    OWNER = "owner"
    STYLIST = "stylist"
    BRANCH = "branch"


class MembershipStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    DISABLED = "disabled"


class SubscriptionStatus(StrEnum):
    TRIAL = "trial"
    ACTIVE = "active"
    SUSPENDED = "suspended"


def _tenant_fk() -> ForeignKey:
    return ForeignKey("salon.tenants.id")


def _tenant_key(table: str) -> UniqueConstraint:
    return UniqueConstraint("tenant_id", "id", name=f"{table}_tenant_id_id_key")


def _within_tenant(table: str, column: str, target: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", column],
        [f"salon.{target}.tenant_id", f"salon.{target}.id"],
        name=f"{table}_{column}_fkey",
    )


class Tenant(Base):
    """A business. Hidden from the public while `approved_at` is null."""

    __tablename__ = "tenants"
    __table_args__ = (
        Index("tenants_plan_id_idx", "plan_id"),
        Index("tenants_category_id_idx", "category_id"),
        CheckConstraint(
            "closed_at IS NULL OR subscription_status = 'suspended'",
            name="tenants_closed_stays_suspended",
        ),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    name: Mapped[str]
    address: Mapped[str] = mapped_column(server_default=text("''"))
    phone: Mapped[str] = mapped_column(server_default=text("''"))
    description: Mapped[str] = mapped_column(server_default=text("''"))
    approved_at: Mapped[datetime | None]
    rejected_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]  # set when the owner closes the salon; never reopened
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platform.plans.id"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform.tenant_categories.id")
    )
    # Ready images in files.uploads. No foreign key: uploads are never deleted.
    logo_upload_id: Mapped[uuid.UUID | None]
    banner_upload_id: Mapped[uuid.UUID | None]
    # Shown to customers only; it never limits a booking. 0 means not stated. CHECK 0..200.
    chairs: Mapped[int] = mapped_column(server_default=text("0"))
    # Off: stylists change neither their hours nor their leave (row security, 0043).
    stylists_can_edit: Mapped[bool] = mapped_column(server_default=text("true"))
    # Weeks ahead customers can book, opening on Mondays. NULL is 60 days. CHECK 1..4.
    advance_booking_weeks: Mapped[int | None] = mapped_column(SmallInteger)
    subscription_status: Mapped[str] = mapped_column(server_default=text("'trial'"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Membership(Base):
    """A person's role in a business. One active business per person.

    `accepted_at` is null until the invitation is accepted; until then the owner sees only
    `invited_email` about the account. Activate with `app.db.tokens.accept_invitation`.
    """

    __tablename__ = "memberships"
    __table_args__ = (
        _tenant_key("memberships"),
        UniqueConstraint(
            "tenant_id", "user_id", "role", name="memberships_tenant_user_role_key"
        ),
        Index(
            "memberships_one_owner_key",
            "tenant_id",
            unique=True,
            postgresql_where=text("role = 'owner' AND status <> 'disabled'"),
        ),
        Index("memberships_user_id_idx", "user_id"),
        _within_tenant("memberships", "branch_id", "branches"),
        Index(
            "memberships_one_login_per_branch",
            "tenant_id",
            "branch_id",
            unique=True,
            postgresql_where=text("role = 'branch'"),
        ),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    role: Mapped[str]
    status: Mapped[str]
    accepted_at: Mapped[datetime | None]
    invited_email: Mapped[str | None]
    branch_id: Mapped[uuid.UUID | None]  # set for a branch login only
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Branch(Base):
    """What the public sees as a "salon"."""

    __tablename__ = "branches"
    __table_args__ = (
        _tenant_key("branches"),
        Index(
            "branches_one_primary_key",
            "tenant_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
        Index("branches_location_gist", "location", postgresql_using="gist"),
        Index("branches_city_idx", text("lower(city)")),
        Index(
            "branches_tenant_id_name_key",
            "tenant_id",
            text("lower(name)"),
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    name: Mapped[str]
    address: Mapped[str] = mapped_column(server_default=text("''"))
    city: Mapped[str] = mapped_column(server_default=text("''"))
    area: Mapped[str] = mapped_column(server_default=text("''"))
    state: Mapped[str] = mapped_column(server_default=text("''"))
    postal_code: Mapped[str] = mapped_column(server_default=text("''"))
    phone: Mapped[str] = mapped_column(server_default=text("''"))
    description: Mapped[str] = mapped_column(server_default=text("''"))
    location: Mapped[str | None] = mapped_column(Geography())
    timezone: Mapped[str] = mapped_column(server_default=text("'Asia/Kolkata'"))
    is_primary: Mapped[bool] = mapped_column(server_default=text("false"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    logo_upload_id: Mapped[uuid.UUID | None]  # a ready image in files.uploads, no foreign key
    deleted_at: Mapped[datetime | None]  # soft delete; a deleted branch is also inactive
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        _tenant_key("services"),
        Index("services_category_id_idx", "category_id"),
        Index("services_tenant_id_name_key", "tenant_id", text("lower(name)"), unique=True),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platform.categories.id"))
    name: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    # everyone, men, women or kids; the CHECK lives in migration 0045.
    customer_group: Mapped[str] = mapped_column(server_default=text("'everyone'"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Stylist(Base):
    """This salon's own record of a person; bookable before the invitation is accepted."""

    __tablename__ = "stylists"
    __table_args__ = (
        _tenant_key("stylists"),
        UniqueConstraint("tenant_id", "membership_id", name="stylists_membership_key"),
        _within_tenant("stylists", "membership_id", "memberships"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    membership_id: Mapped[uuid.UUID]
    display_name: Mapped[str]
    phone: Mapped[str] = mapped_column(server_default=text("''"))
    specialty: Mapped[str] = mapped_column(server_default=text("''"))
    bio: Mapped[str] = mapped_column(server_default=text("''"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistBranch(Base):
    __tablename__ = "stylist_branches"
    __table_args__ = (
        _within_tenant("stylist_branches", "stylist_id", "stylists"),
        _within_tenant("stylist_branches", "branch_id", "branches"),
        Index("stylist_branches_branch_id_idx", "tenant_id", "branch_id"),
        Index("stylist_branches_stylist_key", "tenant_id", "stylist_id", unique=True),
        {"schema": "salon"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    stylist_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = created_at()


class WorkingHours(Base):
    """Weekly opening hours of a business, in local minutes. ISO weekday."""

    __tablename__ = "working_hours"
    __table_args__ = (_tenant_key("working_hours"), {"schema": "salon"})

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    weekday: Mapped[int] = mapped_column(SmallInteger)
    start_minute: Mapped[int]
    end_minute: Mapped[int]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistHours(Base):
    """A stylist's own weekly hours. No rows means the working hours apply."""

    __tablename__ = "stylist_hours"
    __table_args__ = (
        _tenant_key("stylist_hours"),
        _within_tenant("stylist_hours", "stylist_id", "stylists"),
        Index("stylist_hours_stylist_id_idx", "tenant_id", "stylist_id"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    stylist_id: Mapped[uuid.UUID]
    weekday: Mapped[int] = mapped_column(SmallInteger)
    start_minute: Mapped[int]
    end_minute: Mapped[int]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Closure(Base):
    __tablename__ = "closures"
    __table_args__ = (
        _tenant_key("closures"),
        UniqueConstraint("tenant_id", "on_date", name="closures_date_key"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    on_date: Mapped[date]
    name: Mapped[str]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistDayOff(Base):
    """One calendar date, in the branch's time zone, on which a stylist takes no bookings."""

    __tablename__ = "stylist_days_off"
    __table_args__ = (
        _tenant_key("stylist_days_off"),
        UniqueConstraint("tenant_id", "stylist_id", "on_date", name="stylist_days_off_date_key"),
        _within_tenant("stylist_days_off", "stylist_id", "stylists"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    stylist_id: Mapped[uuid.UUID]
    on_date: Mapped[date]
    reason: Mapped[str] = mapped_column(server_default=text("''"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistDateHours(Base):
    """Hours for one date. Any row for a date replaces the weekly and salon hours of that date."""

    __tablename__ = "stylist_date_hours"
    __table_args__ = (
        _tenant_key("stylist_date_hours"),
        _within_tenant("stylist_date_hours", "stylist_id", "stylists"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    stylist_id: Mapped[uuid.UUID]
    on_date: Mapped[date]
    start_minute: Mapped[int]
    end_minute: Mapped[int]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistTimeBlock(Base):
    """Part of one date without bookings. A block over several dates shares `group_id`."""

    __tablename__ = "stylist_time_blocks"
    __table_args__ = (
        _tenant_key("stylist_time_blocks"),
        _within_tenant("stylist_time_blocks", "stylist_id", "stylists"),
        {"schema": "salon"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk())
    stylist_id: Mapped[uuid.UUID]
    on_date: Mapped[date]
    start_minute: Mapped[int]
    end_minute: Mapped[int]
    group_id: Mapped[uuid.UUID]
    reason: Mapped[str] = mapped_column(String(80), server_default=text("''"))  # never to customers
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistBookingRules(Base):
    """No row means the defaults below."""

    __tablename__ = "stylist_booking_rules"
    __table_args__ = (
        _within_tenant("stylist_booking_rules", "stylist_id", "stylists"),
        {"schema": "salon"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    stylist_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    slot_interval_minutes: Mapped[int] = mapped_column(server_default=text("15"))
    advance_notice_minutes: Mapped[int] = mapped_column(server_default=text("60"))
    accepts_bookings: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistServiceExclusion(Base):
    """A service this stylist does not perform. No rows means every service."""

    __tablename__ = "stylist_service_exclusions"
    __table_args__ = (
        _within_tenant("stylist_service_exclusions", "stylist_id", "stylists"),
        _within_tenant("stylist_service_exclusions", "service_id", "services"),
        Index("stylist_service_exclusions_service_id_idx", "tenant_id", "service_id"),
        {"schema": "salon"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    stylist_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = created_at()


class StylistServiceTerms(Base):
    """What a stylist charges and takes for a service. No row, or a NULL, follows the service."""

    __tablename__ = "stylist_service_terms"
    __table_args__ = (
        _within_tenant("stylist_service_terms", "stylist_id", "stylists"),
        _within_tenant("stylist_service_terms", "service_id", "services"),
        Index("stylist_service_terms_service_id_idx", "tenant_id", "service_id"),
        {"schema": "salon"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    stylist_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    service_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int | None]
    buffer_minutes: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StylistDailyLimit(Base):
    """The most appointments a stylist takes on one date. No row means no limit."""

    __tablename__ = "stylist_daily_limits"
    __table_args__ = (
        _within_tenant("stylist_daily_limits", "stylist_id", "stylists"),
        {"schema": "salon"},
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(_tenant_fk(), primary_key=True)
    stylist_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    daily_limit: Mapped[int]
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
