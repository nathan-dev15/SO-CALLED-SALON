"""SQL for the GST codes (salon_platform role). Callers open the transaction."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, exists, select, update
from sqlalchemy.orm import Session

from app.db.models.catalogue import Category
from app.db.models.commercial import GstCode


def list_codes(
    session: Session, *, used_for: str | None = None, active: bool | None = None
) -> Sequence[GstCode]:
    query = select(GstCode)
    if used_for is not None:
        query = query.where(GstCode.used_for == used_for)
    if active is not None:
        query = query.where(GstCode.active == active)
    return session.execute(query.order_by(GstCode.code)).scalars().all()


def get_code(session: Session, code_id: UUID) -> GstCode | None:
    return session.execute(select(GstCode).where(GstCode.id == code_id)).scalar_one_or_none()


def add_code(session: Session, **values) -> UUID:
    code = GstCode(**values)
    session.add(code)
    session.flush()
    return code.id


def update_code(session: Session, code_id: UUID, **values) -> GstCode | None:
    """The row as stored afterwards; None when it is gone."""
    session.execute(update(GstCode).where(GstCode.id == code_id).values(**values))
    return get_code(session, code_id)


def delete_code(session: Session, code_id: UUID) -> bool:
    """False when nothing was deleted."""
    removed = delete(GstCode).where(GstCode.id == code_id).returning(GstCode.id)
    return session.execute(removed).scalar_one_or_none() is not None


def in_use(session: Session, code_id: UUID) -> bool:
    """A category points at this code."""
    return session.execute(
        select(exists().where(Category.gst_code_id == code_id))
    ).scalar_one()
