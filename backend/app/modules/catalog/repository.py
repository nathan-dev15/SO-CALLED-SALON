"""SQL for services and categories. Callers open the transaction as the owner."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import (
    Row,
    Text,
    case,
    cast,
    delete,
    func,
    insert,
    literal_column,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.catalogue import Category
from app.db.models.salon import Service, Stylist, StylistServiceExclusion


def categories(session: Session, *, limit: int, offset: int) -> Sequence[Row]:
    return session.execute(
        select(Category.id, Category.name, Category.description)
        .where(Category.active)
        .order_by(Category.name, Category.id)
        .limit(limit)
        .offset(offset)
    ).all()


def category(session: Session, name: str) -> Row | None:
    """The active category of that name, ignoring case."""
    return session.execute(
        select(Category.id, Category.name).where(
            Category.active, func.lower(Category.name) == name.lower()
        )
    ).first()


def category_names(session: Session) -> list[str]:
    """Every active category, for the service form."""
    names = select(Category.name).where(Category.active).order_by(Category.name)
    return list(session.execute(names).scalars())


def all_categories(session: Session) -> Sequence[Row]:
    """Every active category's id and name, for resolving an uploaded sheet."""
    return session.execute(
        select(Category.id, Category.name).where(Category.active).order_by(Category.name)
    ).all()


def service_names(session: Session, tenant_id: UUID) -> set[str]:
    """The lower-cased name of every service in the salon, active and deactivated."""
    names = select(func.lower(Service.name)).where(Service.tenant_id == tenant_id)
    return set(session.execute(names).scalars())


@dataclass(frozen=True)
class ServiceFilters:
    """What the service list was asked for. An empty field keeps every service."""

    search: str | None = None
    status: str | None = None  # "active" or "inactive"
    category: str | None = None  # a category's name
    customer_group: str | None = None


ALL_SERVICES = ServiceFilters()


def _performers(value):
    """`value` of the active stylists who perform the service, in name order, as one text."""
    # Correlated to the outer Stylist and Service: a bare `exists().where(...)` would re-add
    # `services` to the EXISTS FROM, so a stylist left out of ANY service would look left out
    # of every one.
    left_out = (
        select(literal_column("1"))
        .select_from(StylistServiceExclusion)
        .where(
            StylistServiceExclusion.tenant_id == Stylist.tenant_id,
            StylistServiceExclusion.stylist_id == Stylist.id,
            StylistServiceExclusion.service_id == Service.id,
        )
        .correlate(Stylist, Service)
        .exists()
    )
    return (
        select(value)
        .where(Stylist.tenant_id == Service.tenant_id, Stylist.active, ~left_out)
        .correlate(Service)
        .scalar_subquery()
    )


def _joined(column, separator: str):
    order = (func.lower(Stylist.display_name), Stylist.id)
    return func.coalesce(
        func.string_agg(column, aggregate_order_by(literal_column(f"'{separator}'"), *order)), ""
    )


def _services(tenant_id: UUID):
    return (
        select(
            Service.id,
            Service.name,
            Service.price,
            Service.duration_minutes,
            Service.customer_group,
            Service.active,
            Category.name.label("category"),
            _performers(_joined(Stylist.display_name, ", ")).label("stylists"),
            _performers(_joined(cast(Stylist.id, Text), ",")).label("stylist_ids"),
        )
        .outerjoin(Category, Category.id == Service.category_id)
        .where(Service.tenant_id == tenant_id)
    )


def _searched(query, filters: ServiceFilters):
    if filters.search:
        query = query.where(contains(filters.search, Service.name, Category.name))
    return query


def services(
    session: Session,
    tenant_id: UUID,
    *,
    limit: int,
    offset: int,
    filters: ServiceFilters = ALL_SERVICES,
    sort: str = "name",
    desc: bool = False,
) -> Sequence[Row]:
    """Deactivated services included: the owner is the one who can bring them back.
    `recent` is newest first and `status` puts active first, unless reversed."""
    query = _searched(_services(tenant_id), filters)
    if filters.status:
        query = query.where(Service.active.is_(filters.status == "active"))
    if filters.category:
        query = query.where(Category.name == filters.category)
    if filters.customer_group:
        query = query.where(Service.customer_group == filters.customer_group)
    name = func.lower(Service.name)
    column, reverse = {
        "name": (name, desc),
        "category": (func.lower(func.coalesce(Category.name, "")), desc),
        "price": (Service.price, desc),
        "duration": (Service.duration_minutes, desc),
        "customer_group": (Service.customer_group, desc),
        "stylists": (_performers(func.count()), desc),
        "status": (Service.active, not desc),
        "recent": (Service.created_at, not desc),
    }[sort]
    ordering = column.desc() if reverse else column.asc()
    return session.execute(
        query.order_by(ordering, name, Service.id).limit(limit).offset(offset)
    ).all()


def service_counts(
    session: Session, tenant_id: UUID, filters: ServiceFilters
) -> tuple[int, list[tuple]]:
    """How many services exist, and `(status, category, customer_group, count)` for those
    matching the search."""
    columns = (
        case((Service.active, "active"), else_="inactive").label("status"),
        func.coalesce(Category.name, "").label("category"),
        Service.customer_group.label("customer_group"),
    )
    matching = _searched(
        select(*columns)
        .select_from(Service)
        .outerjoin(Category, Category.id == Service.category_id)
        .where(Service.tenant_id == tenant_id),
        filters,
    ).subquery()
    groups = select(*matching.c, func.count()).group_by(*matching.c)
    everything = select(func.count()).select_from(Service).where(Service.tenant_id == tenant_id)
    return (
        session.execute(everything).scalar_one(),
        [tuple(row) for row in session.execute(groups).all()],
    )


def service(session: Session, tenant_id: UUID, service_id: UUID) -> Row | None:
    return session.execute(_services(tenant_id).where(Service.id == service_id)).first()


def name_holder(
    session: Session, tenant_id: UUID, name: str, *, except_id: UUID | None = None
) -> Row | None:
    """The other service of that name, ignoring case, deactivated ones included."""
    query = select(Service.id, Service.active).where(
        Service.tenant_id == tenant_id, func.lower(Service.name) == func.lower(name)
    )
    if except_id is not None:
        query = query.where(Service.id != except_id)
    return session.execute(query).first()


def stylists(session: Session, tenant_id: UUID) -> Sequence[Row]:
    """The active stylists, in name order."""
    return session.execute(
        select(Stylist.id, Stylist.display_name.label("name"))
        .where(Stylist.tenant_id == tenant_id, Stylist.active)
        .order_by(func.lower(Stylist.display_name), Stylist.id)
    ).all()


def left_out(session: Session, tenant_id: UUID, service_id: UUID) -> set[UUID]:
    """The stylists who do not perform the service, inactive ones included."""
    query = select(StylistServiceExclusion.stylist_id).where(
        StylistServiceExclusion.tenant_id == tenant_id,
        StylistServiceExclusion.service_id == service_id,
    )
    return set(session.execute(query).scalars())


def change_performers(
    session: Session,
    tenant_id: UUID,
    service_id: UUID,
    *,
    added: Collection[UUID],
    removed: Collection[UUID],
) -> None:
    """Being left out is what is stored, so an added stylist is a deleted row."""
    if added:
        session.execute(
            delete(StylistServiceExclusion)
            .where(
                StylistServiceExclusion.tenant_id == tenant_id,
                StylistServiceExclusion.service_id == service_id,
                StylistServiceExclusion.stylist_id.in_(added),
            )
            .execution_options(synchronize_session=False)
        )
    if removed:
        session.execute(
            insert(StylistServiceExclusion.__table__),
            [
                {"tenant_id": tenant_id, "stylist_id": stylist, "service_id": service_id}
                for stylist in removed
            ],
        )


def add_service(session: Session, tenant_id: UUID, **values) -> UUID:
    service_id = uuid4()
    session.execute(
        insert(Service.__table__).values(id=service_id, tenant_id=tenant_id, **values).inline()
    )
    return service_id


def update_service(session: Session, tenant_id: UUID, service_id: UUID, **values) -> None:
    session.execute(
        update(Service)
        .where(Service.tenant_id == tenant_id, Service.id == service_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
