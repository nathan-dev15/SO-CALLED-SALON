"""Terms and daily limits of a salon's stylists.

Every write takes the stylist's lock exclusive before it reads, so it never runs beside a hold or
a confirm of that stylist. Saving what is already stored succeeds and logs nothing, so a repeated
click is harmless; a change made against an older answer is refused.
"""

import hashlib
import json
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.session import advisory_lock
from app.modules.booking.stylist_day import STYLIST_LOCK
from app.modules.identity.actor import Actor
from app.modules.pricing import repository
from app.modules.pricing.repository import NO_TERMS, Terms
from app.modules.pricing.schemas import Capacity, CapacityList, LimitChange, TermsChange


def _version(found) -> str:
    """Of what the form showed: the stored terms and the service's own price and duration."""
    seen = [*_stored(found), found.service_price, found.service_duration_minutes]
    return hashlib.sha256(json.dumps(seen, default=_plain).encode()).hexdigest()[:16]


def _plain(value: Decimal) -> str:
    return f"{value:.2f}"


def _stored(found) -> Terms:
    """The saved terms; no saved row is the same as one that follows the service."""
    return Terms(found.own_price, found.own_duration, found.own_buffer or 0)


def _row(found) -> Row:
    own = _stored(found)
    price = found.service_price if own.price is None else own.price
    duration = (
        found.service_duration_minutes if own.duration_minutes is None else own.duration_minutes
    )
    return Row(
        id=f"{found.stylist_id}:{found.service_id}",
        values={
            "stylist_id": str(found.stylist_id),
            "service_id": str(found.service_id),
            "stylist": found.stylist,
            "service": found.service,
            "price": float(price),
            "duration_minutes": duration,
            "buffer_minutes": own.buffer_minutes,
            "service_price": float(found.service_price),
            "service_duration_minutes": found.service_duration_minutes,
            "own_price": own.price is not None,
            "own_duration": own.duration_minutes is not None,
            "version": _version(found),
        },
    )


def list_terms(
    actor: Actor,
    page: Page,
    search: str | None,
    stylist_id: UUID | None,
    sort: str,
    desc: bool,
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.rows(
            session,
            actor.tenant_id,
            search=search,
            stylist_id=stylist_id,
            sort=sort,
            desc=desc,
            limit=page.limit + 1,
            offset=page.offset,
        )
        all_total, groups = repository.counts(session, actor.tenant_id, search)
        stylists = repository.stylists(session, actor.tenant_id)
    total, options = tally(
        groups,
        {"stylist_id": None if stylist_id is None else str(stylist_id)},
        {"stylist_id": [str(stylist.id) for stylist in stylists]},
    )
    return FilteredList(
        rows=[_row(f) for f in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def save_terms(
    actor: Actor, stylist_id: UUID, service_id: UUID, body: TermsChange
) -> ModuleData:
    new = Terms(body.price, body.duration_minutes, body.buffer_minutes)
    with actor.db.transaction() as session:
        found = _locked(session, actor, stylist_id, service_id)
        if _stored(found) != new:
            _refuse_stale(_version(found) == body.version)
            repository.save_terms(session, actor.tenant_id, stylist_id, service_id, new)
            _log_terms(actor, session, "stylist_terms.updated", found, new)
            found = repository.row(session, actor.tenant_id, stylist_id, service_id)
        return ModuleData(rows=[_row(found)])


def reset_terms(actor: Actor, stylist_id: UUID, service_id: UUID, version: str) -> ModuleData:
    with actor.db.transaction() as session:
        found = _locked(session, actor, stylist_id, service_id)
        if _stored(found) != NO_TERMS:
            _refuse_stale(_version(found) == version)
            repository.delete_terms(session, actor.tenant_id, stylist_id, service_id)
            _log_terms(actor, session, "stylist_terms.reset", found, NO_TERMS)
            found = repository.row(session, actor.tenant_id, stylist_id, service_id)
        return ModuleData(rows=[_row(found)])


def capacity(actor: Actor) -> CapacityList:
    with actor.db.transaction() as session:
        found = repository.stylists(session, actor.tenant_id)
    return CapacityList(
        stylists=[Capacity(id=s.id, name=s.name, daily_limit=s.daily_limit) for s in found]
    )


def save_limit(actor: Actor, stylist_id: UUID, body: LimitChange) -> Capacity:
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        found = repository.stylist(session, actor.tenant_id, stylist_id)
        if found is None:
            raise AppError(404)
        if found.daily_limit != body.daily_limit:
            _refuse_stale(found.daily_limit == body.previous)
            repository.save_limit(session, actor.tenant_id, stylist_id, body.daily_limit)
            actor.audit(
                session,
                "stylist_limit.updated",
                "stylist",
                stylist_id,
                changes={
                    "before": {"daily_limit": found.daily_limit},
                    "after": {"daily_limit": body.daily_limit},
                },
            )
        return Capacity(id=found.id, name=found.name, daily_limit=body.daily_limit)


def _locked(session: Session, actor: Actor, stylist_id: UUID, service_id: UUID):
    """The stylist and service as stored, read after the stylist is locked."""
    advisory_lock(session, STYLIST_LOCK, stylist_id)
    found = repository.row(session, actor.tenant_id, stylist_id, service_id)
    if found is None:
        raise AppError(404)
    return found


def _refuse_stale(current: bool) -> None:
    if not current:
        raise AppError(
            409,
            code="stale_version",
            message="This was changed meanwhile. Reload and try again.",
        )


def _log_terms(actor: Actor, session: Session, action: str, found, new: Terms) -> None:
    def entry(terms: Terms) -> dict:
        return {
            "service_id": str(found.service_id),
            "price": None if terms.price is None else float(terms.price),
            "duration_minutes": terms.duration_minutes,
            "buffer_minutes": terms.buffer_minutes,
        }

    changes = {"before": entry(_stored(found)), "after": entry(new)}
    actor.audit(session, action, "stylist", found.stylist_id, changes=changes)
