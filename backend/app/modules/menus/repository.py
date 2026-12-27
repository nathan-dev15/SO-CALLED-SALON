"""SQL for `platform.menu_items`, run as `salon_platform`."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.platform_pages import MenuItem


@dataclass(frozen=True)
class MenuFilters:
    search: str | None = None
    portal: str | None = None
    status: str | None = None  # "active" or "hidden"


_STATUS = case((MenuItem.active, "active"), else_="hidden")
_PORTAL_ORDER = case({"customer": 1, "salon": 2, "stylist": 3, "admin": 4}, value=MenuItem.portal)


def _searched(query, filters: MenuFilters):
    if filters.search:
        query = query.where(contains(filters.search, MenuItem.label, MenuItem.route))
    return query


def items(
    session: Session, *, limit: int, offset: int, filters: MenuFilters, sort: str, desc: bool
) -> Sequence[MenuItem]:
    """`order` is portal by portal, each in menu order."""
    query = _searched(select(MenuItem), filters)
    if filters.portal:
        query = query.where(MenuItem.portal == filters.portal)
    if filters.status:
        query = query.where(MenuItem.active.is_(filters.status == "active"))
    columns = {
        "order": (_PORTAL_ORDER, MenuItem.position),
        "label": (func.lower(MenuItem.label),),
        "portal": (_PORTAL_ORDER, MenuItem.position),
        "route": (MenuItem.route,),
    }[sort]
    ordering = [column.desc() if desc else column.asc() for column in columns]
    return session.scalars(
        query.order_by(*ordering, MenuItem.id).limit(limit).offset(offset)
    ).all()


def counts(session: Session, filters: MenuFilters) -> tuple[int, list[tuple]]:
    """How many entries exist, and `(portal, status, count)` for those matching the search."""
    total = session.scalar(select(func.count()).select_from(MenuItem))
    grouped = _searched(
        select(MenuItem.portal, _STATUS, func.count()).group_by(MenuItem.portal, _STATUS), filters
    )
    return total, [tuple(row) for row in session.execute(grouped).all()]


def item(session: Session, item_id: UUID) -> MenuItem | None:
    return session.get(MenuItem, item_id)


def add(session: Session, **values) -> MenuItem:
    stored = MenuItem(**values)
    session.add(stored)
    session.flush()
    return stored


def change(session: Session, stored: MenuItem, **values) -> MenuItem:
    for name, value in values.items():
        setattr(stored, name, value)
    session.flush()
    return stored


def remove(session: Session, item_id: UUID) -> None:
    session.execute(delete(MenuItem).where(MenuItem.id == item_id))
