"""What the email worker needs from the database.

`app.jobs.db_outbox` implements it with the helpers of `app.db.outbox`; unit tests use a fake.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal, Protocol
from uuid import UUID

Outcome = Literal["sent", "retry", "failed", "skipped"]


@dataclass(frozen=True)
class ClaimedEmail:
    email_id: UUID
    kind: str
    # The number of this attempt, counted from 1. Above `MAX_ATTEMPTS`: none is left.
    attempt: int
    recipient: str | None = field(repr=False)  # None for an anonymised account
    recipient_name: str = field(repr=False)
    recipient_status: str
    salon_name: str | None = None  # the tenant's name; None for a password reset
    token_used: bool = False
    snapshot: dict = field(default_factory=dict)  # booking emails: starts_at, ends_at, etc.


class Outbox(Protocol):
    def claim(
        self,
        *,
        token_hash: bytes,
        lifetimes: Mapping[str, timedelta],
        lease: timedelta,
        code: str | None = None,
    ) -> ClaimedEmail | None:
        """Take one due row, or None, in ONE transaction that is committed on return.

        In that transaction: claim the row (skipping locked rows) and set its tenant
        context; if an attempt is left, count it, move `next_attempt_at` forward by
        `lease` and, when `kind` is in `lifetimes` and the token is unused, store
        `token_hash` with an expiry of now plus that lifetime; read the recipient and
        the salon name. For an email code, store the hash of `code` on its row instead.
        """

    def record(
        self, *, email_id: UUID, outcome: Outcome, next_attempt_at: datetime | None = None
    ) -> None:
        """Store the result in its own transaction. It must not count another attempt."""
