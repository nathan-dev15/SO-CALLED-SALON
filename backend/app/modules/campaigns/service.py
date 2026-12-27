"""Growth and campaign drafts. Drafts only: nothing is sent, granted, placed or sold."""

from uuid import UUID

from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.models.commercial import CampaignKind
from app.db.session import advisory_lock
from app.modules.campaigns import repository
from app.modules.campaigns.schemas import Draft
from app.modules.identity.actor import Actor

_ENTITY = "campaign_draft"


def _row(stored) -> Row:
    return Row(
        id=str(stored.id),
        values={
            **stored.config,
            "kind": stored.kind,
            "name": stored.name,
            "updated_at": stored.updated_at.isoformat(),
        },
    )


def list_drafts(
    actor: Actor, page: Page, filters: repository.DraftFilters, sort: str, desc: bool
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.drafts(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.draft_counts(session, filters)
    total, options = tally(
        groups, {"kind": filters.kind}, {"kind": [kind.value for kind in CampaignKind]}
    )
    return FilteredList(
        rows=[_row(d) for d in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def create_draft(actor: Actor, new: Draft) -> ModuleData:
    config = new.config.model_dump(mode="json")
    with actor.db.transaction() as session:
        if new.kind == CampaignKind.REFERRAL:
            # One set of referral settings. The lock stops two first saves at once.
            advisory_lock(session, "campaigns.referral", UUID(int=0))
            if repository.has_referral(session):
                raise AppError(409, message="A referral draft already exists")
        draft_id = repository.add_draft(session, kind=new.kind, name=new.name, config=config)
        actor.audit(
            session,
            "campaign.created",
            _ENTITY,
            draft_id,
            changes={"kind": new.kind, "name": new.name, "config": config},
        )
        return ModuleData(rows=[_row(repository.draft(session, draft_id))])


def update_draft(actor: Actor, draft_id: UUID, changes: Draft) -> ModuleData:
    """The whole name and configuration are replaced. The kind stays."""
    config = changes.config.model_dump(mode="json")
    with actor.db.transaction() as session:
        stored = repository.draft(session, draft_id)
        if stored is None:
            raise AppError(404)
        if stored.kind != changes.kind:
            raise AppError(422, message="The kind of a draft cannot be changed")
        changed = repository.update_draft(session, draft_id, name=changes.name, config=config)
        actor.audit(
            session,
            "campaign.updated",
            _ENTITY,
            draft_id,
            changes={"kind": changes.kind, "name": changes.name, "config": config},
        )
        return ModuleData(rows=[_row(changed)])


def delete_draft(actor: Actor, draft_id: UUID) -> None:
    with actor.db.transaction() as session:
        stored = repository.draft(session, draft_id)
        if stored is None:
            raise AppError(404)
        repository.delete_draft(session, draft_id)
        actor.audit(
            session,
            "campaign.deleted",
            _ENTITY,
            draft_id,
            changes={"kind": stored.kind, "name": stored.name},
        )
