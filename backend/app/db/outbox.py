"""Queueing email in the same transaction as the change that causes it.

Snapshot keys for booking kinds: `starts_at`, `ends_at` (ISO 8601 with offset), `services`
(list of names), `total` (string, two decimals) and, for a reschedule, `previous_starts_at`.
Account emails take no snapshot.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models.messaging import EmailKind, EmailOutbox


def enqueue_email(
    session: Session,
    *,
    kind: EmailKind,
    event_id: UUID,
    user_id: UUID,
    tenant_id: UUID | None = None,
    appointment_id: UUID | None = None,
    token_id: UUID | None = None,
    snapshot: Mapping[str, Any] | None = None,
) -> None:
    """Add one row for the event. A repeat of the same `(kind, event_id)` adds nothing.

    `event_id` identifies the change: the hold for a confirm or reschedule, the appointment
    for a cancel, the token for a link email, and a new id for `account_exists`.
    """
    session.execute(
        insert(EmailOutbox.__table__)
        .values(
            kind=EmailKind(kind),
            event_id=event_id,
            user_id=user_id,
            tenant_id=tenant_id,
            appointment_id=appointment_id,
            token_id=token_id,
            snapshot=dict(snapshot or {}),
        )
        # No conflict target and no RETURNING: both would need SELECT.
        .on_conflict_do_nothing()
        .inline()
    )
