"""SQL for the Super Admin's users, audit trail, reports, settings and salon status.

Runs as `salon_platform`, which reads across tenants on purpose (T9). Every table read here
grants `SELECT` to that role under its own row-security policy; nothing bypasses a policy.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import Row, case, exists, func, select, text, update
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.booking.slots import instant
from app.core.search import contains
from app.db.models.audit import AuditEvent
from app.db.models.booking import Appointment, AppointmentItem
from app.db.models.catalogue import Category, Settings
from app.db.models.commercial import GstCode
from app.db.models.identity import PlatformAdmin, User
from app.db.models.identity import Session as LoginSession
from app.db.models.salon import (
    Membership,
    MembershipRole,
    MembershipStatus,
    Service,
    Stylist,
    StylistBranch,
    Tenant,
)
from app.db.models.uploads import Upload, UploadStatus

# Every date a Super Admin sees is an India date, as everywhere else in this product
# (app/booking/slots.py, app/modules/booking/dashboard_repository.py). A date filter becomes a
# half-open instant range rather than a cast of the column, so the existing indexes on
# `starts_at` and `occurred_at` still apply.
_DAY_MINUTES = 24 * 60


def _india_days(column, since: date | None, until: date | None) -> list:
    """`since` and `until` as India calendar days, both ends included."""
    bounds = []
    if since is not None:
        bounds.append(column >= instant(since, 0))
    if until is not None:
        bounds.append(column < instant(until, _DAY_MINUTES))
    return bounds


def _works_as(role: MembershipRole):
    return exists().where(
        Membership.user_id == User.id,
        Membership.role == role,
        Membership.status != MembershipStatus.DISABLED,
    )


@dataclass(frozen=True)
class UserFilters:
    search: str | None = None
    role: str | None = None  # SUPER_ADMIN, TENANT_ADMIN, STYLIST or CUSTOMER
    status: str | None = None  # a `UserStatus`


ALL_USERS = UserFilters()


def _role():
    """An account is a Super Admin, an owner, a stylist or else a customer."""
    return case(
        (exists().where(PlatformAdmin.user_id == User.id), "SUPER_ADMIN"),
        (_works_as(MembershipRole.OWNER), "TENANT_ADMIN"),
        (_works_as(MembershipRole.STYLIST), "STYLIST"),
        else_="CUSTOMER",
    )


def users(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: UserFilters = ALL_USERS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence[Row]:
    """`recent` is newest first unless reversed; the other sorts are A to Z."""
    role = _role()
    query = select(
        User.id, User.name, User.email, User.status, User.created_at, role.label("role")
    ).where(User.login_id.is_(None))
    if filters.search:
        query = query.where(contains(filters.search, User.name, User.email))
    if filters.role:
        query = query.where(role == filters.role)
    if filters.status:
        query = query.where(User.status == filters.status)
    column, reverse = {
        "recent": (User.created_at, not desc),
        "name": (func.lower(User.name), desc),
        "email": (func.lower(User.email), desc),
        "role": (role, desc),
        "status": (User.status, desc),
    }[sort]
    ordering = column.desc() if reverse else column.asc()
    return session.execute(
        query.order_by(ordering.nulls_last(), User.id).limit(limit).offset(offset)
    ).all()


def user_counts(session: Session, filters: UserFilters) -> tuple[int, list[tuple]]:
    """How many accounts exist, and `(role, status, count)` for those matching the search."""
    query = select(_role().label("role"), User.status.label("status")).where(
        User.login_id.is_(None)
    )
    if filters.search:
        query = query.where(contains(filters.search, User.name, User.email))
    matching = query.subquery()
    people = select(func.count()).select_from(User).where(User.login_id.is_(None))
    return session.scalar(people) or 0, _grouped(session, matching.c.role, matching.c.status)


def _audit_matches(
    action: str | None,
    actor: str | None,
    since: date | None,
    until: date | None,
    salon_id: UUID | None,
) -> list:
    """What an audit page and its total have in common. Needs `User` joined."""
    matches = list(_india_days(AuditEvent.occurred_at, since, until))
    if action:
        matches.append(contains(action, AuditEvent.action))
    if actor:
        matches.append(contains(actor, User.name, AuditEvent.actor_role))
    if salon_id is not None:
        matches.append(AuditEvent.tenant_id == salon_id)
    return matches


def audit_count(
    session: Session,
    *,
    action: str | None = None,
    actor: str | None = None,
    since: date | None = None,
    until: date | None = None,
    salon_id: UUID | None = None,
) -> int:
    """How many events `audit_events` pages through with the same filters."""
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
        .where(*_audit_matches(action, actor, since, until, salon_id))
    ).scalar_one()


def audit_events(
    session: Session,
    *,
    limit: int,
    offset: int,
    action: str | None = None,
    actor: str | None = None,
    since: date | None = None,
    until: date | None = None,
    salon_id: UUID | None = None,
) -> Sequence[Row]:
    """Newest first, with the actor's name where the account still exists.

    `action` and `actor` are "contains" matches; `since` and `until` are India dates and
    both ends are included.
    """
    query = (
        select(
            AuditEvent.id,
            AuditEvent.occurred_at,
            AuditEvent.action,
            AuditEvent.entity_type,
            AuditEvent.entity_id,
            AuditEvent.actor_role,
            AuditEvent.changes,
            User.name.label("actor_name"),
        )
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
    )
    query = query.where(*_audit_matches(action, actor, since, until, salon_id))
    return session.execute(
        query.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()


# One row per India day between `from_day` and `to_day`, empty days included. Revenue is
# completed appointments; bookings are the appointments of that day that were not cancelled.
_REPORT = text(
    """
    WITH days AS (
        SELECT d::date AS day
        FROM generate_series(
            CAST(:from_day AS timestamp), CAST(:to_day AS timestamp), interval '1 day') AS d
    ),
    appointments AS (
        SELECT (a.starts_at AT TIME ZONE 'Asia/Kolkata')::date AS day,
               count(*) FILTER (WHERE a.status <> 'cancelled') AS bookings,
               coalesce(sum(a.total) FILTER (WHERE a.status = 'completed'), 0) AS revenue
        FROM booking.appointments a
        WHERE (a.starts_at AT TIME ZONE 'Asia/Kolkata')::date
              BETWEEN :from_day AND :to_day
        GROUP BY 1
    ),
    salons AS (
        SELECT (t.created_at AT TIME ZONE 'Asia/Kolkata')::date AS day, count(*) AS new_salons
        FROM salon.tenants t
        WHERE (t.created_at AT TIME ZONE 'Asia/Kolkata')::date
              BETWEEN :from_day AND :to_day
        GROUP BY 1
    )
    SELECT days.day AS period,
           coalesce(appointments.revenue, 0) AS revenue,
           coalesce(appointments.bookings, 0) AS bookings,
           coalesce(salons.new_salons, 0) AS new_salons
    FROM days
    LEFT JOIN appointments USING (day)
    LEFT JOIN salons USING (day)
    ORDER BY days.day DESC
    """
)


def daily_report(session: Session, *, from_day: date, to_day: date) -> Sequence[Row]:
    return session.execute(_REPORT, {"from_day": from_day, "to_day": to_day}).all()


def settings(session: Session) -> Settings | None:
    return session.get(Settings, "platform")


def is_platform_image(session: Session, upload_id: UUID) -> bool:
    """Whether a Super Admin uploaded this file and it is a ready image."""
    return session.scalar(
        select(
            exists().where(
                Upload.id == upload_id,
                Upload.status == UploadStatus.READY,
                Upload.content_type.like("image/%"),
                Upload.user_id.in_(select(PlatformAdmin.user_id)),
            )
        )
    )


def change_settings(session: Session, **values) -> Settings | None:
    stored = session.get(Settings, "platform")
    if stored is None:
        return None
    for name, value in values.items():
        setattr(stored, name, value)
    session.flush()
    return stored


def tenant_state(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(
        select(
            Tenant.approved_at, Tenant.rejected_at, Tenant.closed_at, Tenant.subscription_status,
            Tenant.plan_id
        ).where(Tenant.id == tenant_id)
    ).first()


def owner_user_ids(session: Session, tenant_id: UUID) -> list[UUID]:
    """Whoever owns the salon: at most one active owner, and an invited one before that."""
    return list(
        session.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == tenant_id,
                Membership.role == MembershipRole.OWNER,
                Membership.status != MembershipStatus.DISABLED,
            )
        )
    )


def approve_tenant(session: Session, tenant_id: UUID) -> None:
    session.execute(update(Tenant).where(Tenant.id == tenant_id).values(approved_at=func.now()))


def reject_tenant(session: Session, tenant_id: UUID) -> None:
    session.execute(update(Tenant).where(Tenant.id == tenant_id).values(rejected_at=func.now()))


def set_subscription_status(session: Session, tenant_id: UUID, status: str) -> None:
    session.execute(
        update(Tenant).where(Tenant.id == tenant_id).values(subscription_status=status)
    )


# ── Global categories (platform.categories) ───────────────────────────────
#
# `salon_platform` holds SELECT, INSERT and UPDATE (name, description, active) and no DELETE
# (migration 0003). A category is retired with `active = false`, never removed, because
# `salon.services.category_id` points at it.


def _category():
    """With the number of services filed under it, so a category is never retired blindly."""
    services = (
        select(func.count())
        .select_from(Service)
        .where(Service.category_id == Category.id)
        .scalar_subquery()
    )
    gst_code = (
        select(GstCode.code).where(GstCode.id == Category.gst_code_id).scalar_subquery()
    )
    return select(
        Category.id,
        Category.name,
        Category.description,
        Category.active,
        Category.created_at,
        Category.gst_code_id,
        gst_code.label("gst_code"),
        services.label("services"),
    )


@dataclass(frozen=True)
class CategoryFilters:
    """What the category list was asked for. An empty field keeps every category."""

    search: str | None = None
    status: str | None = None  # "active" or "retired"
    usage: str | None = None  # "used" or "unused": whether any service is filed under it


ALL_CATEGORIES = CategoryFilters()


def _used():
    return exists().where(Service.category_id == Category.id)


def _searched(query, filters: CategoryFilters):
    if filters.search:
        query = query.where(contains(filters.search, Category.name, Category.description))
    return query


def categories(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: CategoryFilters = ALL_CATEGORIES,
    sort: str = "name",
    desc: bool = False,
) -> Sequence[Row]:
    """Retired categories included: the Super Admin is the one who can bring them back.
    `recent` is newest first and `status` puts active first, unless reversed."""
    query = _searched(_category(), filters)
    if filters.status:
        query = query.where(Category.active.is_(filters.status == "active"))
    if filters.usage:
        query = query.where(_used() if filters.usage == "used" else ~_used())
    name = func.lower(Category.name)
    services = query.selected_columns.services
    column, reverse = {
        "name": (name, desc),
        "services": (services, desc),
        "status": (Category.active, not desc),
        "recent": (Category.created_at, not desc),
    }[sort]
    ordering = column.desc() if reverse else column.asc()
    return session.execute(
        query.order_by(ordering, name, Category.id).limit(limit).offset(offset)
    ).all()


def category_counts(session: Session, filters: CategoryFilters) -> tuple[int, list[tuple]]:
    """How many categories exist, and `(status, usage, count)` for those matching the search."""
    matching = _searched(
        select(
            case((Category.active, "active"), else_="retired").label("status"),
            case((_used(), "used"), else_="unused").label("usage"),
        ),
        filters,
    ).subquery()
    return _total(session, Category), _grouped(session, matching.c.status, matching.c.usage)


def category(session: Session, category_id: UUID) -> Row | None:
    return session.execute(_category().where(Category.id == category_id)).first()


def category_name_taken(
    session: Session, name: str, *, except_id: UUID | None = None
) -> bool:
    """`categories_name_key` is unique on `lower(name)`, retired rows included."""
    query = select(Category.id).where(func.lower(Category.name) == name.lower())
    if except_id is not None:
        query = query.where(Category.id != except_id)
    return session.execute(query).first() is not None


def add_category(
    session: Session, *, name: str, description: str, gst_code_id: UUID | None = None
) -> UUID:
    row = Category(name=name, description=description, gst_code_id=gst_code_id)
    session.add(row)
    session.flush()
    return row.id


def update_category(session: Session, category_id: UUID, **values) -> Row | None:
    stored = session.get(Category, category_id)
    if stored is None:
        return None
    for field, value in values.items():
        setattr(stored, field, value)
    session.flush()
    return category(session, category_id)


def _total(session: Session, model) -> int:
    found = session.execute(select(func.count()).select_from(model)).all()
    return found[0][0] if found else 0


def _grouped(session: Session, *columns) -> list[tuple]:
    """`(value, …, count)` for each combination of `columns` of one subquery."""
    query = select(*columns, func.count()).group_by(*columns)
    return [tuple(row) for row in session.execute(query).all()]


# ── Read-only platform lists ──────────────────────────────────────────────


@dataclass(frozen=True)
class StylistFilters:
    search: str | None = None
    status: str | None = None  # "active" or "inactive"
    salon: str | None = None  # a salon's name


ALL_STYLISTS = StylistFilters()


def _searched_stylists(query, filters: StylistFilters):
    query = query.outerjoin(Tenant, Tenant.id == Stylist.tenant_id)
    if filters.search:
        query = query.where(contains(filters.search, Stylist.display_name, Tenant.name))
    return query


def stylists(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: StylistFilters = ALL_STYLISTS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence[Row]:
    """Every salon's stylists with the salon they work for. `recent` is newest first and
    `status` puts active first, unless reversed."""
    branches = (
        select(func.count())
        .select_from(StylistBranch)
        .where(
            StylistBranch.tenant_id == Stylist.tenant_id,
            StylistBranch.stylist_id == Stylist.id,
        )
        .scalar_subquery()
    )
    query = _searched_stylists(
        select(
            Stylist.id,
            Stylist.display_name,
            Stylist.active,
            Stylist.created_at,
            Tenant.name.label("salon_name"),
            branches.label("branch_count"),
        ),
        filters,
    )
    if filters.status:
        query = query.where(Stylist.active.is_(filters.status == "active"))
    if filters.salon:
        query = query.where(Tenant.name == filters.salon)
    column, reverse = {
        "recent": (Stylist.created_at, not desc),
        "name": (func.lower(Stylist.display_name), desc),
        "salon": (func.lower(Tenant.name), desc),
        "branches": (branches, desc),
        "status": (Stylist.active, not desc),
    }[sort]
    ordering = column.desc() if reverse else column.asc()
    return session.execute(
        query.order_by(ordering, Stylist.id).limit(limit).offset(offset)
    ).all()


def stylist_counts(session: Session, filters: StylistFilters) -> tuple[int, list[tuple]]:
    """How many stylists exist, and `(status, salon, count)` for those matching the search."""
    matching = _searched_stylists(
        select(
            case((Stylist.active, "active"), else_="inactive").label("status"),
            func.coalesce(Tenant.name, "").label("salon"),
        ),
        filters,
    ).subquery()
    return _total(session, Stylist), _grouped(session, matching.c.status, matching.c.salon)


def appointments(
    session: Session,
    *,
    limit: int,
    offset: int,
    since: date | None = None,
    until: date | None = None,
    salon_id: UUID | None = None,
    status: str | None = None,
) -> Sequence[Row]:
    """Every salon's appointments, latest start first. Dates are India dates, both ends in."""
    services = (
        select(
            func.string_agg(
                AppointmentItem.service_name,
                aggregate_order_by(text("', '"), AppointmentItem.service_name),
            )
        )
        .where(
            AppointmentItem.tenant_id == Appointment.tenant_id,
            AppointmentItem.appointment_id == Appointment.id,
        )
        .scalar_subquery()
    )
    query = (
        select(
            Appointment.id,
            Appointment.starts_at,
            Appointment.total,
            Appointment.status,
            Tenant.name.label("salon_name"),
            Stylist.display_name.label("stylist_name"),
            User.name.label("customer_name"),
            services.label("services"),
        )
        .outerjoin(Tenant, Tenant.id == Appointment.tenant_id)
        .outerjoin(
            Stylist,
            (Stylist.tenant_id == Appointment.tenant_id) & (Stylist.id == Appointment.stylist_id),
        )
        .outerjoin(User, User.id == Appointment.customer_id)
    )
    query = query.where(*_india_days(Appointment.starts_at, since, until))
    if salon_id is not None:
        query = query.where(Appointment.tenant_id == salon_id)
    if status is not None:
        query = query.where(Appointment.status == status)
    return session.execute(
        query.order_by(Appointment.starts_at.desc(), Appointment.id)
        .limit(limit)
        .offset(offset)
    ).all()


def uploads(
    session: Session, *, limit: int, offset: int, user_id: UUID | None = None
) -> Sequence[Row]:
    """Every account's files, newest first. The object key is shown; the bytes are not.

    `user_id` narrows the list to one account's files; the filter is applied in SQL so
    paging still covers the whole of that account, not just the first page.
    """
    query = select(
        Upload.id,
        Upload.original_name,
        Upload.size,
        Upload.status,
        Upload.created_at,
        Upload.s3_key,
        User.name.label("owner_name"),
        User.email.label("owner_email"),
    ).outerjoin(User, User.id == Upload.user_id)
    if user_id is not None:
        query = query.where(Upload.user_id == user_id)
    return session.execute(
        query.order_by(Upload.created_at.desc(), Upload.id).limit(limit).offset(offset)
    ).all()


def login_sessions(
    session: Session, *, limit: int, offset: int, user_id: UUID | None = None
) -> Sequence[Row]:
    """Live sign-ins, newest first. `token_hash` is never selected.

    `user_id` narrows the list to one account's sessions, filtered in SQL so paging still
    reaches every one of that account's sessions.
    """
    query = select(
        LoginSession.id,
        LoginSession.role,
        LoginSession.audience,
        LoginSession.created_at,
        LoginSession.expires_at,
        LoginSession.revoked_at,
        User.name.label("account_name"),
        User.email.label("account_email"),
    ).outerjoin(User, User.id == LoginSession.user_id)
    if user_id is not None:
        query = query.where(LoginSession.user_id == user_id)
    return session.execute(
        query.order_by(LoginSession.created_at.desc(), LoginSession.id)
        .limit(limit)
        .offset(offset)
    ).all()
