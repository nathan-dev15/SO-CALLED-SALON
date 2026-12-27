"""Salons' offers as Super Admin sees them: list, block and unblock. Never create or edit."""

from datetime import date, datetime
from uuid import UUID

from app.booking.slots import INDIA
from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.models.marketing import OfferModeration, OfferStatus
from app.modules.identity.actor import Actor
from app.modules.salon_offers import repository

_STATUSES = (*(s.value for s in OfferStatus), OfferModeration.BLOCKED.value)
_VALIDITY = ("running", "upcoming", "expired")
_COLUMNS = {"amount": "amount_off", "percent": "percent_off", "fixed_price": "fixed_price"}


def india_today() -> date:
    return datetime.now(tz=INDIA).date()


def _row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "salon_name": found.salon_name,
            "services": found.services or "",
            "discount_type": found.discount_type,
            "value": f"{getattr(found, _COLUMNS[found.discount_type]):.2f}",
            "starts_on": found.starts_on.isoformat(),
            "ends_on": found.ends_on.isoformat(),
            "status": found.status,
            "moderation": found.moderation,
        },
    )


def list_offers(
    actor: Actor,
    page: Page,
    filters: repository.OfferFilters = repository.ALL_OFFERS,
    sort: str = "recent",
    desc: bool = False,
) -> FilteredList:
    today = india_today()
    with actor.db.transaction() as session:
        found = repository.offers(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            today=today,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.offer_counts(session, filters, today)
    salons = sorted({row[1] for row in groups}, key=str.lower)
    total, options = tally(
        groups,
        {"status": filters.status, "salon": filters.salon, "validity": filters.validity},
        {"status": _STATUSES, "salon": salons, "validity": _VALIDITY},
    )
    return FilteredList(
        rows=[_row(o) for o in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def moderate(actor: Actor, offer_id: UUID, moderation: str) -> ModuleData:
    with actor.db.transaction() as session:
        stored = repository.offer(session, offer_id, lock=True)
        if stored is None:
            raise AppError(404)
        if stored.moderation == moderation:
            return ModuleData(rows=[_row(stored)])
        repository.set_moderation(session, offer_id, moderation)
        blocked = moderation == OfferModeration.BLOCKED
        actor.audit(
            session,
            "salon_offer.blocked" if blocked else "salon_offer.unblocked",
            "offer",
            offer_id,
            tenant_id=stored.tenant_id,
        )
        return ModuleData(rows=[_row(repository.offer(session, offer_id))])
