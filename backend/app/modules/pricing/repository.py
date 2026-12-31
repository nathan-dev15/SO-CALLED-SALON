"""SQL for stylists' terms and daily limits. Callers open the transaction as the owner."""

from collections.abc import Sequence
from decimal import Decimal
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import Row, Text, cast, delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.salon import (
    Service,
    Stylist,
    StylistDailyLimit,
    StylistServiceExclusion,
    StylistServiceTerms,
)


class Terms(NamedTuple):
    price: Decimal | None
    duration_minutes: int | None
    buffer_minutes: int


NO_TERMS = Terms(None, None, 0)


def _performed(tenant_id: UUID, *columns):
    """`columns` of every active stylist with every active service they perform."""
    left_out = exists().where(
        StylistServiceExclusion.tenant_id == Stylist.tenant_id,
        StylistServiceExclusion.stylist_id == Stylist.id,
        StylistServiceExclusion.service_id == Service.id,
    )
    return (
        select(*columns)
        .select_from(Stylist)
        .join(Service, Service.tenant_id == Stylist.tenant_id)
        .where(Stylist.tenant_id == tenant_id, Stylist.active, Service.active, ~left_out)
    )


def _rows(tenant_id: UUID):
    return _performed(
        tenant_id,
        Stylist.id.label("stylist_id"),
        Service.id.label("service_id"),
        Stylist.display_name.label("stylist"),
        Service.name.label("service"),
        Service.price.label("service_price"),
        Service.duration_minutes.label("service_duration_minutes"),
        StylistServiceTerms.price.label("own_price"),
        StylistServiceTerms.duration_minutes.label("own_duration"),
        StylistServiceTerms.buffer_minutes.label("own_buffer"),
    ).outerjoin(
        StylistServiceTerms,
        (StylistServiceTerms.tenant_id == Stylist.tenant_id)
        & (StylistServiceTerms.stylist_id == Stylist.id)
        & (StylistServiceTerms.service_id == Service.id),
    )


def _searched(query, search: str | None):
    if search:
        query = query.where(contains(search, Stylist.display_name, Service.name))
    return query


def rows(
    session: Session,
    tenant_id: UUID,
    *,
    search: str | None,
    stylist_id: UUID | None,
    sort: str,
    desc: bool,
    limit: int,
    offset: int,
) -> Sequence[Row]:
    """Price, duration and buffer are sorted as they apply, not as they are stored."""
    query = _searched(_rows(tenant_id), search)
    if stylist_id is not None:
        query = query.where(Stylist.id == stylist_id)
    stylist, service = func.lower(Stylist.display_name), func.lower(Service.name)
    column = {
        "stylist": stylist,
        "service": service,
        "price": func.coalesce(StylistServiceTerms.price, Service.price),
        "duration": func.coalesce(
            StylistServiceTerms.duration_minutes, Service.duration_minutes
        ),
        "buffer": func.coalesce(StylistServiceTerms.buffer_minutes, 0),
    }[sort]
    ordering = column.desc() if desc else column.asc()
    return session.execute(
        query.order_by(ordering, stylist, Stylist.id, service, Service.id)
        .limit(limit)
        .offset(offset)
    ).all()


def counts(
    session: Session, tenant_id: UUID, search: str | None
) -> tuple[int, list[tuple]]:
    """How many rows exist, and `(stylist_id, count)` for those matching the search."""
    everything = session.execute(_performed(tenant_id, func.count())).scalar_one()
    stylist = cast(Stylist.id, Text)
    groups = _searched(_performed(tenant_id, stylist, func.count()), search).group_by(Stylist.id)
    return everything, [tuple(row) for row in session.execute(groups).all()]


def row(session: Session, tenant_id: UUID, stylist_id: UUID, service_id: UUID) -> Row | None:
    return session.execute(
        _rows(tenant_id).where(Stylist.id == stylist_id, Service.id == service_id)
    ).first()


def save_terms(
    session: Session, tenant_id: UUID, stylist_id: UUID, service_id: UUID, terms: Terms
) -> None:
    values = terms._asdict()
    statement = insert(StylistServiceTerms.__table__).values(
        tenant_id=tenant_id, stylist_id=stylist_id, service_id=service_id, **values
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["tenant_id", "stylist_id", "service_id"], set_=values
        ).inline()
    )


def delete_terms(
    session: Session, tenant_id: UUID, stylist_id: UUID, service_id: UUID
) -> None:
    session.execute(
        delete(StylistServiceTerms)
        .where(
            StylistServiceTerms.tenant_id == tenant_id,
            StylistServiceTerms.stylist_id == stylist_id,
            StylistServiceTerms.service_id == service_id,
        )
        .execution_options(synchronize_session=False)
    )


def _stylists(tenant_id: UUID):
    return (
        select(
            Stylist.id,
            Stylist.display_name.label("name"),
            StylistDailyLimit.daily_limit,
        )
        .outerjoin(
            StylistDailyLimit,
            (StylistDailyLimit.tenant_id == Stylist.tenant_id)
            & (StylistDailyLimit.stylist_id == Stylist.id),
        )
        .where(Stylist.tenant_id == tenant_id, Stylist.active)
    )


def stylists(session: Session, tenant_id: UUID) -> Sequence[Row]:
    """The active stylists in name order, each with their daily limit."""
    return session.execute(
        _stylists(tenant_id).order_by(func.lower(Stylist.display_name), Stylist.id)
    ).all()


def stylist(session: Session, tenant_id: UUID, stylist_id: UUID) -> Row | None:
    return session.execute(_stylists(tenant_id).where(Stylist.id == stylist_id)).first()


def save_limit(
    session: Session, tenant_id: UUID, stylist_id: UUID, daily_limit: int | None
) -> None:
    if daily_limit is None:
        session.execute(
            delete(StylistDailyLimit)
            .where(
                StylistDailyLimit.tenant_id == tenant_id,
                StylistDailyLimit.stylist_id == stylist_id,
            )
            .execution_options(synchronize_session=False)
        )
        return
    statement = insert(StylistDailyLimit.__table__).values(
        tenant_id=tenant_id, stylist_id=stylist_id, daily_limit=daily_limit
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["tenant_id", "stylist_id"], set_={"daily_limit": daily_limit}
        ).inline()
    )
