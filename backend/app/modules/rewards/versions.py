"""SQL for versioned policies: reward policies and membership plans (salon_platform role).

Both tables work alike: saved as a draft, at most one active, only a draft deleted.
"""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models.commercial import MembershipPlan, PolicyStatus, RewardPolicy
from app.db.session import advisory_lock_text

Model = type[RewardPolicy] | type[MembershipPlan]
Version = RewardPolicy | MembershipPlan


def lock(session: Session, model: Model) -> None:
    """One writer of a table at a time: a draft cannot be edited or deleted while it is being
    activated, and two activations cannot cross."""
    advisory_lock_text(session, "versions", model.__tablename__)


def list_all(session: Session, model: Model) -> list[Version]:
    return list(session.execute(select(model).order_by(model.created_at.desc())).scalars().all())


def get(session: Session, model: Model, version_id: UUID) -> Version | None:
    return session.get(model, version_id)


def add(session: Session, model: Model, values: dict) -> Version:
    version = model(status=PolicyStatus.DRAFT.value, **values)
    session.add(version)
    session.flush()
    return version


def save(session: Session) -> None:
    session.flush()


def retire_active(session: Session, model: Model) -> list[UUID]:
    """Must run before another version is set active: the database allows one."""
    return list(
        session.execute(
            update(model)
            .where(model.status == PolicyStatus.ACTIVE.value)
            .values(status=PolicyStatus.RETIRED.value)
            .returning(model.id)
            .execution_options(synchronize_session=False)
        )
        .scalars()
        .all()
    )


def delete(session: Session, version: Version) -> None:
    session.delete(version)
    session.flush()
