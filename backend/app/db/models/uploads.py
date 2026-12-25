"""Schema `files`: user uploads (images and PDFs).

The check constraints and the row-security policies live in migration 0020 only;
autogenerate does not compare them. A row is owned by the account named in
`user_id` and moves from `pending` to `ready` or `rejected`.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, uuid_key


class UploadStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    REJECTED = "rejected"


class Upload(Base):
    __tablename__ = "uploads"
    __table_args__ = (
        UniqueConstraint("s3_key", name="uploads_s3_key_key"),
        Index("uploads_user_id_idx", "user_id", text("created_at DESC")),
        {"schema": "files"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.users.id"))
    original_name: Mapped[str]
    content_type: Mapped[str]
    s3_key: Mapped[str]
    size: Mapped[int]
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    created_at: Mapped[datetime] = created_at()
