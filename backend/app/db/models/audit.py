"""Schema `audit`: append only. Write with `app.db.audit.record_event`."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditEvent(Base):
    """Read model. Ids and non-personal values only."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(server_default=text("clock_timestamp()"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("salon.tenants.id"))
    actor_user_id: Mapped[uuid.UUID | None]
    actor_role: Mapped[str | None]
    action: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[uuid.UUID | None]
    changes: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    request_id: Mapped[str | None]
    source_ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))

    __table_args__ = (
        Index("events_tenant_id_occurred_at_idx", "tenant_id", occurred_at.column.desc()),
        Index("events_entity_idx", "entity_type", "entity_id"),
        Index("events_occurred_at_brin", "occurred_at", postgresql_using="brin"),
        # An ORM insert would need RETURNING, and so SELECT.
        {"schema": "audit", "implicit_returning": False},
    )
