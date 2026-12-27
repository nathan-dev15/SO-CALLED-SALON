"""Super Admin's notification read marks and menu entries (migrations 0035, 0036)."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key


class NotificationRead(Base):
    __tablename__ = "notification_reads"
    __table_args__ = {"schema": "platform"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity.users.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(primary_key=True)
    read_at: Mapped[datetime] = mapped_column(server_default=text("now()"))


class MenuItem(Base):
    """A record only: no portal reads it yet."""

    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint("portal", "route", name="menu_items_portal_route_key"),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    portal: Mapped[str]
    label: Mapped[str]
    route: Mapped[str]
    position: Mapped[int] = mapped_column(server_default=text("0"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class TenantCategory(Base):
    """A business type, such as "Spa"."""

    __tablename__ = "tenant_categories"
    __table_args__ = (
        Index("tenant_categories_name_key", text("lower(name)"), unique=True),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    name: Mapped[str]
    position: Mapped[int] = mapped_column(server_default=text("0"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    # A ready image in files.uploads. No foreign key: uploads are never deleted.
    image_upload_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
