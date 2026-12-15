"""The owner's Salon and Branches screens.

"Salon" is the business: name, address, phone and description are the tenant's. Its city and
area are the primary branch's, which is what the public list is built from.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.schemas import ModuleData, Row
from app.db.session import advisory_lock
from app.modules.identity.actor import Actor
from app.modules.salons import repository
from app.modules.salons.schemas import BranchChanges, NewBranch, SalonChanges

_LOCATION = ("city", "area")


def _values(found, place) -> dict[str, str]:
    return {
        "name": found.name,
        "address": found.address,
        "phone": found.phone,
        "city": place.city if place else "",
        "area": place.area if place else "",
        "description": found.description,
    }


def _salon(session: Session, actor: Actor) -> ModuleData:
    tenant = repository.tenant(session, actor.tenant_id)
    if tenant is None:
        raise AppError(404)
    place = repository.primary_branch(session, actor.tenant_id)
    return ModuleData(rows=[Row(id=str(tenant.id), values=_values(tenant, place))])


def get_salon(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        return _salon(session, actor)


def update_salon(actor: Actor, salon_id: UUID, changes: SalonChanges) -> ModuleData:
    if salon_id != actor.tenant_id:
        raise AppError(404)
    values = changes.given()
    place = {name: values.pop(name) for name in _LOCATION if name in values}
    with actor.db.transaction() as session:
        if values:
            repository.update_tenant(session, actor.tenant_id, **values)
        if place:
            advisory_lock(session, "catalog", actor.tenant_id)
            primary = repository.primary_branch(session, actor.tenant_id)
            if primary:
                repository.update_branch(session, actor.tenant_id, primary.id, **place)
            else:
                name = repository.tenant(session, actor.tenant_id).name
                repository.add_branch(
                    session, actor.tenant_id, is_primary=True, name=name, **place
                )
        if values or place:
            actor.audit(session, "tenant.updated", "tenant", actor.tenant_id)
        return _salon(session, actor)


def _branch_row(found) -> Row:
    return Row(id=str(found.id), values=_values(found, found))


def list_branches(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.branches(
            session, actor.tenant_id, limit=page.limit + 1, offset=page.offset
        )
    return ModuleData(
        rows=[_branch_row(b) for b in found[: page.limit]], next_cursor=page.next_cursor(found)
    )


def create_branch(actor: Actor, new: NewBranch) -> ModuleData:
    with actor.db.transaction() as session:
        advisory_lock(session, "catalog", actor.tenant_id)
        _refuse_taken_name(session, actor, new.name)
        first = repository.primary_branch(session, actor.tenant_id) is None
        branch_id = repository.add_branch(
            session, actor.tenant_id, is_primary=first, **new.given()
        )
        actor.audit(session, "branch.created", "branch", branch_id)
        return _one_branch(session, actor, branch_id)


def update_branch(actor: Actor, branch_id: UUID, changes: BranchChanges) -> ModuleData:
    values = changes.given()
    with actor.db.transaction() as session:
        advisory_lock(session, "catalog", actor.tenant_id)
        if repository.branch(session, actor.tenant_id, branch_id) is None:
            raise AppError(404)
        if "name" in values:
            _refuse_taken_name(session, actor, values["name"], except_id=branch_id)
        if values:
            repository.update_branch(session, actor.tenant_id, branch_id, **values)
            actor.audit(session, "branch.updated", "branch", branch_id)
        return _one_branch(session, actor, branch_id)


def _refuse_taken_name(
    session: Session, actor: Actor, name: str, *, except_id: UUID | None = None
) -> None:
    other = repository.branch_named(session, actor.tenant_id, name)
    if other and other.id != except_id:
        raise AppError(409, message="A branch with this name already exists")


def _one_branch(session: Session, actor: Actor, branch_id: UUID) -> ModuleData:
    return ModuleData(rows=[_branch_row(repository.branch(session, actor.tenant_id, branch_id))])
