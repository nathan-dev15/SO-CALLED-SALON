"""SQL for `salon.reviews`, run as `salon_platform`: it reads all and changes `status` only."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Row, String, cast, func, select, update
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.commercial import Review
from app.db.models.identity import User
from app.db.models.salon import Tenant


@dataclass(frozen=True)
class ReviewFilters:
    search: str | None = None
    status: str | None = None  # a `ReviewStatus`
    rating: str | None = None  # "1" to "5"
    salon: str | None = None  # a salon's name


ALL_REVIEWS = ReviewFilters()


def _joined(query):
    return query.join(Tenant, Tenant.id == Review.tenant_id).join(
        User, User.id == Review.customer_user_id
    )


def _searched(query, filters: ReviewFilters):
    query = _joined(query)
    if filters.search:
        query = query.where(contains(filters.search, Review.body, User.name, Tenant.name))
    return query


def _review():
    return select(
        Review.id,
        Review.tenant_id,
        Review.body,
        Review.rating,
        Review.status,
        Review.created_at,
        User.name.label("customer_name"),
        Tenant.name.label("salon_name"),
    )


def reviews(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: ReviewFilters = ALL_REVIEWS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence[Row]:
    """`recent` is newest first unless reversed; the other sorts go upwards."""
    query = _searched(_review(), filters)
    if filters.status:
        query = query.where(Review.status == filters.status)
    if filters.rating:
        query = query.where(Review.rating == int(filters.rating))
    if filters.salon:
        query = query.where(Tenant.name == filters.salon)
    column, reverse = {
        "recent": (Review.created_at, not desc),
        "rating": (Review.rating, desc),
        "salon": (func.lower(Tenant.name), desc),
        "customer": (func.lower(User.name), desc),
        "status": (Review.status, desc),
    }[sort]
    ordering = column.desc() if reverse else column.asc()
    return session.execute(
        query.order_by(ordering, Review.created_at.desc(), Review.id).limit(limit).offset(offset)
    ).all()


def review_counts(session: Session, filters: ReviewFilters) -> tuple[int, list[tuple]]:
    """How many reviews exist, and `(status, rating, salon, count)` for those matching the
    search."""
    total = session.execute(select(func.count()).select_from(Review)).all()
    matching = _searched(
        select(
            Review.status.label("status"),
            cast(Review.rating, String).label("rating"),
            Tenant.name.label("salon"),
        ).select_from(Review),
        filters,
    ).subquery()
    columns = (matching.c.status, matching.c.rating, matching.c.salon)
    grouped = select(*columns, func.count()).group_by(*columns)
    return (total[0][0] if total else 0), [tuple(row) for row in session.execute(grouped).all()]


def review(session: Session, review_id: UUID) -> Row | None:
    return session.execute(_joined(_review()).where(Review.id == review_id)).first()


def set_status(session: Session, review_id: UUID, status: str) -> None:
    session.execute(update(Review).where(Review.id == review_id).values(status=status))
