"""Schema `platform`: the global category and plan lists, written by Super Admin only."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Numeric, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at, updated_at, uuid_key


class Settings(Base):
    """Platform singleton — one row (id='platform') holds global defaults."""

    __tablename__ = "settings"
    __table_args__ = {"schema": "platform"}

    id: Mapped[str] = mapped_column(primary_key=True, server_default=text("'platform'"))
    hold_minutes: Mapped[int] = mapped_column(server_default=text("15"))
    max_sessions: Mapped[int] = mapped_column(server_default=text("5"))
    # Home-page config. The CHECK constraints and the public row-security live in migrations
    # 0023 and 0024 only; autogenerate does not compare them.
    home_snow_enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    home_theme_accent: Mapped[str] = mapped_column(server_default=text("'#d9f76e'"))
    home_hero_style: Mapped[str] = mapped_column(server_default=text("'light'"))
    home_promo_banner_upload_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    updated_at: Mapped[datetime] = updated_at()


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        Index("categories_name_key", text("lower(name)"), unique=True),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = uuid_key()
    name: Mapped[str]
    description: Mapped[str] = mapped_column(server_default=text("''"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    # Optional GST code for this category; nothing is taxed, it is reference data only.
    gst_code_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform.gst_codes.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = {"schema": "platform"}

    id: Mapped[uuid.UUID] = uuid_key()
    name: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    billing_interval: Mapped[str]
    description: Mapped[str] = mapped_column(server_default=text("''"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
