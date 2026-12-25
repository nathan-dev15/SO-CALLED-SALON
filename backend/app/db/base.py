"""Declarative base. The migrations are hand written; these models must match them."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, FetchedValue, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMAS = (
    "app",
    "identity",
    "salon",
    "booking",
    "platform",
    "audit",
    "messaging",
    "files",
    "marketing",
)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), str: Text}
    # No RETURNING for server defaults: it needs SELECT, which some writing roles lack.
    __mapper_args__ = {"eager_defaults": False}


def uuid_key() -> Mapped[uuid.UUID]:
    return mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


def created_at() -> Mapped[datetime]:
    return mapped_column(server_default=text("now()"))


def updated_at() -> Mapped[datetime]:
    """Kept current by a database trigger."""
    return mapped_column(server_default=text("now()"), server_onupdate=FetchedValue())
