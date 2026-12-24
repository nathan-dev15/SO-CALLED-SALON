"""Writing audit events (DATABASE_DESIGN.md 6)."""

import json
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.db.models.audit import AuditEvent


def json_safe(changes: Mapping[str, Any] | None) -> dict[str, Any]:
    """`changes` as plain JSON values: a price (Decimal), a date or an id becomes text."""
    return json.loads(json.dumps(dict(changes or {}), default=str))


def record_event(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID | None = None,
    tenant_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    actor_role: str | None = None,
    changes: Mapping[str, Any] | None = None,
    request_id: str | None = None,
    source_ip: str | None = None,
) -> None:
    """Add an event in the caller's transaction. `changes` must hold no personal data."""
    session.execute(
        insert(AuditEvent.__table__)
        .values(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            changes=json_safe(changes),
            request_id=request_id,
            source_ip=source_ip,
        )
        .inline()  # no RETURNING: writers have no SELECT
    )
