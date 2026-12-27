"""`Outbox` on the database, as `salon_worker`. Each call is one committed transaction."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from uuid import UUID

from app.db.outbox import claim_due_email, record_email_result
from app.db.session import Database
from app.jobs.outbox import ClaimedEmail, Outcome


class DatabaseOutbox:
    """`database` is the worker login, which holds its privileges directly (no roles)."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def claim(
        self,
        *,
        token_hash: bytes,
        lifetimes: Mapping[str, timedelta],
        lease: timedelta,
        code: str | None = None,
    ) -> ClaimedEmail | None:
        with self._database.transaction() as session:
            row = claim_due_email(
                session, token_hash=token_hash, lifetimes=lifetimes, lease=lease, code=code
            )
        # Returned only after the commit, so the link is valid before it is sent.
        if row is None:
            return None
        return ClaimedEmail(
            email_id=row.email_id,
            kind=row.kind,
            attempt=row.attempt,
            recipient=row.recipient,
            recipient_name=row.recipient_name,
            recipient_status=row.recipient_status,
            salon_name=row.salon_name,
            token_used=row.token_used,
            snapshot=row.snapshot,
        )

    def record(
        self, *, email_id: UUID, outcome: Outcome, next_attempt_at: datetime | None = None
    ) -> None:
        with self._database.transaction() as session:
            record_email_result(
                session, email_id=email_id, outcome=outcome, next_attempt_at=next_attempt_at
            )
