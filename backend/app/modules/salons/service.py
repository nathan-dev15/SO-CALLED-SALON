"""The owner's Salon and Branches screens.

"Salon" is the business, shown to its owner as the shop profile: everything is the tenant's
except the city, area, state and PIN code. Those are the primary branch's, which is what the
public list is built from.
"""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.schemas import ModuleData, Row
from app.db.session import advisory_lock
from app.modules.identity.actor import Actor
from app.modules.salons import repository
from app.modules.salons.schemas import BranchChanges, NewBranch, SalonChanges
from app.modules.tenant_categories import repository as tenant_categories
from app.modules.tenants.repository import category_is_active
from app.modules.uploads import repository as uploads
from app.modules.uploads.service import is_image

FOREIGN_KEY_VIOLATION = "23503"
_LOCATION = ("city", "area", "state", "postal_code")
_IMAGES = ("logo_upload_id", "banner_upload_id")


def _values(found, place) -> dict[str, str]:
    """The fields a business and a branch have in common."""
    return {
        "name": found.name,
        "address": found.address,
        "phone": found.phone,
        "city": place.city if place else "",
        "area": place.area if place else "",
        "description": found.description,
    }


def _profile(tenant, place) -> dict[str, str | int]:
    return _values(tenant, place) | {
        "state": place.state if place else "",
        "postal_code": place.postal_code if place else "",
        "chairs": tenant.chairs,
        "category_id": str(tenant.category_id or ""),
        "category": tenant.category_name or "",
        "logo_upload_id": str(tenant.logo_upload_id or ""),
        "banner_upload_id": str(tenant.banner_upload_id or ""),
        "listing_id": str(place.id) if place else "",
    }


def _salon(session: Session, actor: Actor) -> ModuleData:
    tenant = repository.tenant(session, actor.tenant_id)
    if tenant is None:
        raise AppError(404)
    place = repository.primary_branch(session, actor.tenant_id)
    return ModuleData(rows=[Row(id=str(tenant.id), values=_profile(tenant, place))])


def get_salon(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        return _salon(session, actor)


def list_categories(actor: Actor) -> ModuleData:
    """The business categories an owner may choose, in the Super Admin's order."""
    with actor.db.transaction() as session:
        found = tenant_categories.active(session)
    return ModuleData(rows=[Row(id=str(c.id), values={"name": c.name}) for c in found])


def _category_not_available() -> AppError:
    return AppError(
        422, code="category_not_available", message="Choose a category from the list."
    )


def _refuse_unavailable_category(session: Session, actor: Actor, category_id: UUID) -> None:
    """A retired category stays with a business that already has it."""
    stored = repository.tenant(session, actor.tenant_id)
    if stored is None:
        raise AppError(404)
    if category_id != stored.category_id and not category_is_active(session, category_id):
        raise _category_not_available()


def _refuse_unavailable_images(session: Session, actor: Actor, upload_ids: set[UUID]) -> None:
    """One answer for every reason, so nothing is learned about another person's file."""
    owner_id = actor.principal.user_id
    own = uploads.find_ready(session, upload_ids, owner_id=owner_id)
    if {file.id for file in own if is_image(file)} != upload_ids:
        raise AppError(
            422, code="image_not_available", message="Choose a JPEG or PNG image you uploaded."
        )


def update_salon(actor: Actor, salon_id: UUID, changes: SalonChanges) -> ModuleData:
    if salon_id != actor.tenant_id:
        raise AppError(404)
    values = changes.given()
    place = {name: values.pop(name) for name in _LOCATION if name in values}
    for name in _IMAGES:
        if name in values:
            values[name] = UUID(values[name]) if values[name] else None
    images = {values[name] for name in _IMAGES if values.get(name)}
    with actor.db.transaction() as session:
        if "category_id" in values:
            _refuse_unavailable_category(session, actor, values["category_id"])
        if images:
            _refuse_unavailable_images(session, actor, images)
        if values:
            try:
                repository.update_tenant(session, actor.tenant_id, **values)
            except IntegrityError as error:
                # Its category, the only reference among these fields, was deleted after the check.
                if getattr(error.orig, "sqlstate", None) != FOREIGN_KEY_VIOLATION:
                    raise
                raise _category_not_available() from error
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
