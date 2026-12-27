"""SQL for salons' own offers: `marketing.offers` rows that name a tenant.

Runs as `salon_platform`, which reads across tenants on purpose. It changes `moderation` only.
Dates are India dates; `today` is given by the caller.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import case, func, select, text, update
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.marketing import Offer, OfferService
from app.db.models.salon import Service, Tenant

_SALONS = Offer.tenant_id.is_not(None)


@dataclass(frozen=True)
class OfferFilters:
    search: str | None = None
    status: str | None = None  # an `OfferStatus`, or "blocked"
    salon: str | None = None  # a salon's name
    validity: str | None = None  # "running", "upcoming" or "expired"


ALL_OFFERS = OfferFilters()


def _status():
    """What the list shows: a block hides whatever the salon's own status says."""
    return case((Offer.moderation == "blocked", "blocked"), else_=Offer.status)


def _validity(today: date):
    return case(
        (Offer.starts_on > today, "upcoming"),
        (Offer.ends_on < today, "expired"),
        else_="running",
    )


def _offers():
    services = (
        select(
            func.string_agg(
                Service.name, aggregate_order_by(text("', '"), Service.name)
            )
        )
        .select_from(OfferService)
        .join(Service, Service.id == OfferService.service_id)
        .where(OfferService.offer_id == Offer.id)
        .scalar_subquery()
    )
    return (
        select(
            Offer.id,
            Offer.tenant_id,
            Offer.name,
            Tenant.name.label("salon_name"),
            services.label("services"),
            Offer.discount_type,
            Offer.amount_off,
            Offer.percent_off,
            Offer.fixed_price,
            Offer.status,
            Offer.moderation,
            Offer.starts_on,
            Offer.ends_on,
        )
        .join(Tenant, Tenant.id == Offer.tenant_id)
        .where(_SALONS)
    )


def _searched(query, filters: OfferFilters):
    if filters.search:
        query = query.where(contains(filters.search, Offer.name, Tenant.name))
    return query


def offers(
    session: Session,
    *,
    limit: int,
    offset: int,
    today: date,
    filters: OfferFilters = ALL_OFFERS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence:
    """`recent` is newest first unless reversed. `validity` orders by the end date."""
    query = _searched(_offers(), filters)
    if filters.status:
        query = query.where(_status() == filters.status)
    if filters.salon:
        query = query.where(Tenant.name == filters.salon)
    if filters.validity:
        query = query.where(_validity(today) == filters.validity)
    name = func.lower(Offer.name)
    value = func.coalesce(Offer.amount_off, Offer.percent_off, Offer.fixed_price)
    columns, reverse = {
        "name": ((name,), desc),
        "salon": ((func.lower(Tenant.name),), desc),
        "price": ((Offer.discount_type, value), desc),
        "validity": ((Offer.ends_on, Offer.starts_on), desc),
        "status": ((_status(),), desc),
        "recent": ((Offer.created_at,), not desc),
    }[sort]
    ordering = [column.desc() if reverse else column.asc() for column in columns]
    return session.execute(
        query.order_by(*ordering, name, Offer.id).limit(limit).offset(offset)
    ).all()


def offer_counts(
    session: Session, filters: OfferFilters, today: date
) -> tuple[int, list[tuple]]:
    """How many salon offers exist, and `(status, salon, validity, count)` for those matching
    the search."""
    total = session.execute(select(func.count()).select_from(Offer).where(_SALONS)).all()
    matching = _searched(
        select(
            _status().label("status"),
            Tenant.name.label("salon"),
            _validity(today).label("validity"),
        )
        .select_from(Offer)
        .join(Tenant, Tenant.id == Offer.tenant_id),
        filters,
    ).subquery()
    columns = (matching.c.status, matching.c.salon, matching.c.validity)
    groups = session.execute(select(*columns, func.count()).group_by(*columns)).all()
    return (total[0][0] if total else 0), [tuple(row) for row in groups]


def offer(session: Session, offer_id: UUID, *, lock: bool = False):
    query = _offers().where(Offer.id == offer_id)
    if lock:
        query = query.with_for_update(of=Offer)
    return session.execute(query).first()


def set_moderation(session: Session, offer_id: UUID, moderation: str) -> None:
    session.execute(
        update(Offer).where(Offer.id == offer_id, _SALONS).values(moderation=moderation)
    )
