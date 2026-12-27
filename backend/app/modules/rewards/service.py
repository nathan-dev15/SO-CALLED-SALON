"""Versioned policies: draft, activate (retiring the previous one), delete a draft.

Configuration only. Nothing here grants points, issues credit or sells anything.
`app.modules.memberships` uses it too.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.schemas import ModuleData, Row
from app.db.models.commercial import PolicyStatus, RewardPolicy
from app.modules.identity.actor import Actor
from app.modules.rewards import versions

_ORDER = {PolicyStatus.ACTIVE: 0, PolicyStatus.DRAFT: 1, PolicyStatus.RETIRED: 2}


@dataclass(frozen=True)
class Kind:
    model: versions.Model
    name: str
    """The audit log's entity type, and the start of its action names."""
    values: Callable[[versions.Version], dict[str, str | int]]


REWARD_POLICY = Kind(
    RewardPolicy,
    "reward_policy",
    lambda p: {
        "joining_points": p.joining_points,
        "max_redemption": p.max_redemption,
        "point_value": f"{p.point_value:.2f}",
        "validity_days": p.validity_days,
    },
)


def _row(kind: Kind, version: versions.Version) -> Row:
    return Row(id=str(version.id), values=kind.values(version) | {"status": version.status})


def _draft(session: Session, kind: Kind, version_id: UUID) -> versions.Version:
    """The draft to change, under the table's lock."""
    versions.lock(session, kind.model)
    version = versions.get(session, kind.model, version_id)
    if version is None:
        raise AppError(404)
    if version.status != PolicyStatus.DRAFT:
        raise AppError(409, message="Only a draft can be changed")
    return version


def list_versions(actor: Actor, kind: Kind) -> ModuleData:
    """The active version first, then drafts, then retired ones; newest first within each."""
    with actor.db.transaction() as session:
        found = versions.list_all(session, kind.model)
        found.sort(key=lambda v: _ORDER[v.status])
        return ModuleData(rows=[_row(kind, v) for v in found])


def create(actor: Actor, kind: Kind, values: dict) -> ModuleData:
    with actor.db.transaction() as session:
        version = versions.add(session, kind.model, values)
        actor.audit(session, f"{kind.name}.created", kind.name, version.id, changes=values)
        return ModuleData(rows=[_row(kind, version)])


def update(actor: Actor, kind: Kind, version_id: UUID, values: dict) -> ModuleData:
    with actor.db.transaction() as session:
        version = _draft(session, kind, version_id)
        if values:
            for name, value in values.items():
                setattr(version, name, value)
            versions.save(session)
            actor.audit(session, f"{kind.name}.updated", kind.name, version_id, changes=values)
        return ModuleData(rows=[_row(kind, version)])


def activate(actor: Actor, kind: Kind, version_id: UUID) -> ModuleData:
    with actor.db.transaction() as session:
        version = _draft(session, kind, version_id)
        for retired in versions.retire_active(session, kind.model):
            actor.audit(session, f"{kind.name}.retired", kind.name, retired)
        version.status = PolicyStatus.ACTIVE.value
        versions.save(session)
        actor.audit(
            session, f"{kind.name}.activated", kind.name, version_id, changes=kind.values(version)
        )
        return ModuleData(rows=[_row(kind, version)])


def delete(actor: Actor, kind: Kind, version_id: UUID) -> None:
    with actor.db.transaction() as session:
        version = _draft(session, kind, version_id)
        values = kind.values(version)
        versions.delete(session, version)
        actor.audit(session, f"{kind.name}.deleted", kind.name, version_id, changes=values)
