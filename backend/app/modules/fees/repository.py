"""SQL for the platform fee slabs and the launch waiver (salon_platform role)."""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.models.commercial import FeeSettings, FeeSlab


def list_slabs(session: Session) -> Sequence[FeeSlab]:
    return session.execute(select(FeeSlab).order_by(FeeSlab.from_amount)).scalars().all()


def get_slab(session: Session, slab_id: UUID) -> FeeSlab | None:
    return session.execute(select(FeeSlab).where(FeeSlab.id == slab_id)).scalar_one_or_none()


def add_slab(session: Session, *, from_amount: Decimal, fee: Decimal) -> UUID:
    slab = FeeSlab(from_amount=from_amount, fee=fee)
    session.add(slab)
    session.flush()
    return slab.id


def update_slab(session: Session, slab_id: UUID, **values) -> FeeSlab | None:
    """The row as stored afterwards; None when it is gone."""
    session.execute(update(FeeSlab).where(FeeSlab.id == slab_id).values(**values))
    return get_slab(session, slab_id)


def delete_slab(session: Session, slab_id: UUID) -> bool:
    """False when nothing was deleted. The row policy never lets the 0 slab go."""
    deleted = delete(FeeSlab).where(FeeSlab.id == slab_id).returning(FeeSlab.id)
    return session.execute(deleted).scalar_one_or_none() is not None


def launch_waiver(session: Session) -> bool | None:
    return session.execute(select(FeeSettings.launch_waiver)).scalar_one_or_none()


def set_launch_waiver(session: Session, on: bool) -> bool:
    changed = update(FeeSettings).values(launch_waiver=on).returning(FeeSettings.id)
    return session.execute(changed).scalar_one_or_none() is not None
