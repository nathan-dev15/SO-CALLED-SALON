"""Review moderation: list, hide and restore. The rating and the words are never changed."""

from uuid import UUID

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.models.commercial import ReviewStatus
from app.modules.identity.actor import Actor
from app.modules.reviews import repository

RATINGS = ("5", "4", "3", "2", "1")


def _row(stored, status: str | None = None) -> Row:
    return Row(
        id=str(stored.id),
        values={
            "body": stored.body,
            "customer_name": stored.customer_name,
            "salon_name": stored.salon_name,
            "rating": stored.rating,
            "status": status or stored.status,
            "created_at": stored.created_at.isoformat(),
        },
    )


def list_reviews(
    actor: Actor, page: Page, filters: repository.ReviewFilters, sort: str, desc: bool
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.reviews(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.review_counts(session, filters)
    salons = sorted({salon for _, _, salon, _ in groups}, key=str.lower)
    total, options = tally(
        groups,
        {"status": filters.status, "rating": filters.rating, "salon": filters.salon},
        {"status": [s.value for s in ReviewStatus], "rating": RATINGS, "salon": salons},
    )
    return FilteredList(
        rows=[_row(r) for r in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def change_status(actor: Actor, review_id: UUID, status: ReviewStatus) -> ModuleData:
    with actor.db.transaction() as session:
        stored = repository.review(session, review_id)
        if stored is None:
            raise AppError(404)
        if stored.status != status:
            repository.set_status(session, review_id, status.value)
            actor.audit(
                session,
                "review.hidden" if status is ReviewStatus.HIDDEN else "review.restored",
                "review",
                review_id,
                tenant_id=stored.tenant_id,
                changes={"status": status.value},
            )
        return ModuleData(rows=[_row(stored, status.value)])
