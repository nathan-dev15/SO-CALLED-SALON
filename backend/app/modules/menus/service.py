"""Menu entries. Every change is written to the audit log in the same transaction."""

from uuid import UUID

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.modules.identity.actor import Actor
from app.modules.menus import repository
from app.modules.menus.schemas import MenuPatch, MenuValues

_ENTITY = "menu_item"
_PORTALS = ["customer", "salon", "stylist", "admin"]


def _row(stored) -> Row:
    return Row(
        id=str(stored.id),
        values={
            "portal": stored.portal,
            "label": stored.label,
            "route": stored.route,
            "position": stored.position,
            "active": stored.active,
        },
    )


def list_items(
    actor: Actor, page: Page, filters: repository.MenuFilters, sort: str, desc: bool
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.items(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.counts(session, filters)
        rows = [_row(item) for item in found[: page.limit]]
    total, options = tally(
        groups,
        {"portal": filters.portal, "status": filters.status},
        {"portal": _PORTALS, "status": ["active", "hidden"]},
    )
    return FilteredList(
        rows=rows,
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def create_item(actor: Actor, values: MenuValues) -> ModuleData:
    # The same route twice in one portal breaks the unique constraint, answered as 409.
    with actor.db.transaction() as session:
        stored = repository.add(session, **values.model_dump())
        actor.audit(
            session, "menu_item.created", _ENTITY, stored.id, changes=values.model_dump()
        )
        return ModuleData(rows=[_row(stored)])


def patch_item(actor: Actor, item_id: UUID, patch: MenuPatch) -> ModuleData:
    given = patch.given()
    with actor.db.transaction() as session:
        stored = repository.item(session, item_id)
        if stored is None:
            raise AppError(404)
        if given:
            stored = repository.change(session, stored, **given)
            actor.audit(session, "menu_item.updated", _ENTITY, item_id, changes=given)
        return ModuleData(rows=[_row(stored)])


def delete_item(actor: Actor, item_id: UUID) -> None:
    with actor.db.transaction() as session:
        stored = repository.item(session, item_id)
        if stored is None:
            raise AppError(404)
        removed = {"portal": stored.portal, "label": stored.label, "route": stored.route}
        repository.remove(session, item_id)
        actor.audit(session, "menu_item.deleted", _ENTITY, item_id, changes=removed)
