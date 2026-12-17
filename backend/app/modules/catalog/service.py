"""A business's services. Names are unique within it; only the global categories exist."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.schemas import ModuleData, Row
from app.db.session import advisory_lock
from app.modules.catalog import repository
from app.modules.catalog.schemas import NewService, ServiceChanges
from app.modules.identity.actor import Actor


def _row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "price": float(found.price),
            "duration_minutes": found.duration_minutes,
            "category": found.category or "",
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


def list_services(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.services(
            session, actor.tenant_id, limit=page.limit + 1, offset=page.offset
        )
    return ModuleData(
        rows=[_row(s) for s in found[: page.limit]], next_cursor=page.next_cursor(found)
    )


def create_service(actor: Actor, new: NewService) -> ModuleData:
    with actor.db.transaction() as session:
        values = _checked(session, actor, new.given())
        service_id = repository.add_service(session, actor.tenant_id, **values)
        actor.audit(session, "service.created", "service", service_id)
        return _one(session, actor, service_id)


def update_service(actor: Actor, service_id: UUID, changes: ServiceChanges) -> ModuleData:
    with actor.db.transaction() as session:
        if repository.service(session, actor.tenant_id, service_id) is None:
            raise AppError(404)
        values = _checked(session, actor, changes.given(), service_id)
        if values:
            repository.update_service(session, actor.tenant_id, service_id, **values)
            actor.audit(session, "service.updated", "service", service_id)
        return _one(session, actor, service_id)


def _checked(
    session: Session, actor: Actor, values: dict, service_id: UUID | None = None
) -> dict:
    """Turns the category name into its id and refuses a name already in use."""
    if "category" in values:
        category = repository.category(session, values.pop("category"))
        if category is None:
            raise AppError(422, message="Unknown category")
        values["category_id"] = category.id
    if "name" in values:
        # Without the lock two parallel requests could both find the name free.
        advisory_lock(session, "catalog", actor.tenant_id)
        if repository.name_taken(session, actor.tenant_id, values["name"], except_id=service_id):
            raise AppError(409, message="A service with this name already exists")
    return values


def _one(session: Session, actor: Actor, service_id: UUID) -> ModuleData:
    return ModuleData(rows=[_row(repository.service(session, actor.tenant_id, service_id))])
