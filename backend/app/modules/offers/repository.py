"""SQL for the platform-funded campaigns: `marketing.offers` rows with no tenant.

Runs as `salon_platform`, whose UPDATE policy reaches salons' offers too (for moderation), so
every statement here names `tenant_id IS NULL` itself.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.marketing import Offer

_PLATFORM = Offer.tenant_id.is_(None)


@dataclass(frozen=True)
class OfferFilters:
    search: str | None = None
    status: str | None = None  # an `OfferStatus`


ALL_OFFERS = OfferFilters()


def _campaigns():
    return select(
        Offer.id,
        Offer.name,
        Offer.eligibility,
        Offer.discount_type,
        Offer.amount_off,
        Offer.percent_off,
        Offer.fixed_price,
        Offer.status,
        Offer.starts_on,
        Offer.ends_on,
        Offer.created_at,
    ).where(_PLATFORM)


def _searched(query, filters: OfferFilters):
    if filters.search:
        query = query.where(contains(filters.search, Offer.name, Offer.eligibility))
    return query


def offers(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: OfferFilters = ALL_OFFERS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence:
    """`recent` is newest first unless reversed. `benefit` groups by type, then by value."""
    query = _searched(_campaigns(), filters)
    if filters.status:
        query = query.where(Offer.status == filters.status)
    name = func.lower(Offer.name)
    value = func.coalesce(Offer.amount_off, Offer.percent_off, Offer.fixed_price)
    columns, reverse = {
        "name": ((name,), desc),
        "eligibility": ((func.lower(Offer.eligibility),), desc),
        "benefit": ((Offer.discount_type, value), desc),
        "status": ((Offer.status,), desc),
        "recent": ((Offer.created_at,), not desc),
    }[sort]
    ordering = [column.desc() if reverse else column.asc() for column in columns]
    return session.execute(
        query.order_by(*ordering, name, Offer.id).limit(limit).offset(offset)
    ).all()


def offer_counts(session: Session, filters: OfferFilters) -> tuple[int, list[tuple]]:
    """How many campaigns exist, and `(status, count)` for those matching the search."""
    total = session.execute(select(func.count()).select_from(Offer).where(_PLATFORM)).all()
    query = _searched(select(Offer.status, func.count()).where(_PLATFORM), filters)
    groups = session.execute(query.group_by(Offer.status)).all()
    return (total[0][0] if total else 0), [tuple(row) for row in groups]


def offer(session: Session, offer_id: UUID, *, lock: bool = False):
    query = _campaigns().where(Offer.id == offer_id)
    if lock:
        query = query.with_for_update()
    return session.execute(query).first()


def add_offer(session: Session, **values) -> UUID:
    row = Offer(**values)
    session.add(row)
    session.flush()
    return row.id


def update_offer(session: Session, offer_id: UUID, **values) -> None:
    session.execute(update(Offer).where(Offer.id == offer_id, _PLATFORM).values(**values))


def delete_draft(session: Session, offer_id: UUID) -> bool:
    """Migration 0032 allows nothing else to be deleted."""
    query = (
        delete(Offer)
        .where(Offer.id == offer_id, _PLATFORM, Offer.status == "draft")
        .returning(Offer.id)
    )
    return session.execute(query).scalar_one_or_none() is not None
