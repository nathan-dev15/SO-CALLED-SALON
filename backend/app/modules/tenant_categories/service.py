"""Tenant categories. Every change is written to the audit log in the same transaction."""

from uuid import UUID

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.modules.identity.actor import Actor
from app.modules.tenant_categories import repository
from app.modules.tenant_categories.schemas import CategoryPatch, CategoryValues

_ENTITY = "tenant_category"


def _row(stored, tenants: int) -> Row:
    return Row(
        id=str(stored.id),
        values={
            "name": stored.name,
            "position": stored.position,
            "active": stored.active,
            "image_upload_id": str(stored.image_upload_id or ""),
            "tenants": tenants,
        },
    )


def _columns(values: dict) -> dict:
    if "image_upload_id" in values:
        picture = values["image_upload_id"]
        return values | {"image_upload_id": UUID(picture) if picture else None}
    return values


def _taken() -> AppError:
    return AppError(409, message="A category of that name already exists")


def list_categories(
    actor: Actor, page: Page, filters: repository.CategoryFilters, sort: str, desc: bool
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.categories(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.counts(session, filters)
        rows = [_row(item, tenants) for item, tenants in found[: page.limit]]
    total, options = tally(
        groups, {"status": filters.status}, {"status": ["active", "inactive"]}
    )
    return FilteredList(
        rows=rows,
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def create_category(actor: Actor, new: CategoryValues) -> ModuleData:
    values = new.model_dump()
    with actor.db.transaction() as session:
        if repository.name_taken(session, new.name):
            raise _taken()
        if values["position"] is None:
            values["position"] = repository.next_position(session)
        stored = repository.add(session, **_columns(values))
        actor.audit(session, "tenant_category.created", _ENTITY, stored.id, changes=values)
        return ModuleData(rows=[_row(stored, 0)])


def patch_category(actor: Actor, category_id: UUID, patch: CategoryPatch) -> ModuleData:
    given = patch.given()
    with actor.db.transaction() as session:
        stored = repository.category(session, category_id)
        if stored is None:
            raise AppError(404)
        if "name" in given and repository.name_taken(
            session, given["name"], except_id=category_id
        ):
            raise _taken()
        if given:
            stored = repository.change(session, stored, **_columns(given))
            actor.audit(
                session, "tenant_category.updated", _ENTITY, category_id, changes=given
            )
        return ModuleData(rows=[_row(stored, repository.tenants_in(session, category_id))])


def delete_category(actor: Actor, category_id: UUID) -> None:
    """Only one no business uses: a used one is set inactive instead."""
    with actor.db.transaction() as session:
        stored = repository.category(session, category_id)
        if stored is None:
            raise AppError(404)
        if repository.tenants_in(session, category_id):
            raise AppError(409, message="Tenants use this category. Set it inactive instead.")
        name = stored.name
        repository.remove(session, category_id)
        actor.audit(
            session, "tenant_category.deleted", _ENTITY, category_id, changes={"name": name}
        )
