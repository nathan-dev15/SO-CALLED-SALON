"""SQL for `platform.campaign_drafts`, run as `salon_platform`."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Row, delete, func, select
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.commercial import CampaignDraft, CampaignKind


@dataclass(frozen=True)
class DraftFilters:
    search: str | None = None
    kind: str | None = None  # a `CampaignKind`


ALL_DRAFTS = DraftFilters()

_COLUMNS = (
    CampaignDraft.id,
    CampaignDraft.kind,
    CampaignDraft.name,
    CampaignDraft.config,
    CampaignDraft.updated_at,
)


def _searched(query, filters: DraftFilters):
    if filters.search:
        query = query.where(contains(filters.search, CampaignDraft.name))
    return query


def drafts(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: DraftFilters = ALL_DRAFTS,
    sort: str = "recent",
    desc: bool = False,
) -> Sequence[Row]:
    """`recent` is the last changed first unless reversed; the other sorts are A to Z."""
    query = _searched(select(*_COLUMNS), filters)
    if filters.kind:
        query = query.where(CampaignDraft.kind == filters.kind)
    column, reverse = {
        "recent": (CampaignDraft.updated_at, not desc),
        "name": (func.lower(CampaignDraft.name), desc),
        "kind": (CampaignDraft.kind, desc),
    }[sort]
    ordering = column.desc() if reverse else column.asc()
    return session.execute(
        query.order_by(ordering, CampaignDraft.id).limit(limit).offset(offset)
    ).all()


def draft_counts(session: Session, filters: DraftFilters) -> tuple[int, list[tuple]]:
    """How many drafts exist, and `(kind, count)` for those matching the search."""
    total = session.execute(select(func.count()).select_from(CampaignDraft)).all()
    grouped = _searched(
        select(CampaignDraft.kind, func.count()).group_by(CampaignDraft.kind), filters
    )
    return (total[0][0] if total else 0), [tuple(row) for row in session.execute(grouped).all()]


def draft(session: Session, draft_id: UUID) -> Row | None:
    return session.execute(select(*_COLUMNS).where(CampaignDraft.id == draft_id)).first()


def has_referral(session: Session) -> bool:
    query = select(CampaignDraft.id).where(CampaignDraft.kind == CampaignKind.REFERRAL).limit(1)
    return session.execute(query).first() is not None


def add_draft(session: Session, *, kind: str, name: str, config: dict) -> UUID:
    row = CampaignDraft(kind=kind, name=name, config=config)
    session.add(row)
    session.flush()
    return row.id


def update_draft(session: Session, draft_id: UUID, *, name: str, config: dict) -> Row | None:
    stored = session.get(CampaignDraft, draft_id)
    if stored is None:
        return None
    stored.name, stored.config = name, config
    session.flush()
    return draft(session, draft_id)


def delete_draft(session: Session, draft_id: UUID) -> None:
    session.execute(delete(CampaignDraft).where(CampaignDraft.id == draft_id))
