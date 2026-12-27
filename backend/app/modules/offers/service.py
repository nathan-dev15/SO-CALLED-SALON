"""Platform-funded offers. Nothing here is applied to a booking; every change is audited."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.models.marketing import OfferStatus
from app.modules.identity.actor import Actor
from app.modules.offers import repository
from app.modules.offers.schemas import NewOffer, OfferChanges

_COLUMNS = {"amount": "amount_off", "percent": "percent_off", "fixed_price": "fixed_price"}


def _value(found) -> Decimal:
    return getattr(found, _COLUMNS[found.discount_type])


def _row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "eligibility": found.eligibility,
            "discount_type": found.discount_type,
            "value": f"{_value(found):.2f}",
            "starts_on": found.starts_on.isoformat(),
            "ends_on": found.ends_on.isoformat(),
            "status": found.status,
        },
    )


def _discount(kind: str, value: Decimal) -> dict:
    """The three value columns: exactly the one the type names is set."""
    if kind != "fixed_price" and value <= 0:
        raise AppError(422, message="The discount must be more than zero")
    if kind == "percent" and value > 100:
        raise AppError(422, message="A percentage is at most 100")
    return {column: value if name == kind else None for name, column in _COLUMNS.items()}


def _check_dates(starts_on: date, ends_on: date) -> None:
    if starts_on > ends_on:
        raise AppError(422, message="The end date must not be before the start date")


def list_offers(
    actor: Actor,
    page: Page,
    filters: repository.OfferFilters = repository.ALL_OFFERS,
    sort: str = "recent",
    desc: bool = False,
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.offers(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.offer_counts(session, filters)
    total, options = tally(
        groups, {"status": filters.status}, {"status": [s.value for s in OfferStatus]}
    )
    return FilteredList(
        rows=[_row(o) for o in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def create_offer(actor: Actor, new: NewOffer) -> ModuleData:
    _check_dates(new.starts_on, new.ends_on)
    values = new.model_dump(exclude={"value"}) | _discount(new.discount_type, new.value)
    with actor.db.transaction() as session:
        offer_id = repository.add_offer(session, **values)
        actor.audit(session, "offer.created", "offer", offer_id, changes=new.model_dump())
        return ModuleData(rows=[_row(repository.offer(session, offer_id))])


def update_offer(actor: Actor, offer_id: UUID, changes: OfferChanges) -> ModuleData:
    values = changes.given()
    with actor.db.transaction() as session:
        stored = repository.offer(session, offer_id, lock=True)
        if stored is None:
            raise AppError(404)
        if not values:
            return ModuleData(rows=[_row(stored)])
        # A draft can be deleted and an offer that has been active cannot, so there is no way
        # back to draft. Pausing is for an offer that has run.
        status = values.get("status", stored.status)
        if status != stored.status and "draft" in (status, stored.status):
            if status != "active":
                raise AppError(422, message=f"A {stored.status} offer cannot become {status}")
        _check_dates(
            values.get("starts_on", stored.starts_on), values.get("ends_on", stored.ends_on)
        )
        columns = {k: v for k, v in values.items() if k not in ("discount_type", "value")}
        if "discount_type" in values or "value" in values:
            kind = values.get("discount_type", stored.discount_type)
            if kind != stored.discount_type and "value" not in values:
                raise AppError(422, message="Give the value for the new discount type")
            columns["discount_type"] = kind
            columns |= _discount(kind, values.get("value", _value(stored)))
        repository.update_offer(session, offer_id, **columns)
        actor.audit(session, "offer.updated", "offer", offer_id, changes=values)
        return ModuleData(rows=[_row(repository.offer(session, offer_id))])


def delete_offer(actor: Actor, offer_id: UUID) -> None:
    with actor.db.transaction() as session:
        stored = repository.offer(session, offer_id, lock=True)
        if stored is None:
            raise AppError(404)
        if stored.status != "draft" or not repository.delete_draft(session, offer_id):
            raise AppError(409, message="Only a draft offer can be deleted")
        actor.audit(
            session, "offer.deleted", "offer", offer_id, changes={"name": stored.name}
        )
