"""A business's services. Names are unique within it; only the global categories exist."""

from typing import get_args
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.session import advisory_lock
from app.modules.booking.stylist_day import STYLIST_LOCK
from app.modules.catalog import repository
from app.modules.catalog.schemas import (
    CustomerGroup,
    NewService,
    ServiceChanges,
    ServiceChoices,
    StylistChoice,
)
from app.modules.identity.actor import Actor


def _row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "price": float(found.price),
            "duration_minutes": found.duration_minutes,
            "category": found.category or "",
            "customer_group": found.customer_group,
            "active": bool(found.active),
            # The active stylists who perform it: names to read, ids for the form.
            "stylists": found.stylists,
            "stylist_ids": found.stylist_ids,
        },
    )


def list_categories(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.categories(session, limit=page.limit + 1, offset=page.offset)
    return ModuleData(
        rows=[
            Row(id=str(c.id), values={"name": c.name, "description": c.description})
            for c in found[: page.limit]
        ],
        next_cursor=page.next_cursor(found),
    )


def list_services(
    actor: Actor,
    page: Page,
    filters: repository.ServiceFilters = repository.ALL_SERVICES,
    sort: str = "name",
    desc: bool = False,
) -> FilteredList:
    """Deactivated services are listed too, each with its `active` flag."""
    with actor.db.transaction() as session:
        found = repository.services(
            session,
            actor.tenant_id,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.service_counts(session, actor.tenant_id, filters)
    total, options = tally(
        groups,
        {
            "status": filters.status,
            "category": filters.category,
            "customer_group": filters.customer_group,
        },
        {
            "status": ("active", "inactive"),
            "category": sorted({group[1] for group in groups if group[1]}, key=str.lower),
            "customer_group": get_args(CustomerGroup),
        },
    )
    return FilteredList(
        rows=[_row(s) for s in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def choices(actor: Actor) -> ServiceChoices:
    with actor.db.transaction() as session:
        return ServiceChoices(
            categories=repository.category_names(session),
            stylists=[
                StylistChoice(id=s.id, name=s.name)
                for s in repository.stylists(session, actor.tenant_id)
            ],
        )


def create_service(actor: Actor, new: NewService) -> ModuleData:
    # Not `given()`: the default customer group is stored and logged too.
    values = new.model_dump(exclude_none=True)
    performers = values.pop("stylist_ids", None)
    with actor.db.transaction() as session:
        _lock_names(session, actor)
        _refuse_taken_name(session, actor, values["name"])
        stored = _with_category_id(session, values)
        service_id = repository.add_service(session, actor.tenant_id, **stored)
        logged = values | _set_performers(session, actor, service_id, performers)
        actor.audit(session, "service.created", "service", service_id, changes=logged)
        return _one(session, actor, service_id)


def update_service(actor: Actor, service_id: UUID, changes: ServiceChanges) -> ModuleData:
    """`active: false` deactivates a service. Nothing is ever deleted: bookings point at it."""
    values = changes.given()
    performers = values.pop("stylist_ids", None)
    with actor.db.transaction() as session:
        # Also keeps two changes of one service apart, so each is compared with what is stored.
        _lock_names(session, actor)
        before = repository.service(session, actor.tenant_id, service_id)
        if before is None:
            raise AppError(404)
        # An unchanged value is not a change: a category retired since then may stay.
        values = {key: value for key, value in values.items() if getattr(before, key) != value}
        if "name" in values:
            _refuse_taken_name(session, actor, values["name"], service_id)
        if values:
            stored = _with_category_id(session, values)
            repository.update_service(session, actor.tenant_id, service_id, **stored)
        logged = values | _set_performers(session, actor, service_id, performers)
        if logged:
            actor.audit(session, "service.updated", "service", service_id, changes=logged)
        return _one(session, actor, service_id)


def _lock_names(session: Session, actor: Actor) -> None:
    # Without the lock two parallel requests could both find a name free.
    advisory_lock(session, "catalog", actor.tenant_id)


def _refuse_taken_name(
    session: Session, actor: Actor, name: str, service_id: UUID | None = None
) -> None:
    holder = repository.name_holder(session, actor.tenant_id, name, except_id=service_id)
    if holder is None:
        return
    if holder.active:
        raise AppError(
            409, code="service_name_taken", message="A service with this name already exists"
        )
    raise AppError(
        409, code="service_name_inactive", message="A deactivated service has this name"
    )


def _with_category_id(session: Session, values: dict) -> dict:
    """The columns to store: the category's id in place of its name."""
    if "category" not in values:
        return values
    category = repository.category(session, values["category"])
    if category is None:
        raise AppError(422, message="Unknown category")
    rest = {key: value for key, value in values.items() if key != "category"}
    return rest | {"category_id": category.id}


def _set_performers(
    session: Session, actor: Actor, service_id: UUID, chosen: list[UUID] | None
) -> dict:
    """Makes `chosen` the active stylists who perform the service; what changed, for the log.
    `None` leaves them alone. Inactive stylists keep what is stored for them."""
    if chosen is None:
        return {}
    active = {stylist.id for stylist in repository.stylists(session, actor.tenant_id)}
    if not active.issuperset(chosen):
        raise AppError(422, message="Unknown stylist")
    for stylist in sorted(active):  # the booking engine's order, so the two cannot deadlock
        advisory_lock(session, STYLIST_LOCK, stylist)
    performing = active - repository.left_out(session, actor.tenant_id, service_id)
    added, removed = sorted(set(chosen) - performing), sorted(performing - set(chosen))
    repository.change_performers(
        session, actor.tenant_id, service_id, added=added, removed=removed
    )
    changed = {"stylists_added": added, "stylists_removed": removed}
    return {key: [str(stylist) for stylist in ids] for key, ids in changed.items() if ids}


def _one(session: Session, actor: Actor, service_id: UUID) -> ModuleData:
    return ModuleData(rows=[_row(repository.service(session, actor.tenant_id, service_id))])
