"""SQL for the Super Admin's salon list, as `salon_platform` (cross-tenant on purpose, T9)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

from sqlalchemy import Row, String, and_, case, cast, false, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.catalogue import Plan
from app.db.models.identity import User
from app.db.models.platform_pages import TenantCategory
from app.db.models.salon import Branch, Membership, MembershipRole, MembershipStatus, Tenant


def _tenants():
    return (
        select(
            Tenant.id,
            Tenant.name,
            Tenant.address,
            Tenant.phone,
            Tenant.approved_at,
            Tenant.rejected_at,
            Tenant.closed_at,
            Tenant.created_at,
            Tenant.subscription_status,
            User.name.label("owner_name"),
            User.email.label("owner_email"),
            Membership.status.label("owner_status"),
            Branch.city,
            Branch.area,
            Branch.state,
            Branch.postal_code,
            Plan.name.label("plan_name"),
            Tenant.category_id,
            TenantCategory.name.label("category_name"),
            func.identity.has_temporary_password(User.id).label("owner_temporary"),
        )
        .outerjoin(TenantCategory, TenantCategory.id == Tenant.category_id)
        .outerjoin(Plan, Plan.id == Tenant.plan_id)
        .outerjoin(
            Membership,
            (Membership.tenant_id == Tenant.id)
            & (Membership.role == MembershipRole.OWNER)
            & (Membership.status != MembershipStatus.DISABLED),
        )
        .outerjoin(User, User.id == Membership.user_id)
        .outerjoin(Branch, (Branch.tenant_id == Tenant.id) & Branch.is_primary)
    )


def _status_clause(status: str):
    """SQL for one derived state, in the precedence `tenants.service._state` uses:
    closed, then rejected, then suspended, then approval. A row matches exactly one state, so
    filtering in SQL agrees with the `status` each row is shown under and keeps paging whole."""
    not_closed = Tenant.closed_at.is_(None)
    not_rejected = Tenant.rejected_at.is_(None)
    suspended = Tenant.subscription_status == "suspended"
    clauses = {
        "closed": Tenant.closed_at.isnot(None),
        "rejected": and_(not_closed, Tenant.rejected_at.isnot(None)),
        "suspended": and_(not_closed, not_rejected, suspended),
        "approved": and_(not_closed, not_rejected, ~suspended, Tenant.approved_at.isnot(None)),
        "pending": and_(not_closed, not_rejected, ~suspended, Tenant.approved_at.is_(None)),
    }
    return clauses[status]


STATUSES = ("approved", "pending", "suspended", "rejected", "closed")
# The order of the names a status is shown by: Active, Closed, Pending, Rejected, Suspended.
_STATUS_ORDER = ("approved", "closed", "pending", "rejected", "suspended")
_ID_PREFIX = re.compile(r"[0-9a-f][0-9a-f-]{3,35}")


@dataclass(frozen=True)
class TenantFilters:
    """What the list was asked for. An empty field keeps every salon.

    `plan` is a plan's name, or `""` for salons with no plan.
    """

    search: str | None = None
    status: tuple[str, ...] = ()
    city: tuple[str, ...] = ()
    plan: str | None = None
    invite: str | None = None  # "accepted" or "pending"
    pin: str | None = None  # "added" or "pending"


NO_FILTERS = TenantFilters()


def _derived(name: str):
    """One filterable value of a salon, as SQL, matching what `service._row` shows."""
    if name == "status":
        return case(
            *[(_status_clause(status), status) for status in STATUSES[1:]], else_="approved"
        )
    if name == "city":
        return func.coalesce(Branch.city, "")
    if name == "plan":
        return func.coalesce(Plan.name, "")
    if name == "invite":
        return case((Membership.status == MembershipStatus.ACTIVE, "accepted"), else_="pending")
    return case((func.coalesce(Branch.postal_code, "") != "", "added"), else_="pending")


def _matching(filters: TenantFilters):
    query = _tenants()
    if filters.search:
        found = contains(filters.search, Tenant.name, User.email, Branch.area, Branch.city)
        prefix = filters.search.lower()
        # The screen shows the start of the id, so a salon can be looked up by it.
        by_id = (
            cast(Tenant.id, String).like(f"{prefix}%")
            if _ID_PREFIX.fullmatch(prefix)
            else false()
        )
        query = query.where(or_(found, by_id))
    if filters.status:
        query = query.where(or_(*[_status_clause(status) for status in filters.status]))
    if filters.city:
        query = query.where(_derived("city").in_(filters.city))
    for name in ("plan", "invite", "pin"):
        value = getattr(filters, name)
        if value is not None:
            query = query.where(_derived(name) == value)
    return query


def _ordering(sort: str, desc: bool):
    """Blank values stay last in both directions. `recent` is newest first unless reversed."""
    if sort == "recent":
        return [Tenant.created_at.asc() if desc else Tenant.created_at.desc(), Tenant.id]
    if sort == "status":
        order = case(
            *[(_derived("status") == status, at) for at, status in enumerate(_STATUS_ORDER)]
        )
        return [order.desc() if desc else order.asc(), Tenant.id]
    if sort == "id":
        return [Tenant.id.desc() if desc else Tenant.id.asc()]
    column = {"name": Tenant.name, "email": User.email, "plan": Plan.name}[sort]
    value = func.nullif(func.lower(column), "")
    return [(value.desc() if desc else value.asc()).nulls_last(), Tenant.id]


def tenants(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: TenantFilters = NO_FILTERS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence[Row]:
    """Filtering and sorting happen in SQL, so paging covers the whole match."""
    query = _matching(filters).order_by(*_ordering(sort, desc))
    return session.execute(query.limit(limit).offset(offset)).all()


def count_tenants(session: Session, filters: TenantFilters = NO_FILTERS) -> int:
    """How many salons `tenants` would list across all its pages."""
    matching = _matching(filters).subquery()
    return session.execute(select(func.count()).select_from(matching)).scalar_one()


def _counts(session: Session, name: str, filters: TenantFilters) -> dict[str, int]:
    matching = _matching(filters).add_columns(_derived(name).label("facet")).subquery()
    query = select(matching.c.facet, func.count()).group_by(matching.c.facet)
    return {value: count for value, count in session.execute(query).all()}


def facets(session: Session, filters: TenantFilters) -> dict[str, list[tuple[str, int]]]:
    """The choices of each filter, each counted under the search and all the *other* filters."""
    cities = _counts(session, "city", NO_FILTERS)
    plan_names = [name for (name,) in session.execute(select(Plan.name).distinct()).all()]
    choices = {
        "status": STATUSES,
        "city": sorted((city for city in cities if city), key=str.lower),
        "plan": [*sorted(plan_names, key=str.lower), ""],
        "invite": ("accepted", "pending"),
        "pin": ("added", "pending"),
    }
    result = {}
    for name, values in choices.items():
        cleared = () if name in ("status", "city") else None
        counts = _counts(session, name, replace(filters, **{name: cleared}))
        result[name] = [(value, counts.get(value, 0)) for value in values]
    return result


def tenant(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(_tenants().where(Tenant.id == tenant_id)).first()


def category_is_active(session: Session, category_id: UUID) -> bool:
    return bool(
        session.scalar(select(TenantCategory.active).where(TenantCategory.id == category_id))
    )


def works_at_a_business(session: Session, user_id: UUID) -> bool:
    return (
        session.execute(
            select(Membership.id).where(
                Membership.user_id == user_id,
                Membership.status != MembershipStatus.DISABLED,
            )
        ).first()
        is not None
    )


def add_tenant(
    session: Session,
    *,
    name: str,
    address: str = "",
    phone: str = "",
    category_id: UUID | None = None,
) -> UUID:
    """Not approved and on trial, by the column defaults."""
    tenant_id = uuid4()
    session.execute(
        insert(Tenant.__table__)
        .values(
            id=tenant_id, name=name, address=address, phone=phone, category_id=category_id
        )
        .inline()
    )
    return tenant_id


def add_primary_branch(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        insert(Branch.__table__)
        .values(id=uuid4(), tenant_id=tenant_id, is_primary=True, **values)
        .inline()
    )


def add_owner_membership(session: Session, tenant_id: UUID, user_id: UUID, email: str) -> UUID:
    membership_id = uuid4()
    session.execute(
        insert(Membership.__table__)
        .values(
            id=membership_id,
            tenant_id=tenant_id,
            user_id=user_id,
            role=MembershipRole.OWNER,
            status=MembershipStatus.INVITED,
            invited_email=email,
        )
        .inline()
    )
    return membership_id


def owner_membership(session: Session, tenant_id: UUID) -> Row | None:
    """The owner that counts: one that is not disabled, else the newest."""
    return session.execute(
        select(Membership.id, Membership.user_id, Membership.status, Membership.accepted_at)
        .where(Membership.tenant_id == tenant_id, Membership.role == MembershipRole.OWNER)
        .order_by(
            Membership.status == MembershipStatus.DISABLED, Membership.created_at.desc()
        )
        .limit(1)
    ).first()


def owner_membership_of(session: Session, tenant_id: UUID, user_id: UUID) -> UUID | None:
    """An earlier owner membership of this account here, disabled since."""
    return session.execute(
        select(Membership.id).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
            Membership.role == MembershipRole.OWNER,
        )
    ).scalar_one_or_none()


def disable_owner(session: Session, membership_id: UUID) -> bool:
    """Return whether the unaccepted owner's membership was disabled."""
    changed = (
        session.execute(
            update(Membership)
            .where(
                Membership.id == membership_id,
                Membership.role == MembershipRole.OWNER,
                Membership.accepted_at.is_(None),
                Membership.status.in_((MembershipStatus.INVITED, MembershipStatus.DISABLED)),
            )
            .values(status=MembershipStatus.DISABLED)
            .returning(Membership.id)
            .execution_options(synchronize_session=False)
        )
        .scalar_one_or_none()
    )
    return changed is not None


def invite_owner_again(session: Session, membership_id: UUID) -> None:
    """The database allows this for an owner who never accepted."""
    session.execute(
        update(Membership)
        .where(Membership.id == membership_id)
        .values(status=MembershipStatus.INVITED)
        .execution_options(synchronize_session=False)
    )


def update_details(session: Session, tenant_id: UUID, **values) -> None:
    """The business's own name, address and phone."""
    _update_tenant(session, tenant_id, **values)


def set_approved(session: Session, tenant_id: UUID, approved: bool) -> None:
    """Approving again keeps the first approval time."""
    approved_at = func.coalesce(Tenant.approved_at, func.clock_timestamp()) if approved else None
    _update_tenant(session, tenant_id, approved_at=approved_at)


def _update_tenant(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def has_primary_branch(session: Session, tenant_id: UUID) -> bool:
    query = select(Branch.id).where(Branch.tenant_id == tenant_id, Branch.is_primary)
    return session.execute(query).first() is not None


def update_primary_branch(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        update(Branch)
        .where(Branch.tenant_id == tenant_id, Branch.is_primary)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
