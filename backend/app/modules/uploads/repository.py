"""SQL for files.uploads. Row security restricts every statement to the caller's own
rows (user_id = app.current_user_id()); the queries add the status filter."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models.uploads import Upload, UploadStatus


@dataclass(frozen=True)
class UploadRow:
    id: UUID
    original_name: str
    content_type: str
    s3_key: str
    size: int
    status: str
    created_at: datetime


def _row(found) -> UploadRow:
    return UploadRow(
        id=found.id,
        original_name=found.original_name,
        content_type=found.content_type,
        s3_key=found.s3_key,
        size=found.size,
        status=found.status,
        created_at=found.created_at,
    )


def insert_pending(
    session: Session,
    *,
    upload_id: UUID,
    user_id: UUID,
    original_name: str,
    content_type: str,
    s3_key: str,
    size: int,
) -> None:
    """Add a pending row the caller owns (RLS checks WITH CHECK user_id = self)."""
    session.execute(
        insert(Upload.__table__).values(
            id=upload_id,
            user_id=user_id,
            original_name=original_name,
            content_type=content_type,
            s3_key=s3_key,
            size=size,
            status=UploadStatus.PENDING,
        )
    )


def find(
    session: Session, *, upload_id: UUID, status: str, owner_id: UUID | None = None
) -> UploadRow | None:
    """The row of this id and status that row security shows, or None.

    Pass owner_id for a role whose policy shows more than its own rows.
    """
    query = select(
        Upload.id,
        Upload.original_name,
        Upload.content_type,
        Upload.s3_key,
        Upload.size,
        Upload.status,
        Upload.created_at,
    ).where(Upload.id == upload_id, Upload.status == status)
    if owner_id is not None:
        query = query.where(Upload.user_id == owner_id)
    found = session.execute(query).first()
    return None if found is None else _row(found)


def find_ready(
    session: Session, upload_ids: Collection[UUID], *, owner_id: UUID | None = None
) -> list[UploadRow]:
    """The ready files among these ids that row security shows, in one query.

    Pass owner_id when only the files of that account may be used.
    """
    query = select(
        Upload.id,
        Upload.original_name,
        Upload.content_type,
        Upload.s3_key,
        Upload.size,
        Upload.status,
        Upload.created_at,
    ).where(Upload.id.in_(upload_ids), Upload.status == UploadStatus.READY)
    if owner_id is not None:
        query = query.where(Upload.user_id == owner_id)
    return [_row(row) for row in session.execute(query).all()]


def list_ready(session: Session, *, limit: int) -> list[UploadRow]:
    """The caller's own ready uploads, newest first."""
    rows = session.execute(
        select(
            Upload.id,
            Upload.original_name,
            Upload.content_type,
            Upload.s3_key,
            Upload.size,
            Upload.status,
            Upload.created_at,
        )
        .where(Upload.status == UploadStatus.READY)
        .order_by(Upload.created_at.desc())
        .limit(limit)
    ).all()
    return [_row(row) for row in rows]


def mark_ready(session: Session, *, upload_id: UUID, s3_key: str, size: int) -> None:
    session.execute(
        update(Upload)
        .where(Upload.id == upload_id, Upload.status == UploadStatus.PENDING)
        .values(s3_key=s3_key, size=size, status=UploadStatus.READY)
        .execution_options(synchronize_session=False)
    )


def mark_rejected(session: Session, *, upload_id: UUID) -> None:
    session.execute(
        update(Upload)
        .where(Upload.id == upload_id, Upload.status == UploadStatus.PENDING)
        .values(status=UploadStatus.REJECTED)
        .execution_options(synchronize_session=False)
    )
