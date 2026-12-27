"""The email outbox: the API queues, the worker claims and records.

Queueing happens in the same transaction as the change that causes the email.

Snapshot keys for booking kinds: `starts_at`, `ends_at` (ISO 8601 with offset), `services`
(list of names), `total` (string, two decimals) and, for a reschedule, `previous_starts_at`.
Account emails take no snapshot.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Row, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.security import hash_email_code
from app.db.models.identity import EmailCode, OneTimeToken, User
from app.db.models.messaging import MAX_ATTEMPTS, EmailKind, EmailOutbox, EmailStatus
from app.db.models.salon import Tenant
from app.db.session import Scope, set_scope, try_advisory_lock
from app.db.tokens import ACCOUNT_LOCK

# Wait after the first, second, ... attempt; the last one repeats.
RETRY_DELAYS = tuple(timedelta(minutes=minutes) for minutes in (1, 5, 15, 60))
_OUTBOX = EmailOutbox.__table__
_TOKENS = OneTimeToken.__table__
_CODES = EmailCode.__table__
CODE_LIFETIME = timedelta(minutes=10)
_USERS = User.__table__
_TENANTS = Tenant.__table__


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


@dataclass(frozen=True)
class ClaimedEmail:
    """One due row with what the worker needs to send it."""

    email_id: UUID
    kind: str
    # The number of this attempt, counted from 1. Above `MAX_ATTEMPTS`: none is left.
    attempt: int
    recipient: str | None = field(repr=False)  # None for an anonymised account
    recipient_name: str = field(repr=False)
    recipient_status: str
    salon_name: str | None  # the tenant's name; None without a tenant
    token_used: bool
    user_id: UUID
    tenant_id: UUID | None
    token_id: UUID | None
    snapshot: dict = field(default_factory=dict)  # booking emails: starts_at, ends_at, etc.


def _retry_delay(attempts: int) -> timedelta:
    return RETRY_DELAYS[min(max(attempts, 1), len(RETRY_DELAYS)) - 1]


def _lock_due_row(session: Session) -> Row | None:
    """The oldest due row that is free, locked until the transaction ends.

    The account is locked before the row, the order `issue_token` takes when it replaces a
    token and with it the row; the other order could deadlock. Neither lock is waited for.
    """
    due = (_OUTBOX.c.status == EmailStatus.PENDING) & (_OUTBOX.c.next_attempt_at <= func.now())
    busy: list[UUID] = []
    while True:
        candidate = session.execute(
            select(_OUTBOX.c.id, _OUTBOX.c.user_id)
            .where(due, _OUTBOX.c.id.not_in(busy))
            .order_by(_OUTBOX.c.next_attempt_at)
            .limit(1)
        ).first()
        if candidate is None:
            return None
        if try_advisory_lock(session, ACCOUNT_LOCK, candidate.user_id):
            row = session.execute(
                select(_OUTBOX)
                .where(due, _OUTBOX.c.id == candidate.id)
                .with_for_update(skip_locked=True)
            ).first()
            if row is not None:
                return row
        busy.append(candidate.id)


def claim_due_email(
    session: Session,
    *,
    token_hash: bytes,
    lifetimes: Mapping[str, timedelta],
    lease: timedelta,
    code: str | None = None,
) -> ClaimedEmail | None:
    """Claim one due row in the caller's `salon_worker` transaction. Commit before sending.

    1. Lock the oldest due `pending` row that no other worker holds, and set the
       transaction's tenant context to the row's.
    2. If an attempt is left, count it and move `next_attempt_at` forward by `lease`.
    3. If an attempt is left, `lifetimes` names the kind and the token is unused, store
       `token_hash` on the token, expiring that long from now.
    4. For an email code, store the hash of `code` on its row; a replaced row counts as
       a used token.
    5. Read the recipient, the salon name and whether the token is used.

    With no attempt left nothing is written and `attempt` is `MAX_ATTEMPTS + 1`; the caller
    records `failed`.
    """
    row = _lock_due_row(session)
    if row is None:
        return None
    set_scope(session, Scope(tenant_id=row.tenant_id))
    attempt = row.attempts + 1
    attempt_left = attempt <= MAX_ATTEMPTS
    if attempt_left:
        session.execute(
            update(_OUTBOX)
            .where(_OUTBOX.c.id == row.id)
            .values(attempts=attempt, next_attempt_at=func.clock_timestamp() + lease)
        )
    token_used = False
    if row.token_id is not None:
        token_used = session.execute(
            select(_TOKENS.c.used_at).where(_TOKENS.c.id == row.token_id)
        ).scalar_one() is not None
        if attempt_left and not token_used and row.kind in lifetimes:
            stored = session.execute(
                update(_TOKENS)
                .where(_TOKENS.c.id == row.token_id, _TOKENS.c.used_at.is_(None))
                .values(
                    token_hash=token_hash,
                    expires_at=func.clock_timestamp() + lifetimes[row.kind],
                )
            ).rowcount
            token_used = not stored  # used since it was read
    if row.kind == EmailKind.OWNER_EMAIL_CODE and attempt_left and code is not None:
        token_used = not session.execute(
            update(_CODES)
            .where(
                _CODES.c.id == row.event_id,
                _CODES.c.used_at.is_(None),
                _CODES.c.verified_at.is_(None),
            )
            .values(
                code_hash=hash_email_code(row.event_id, code),
                expires_at=func.clock_timestamp() + CODE_LIFETIME,
            )
        ).rowcount
    recipient = session.execute(
        select(_USERS.c.email, _USERS.c.name, _USERS.c.status).where(_USERS.c.id == row.user_id)
    ).one()
    salon_name = None
    if row.tenant_id is not None:
        salon_name = session.scalar(
            select(_TENANTS.c.name).where(_TENANTS.c.id == row.tenant_id)
        )
    return ClaimedEmail(
        email_id=row.id,
        kind=row.kind,
        attempt=attempt,
        recipient=recipient.email,
        recipient_name=recipient.name,
        recipient_status=recipient.status,
        salon_name=salon_name,
        token_used=token_used,
        user_id=row.user_id,
        tenant_id=row.tenant_id,
        token_id=row.token_id,
        snapshot=row.snapshot or {},
    )


def record_email_result(
    session: Session,
    *,
    email_id: UUID,
    outcome: Literal["sent", "retry", "failed", "skipped"],
    next_attempt_at: datetime | None = None,
) -> None:
    """Store how a claimed row ended, without counting an attempt. Only `pending` changes.

    `retry` keeps it pending until `next_attempt_at` (default: the delay for its attempt
    count), or ends it as `failed` when no attempt is left. A row replaced since the claim no
    longer exists, and then nothing happens.
    """
    pending = (_OUTBOX.c.id == email_id) & (_OUTBOX.c.status == EmailStatus.PENDING)
    if outcome == "retry":
        attempts = session.scalar(select(_OUTBOX.c.attempts).where(pending).with_for_update())
        if attempts is None:
            return
        if attempts >= MAX_ATTEMPTS:
            values = {"status": EmailStatus.FAILED}
        else:
            values = {
                "next_attempt_at": next_attempt_at
                or func.clock_timestamp() + _retry_delay(attempts)
            }
    elif outcome == "sent":
        values = {"status": EmailStatus.SENT, "sent_at": func.clock_timestamp()}
    elif outcome in ("failed", "skipped"):
        values = {"status": EmailStatus(outcome)}
    else:
        raise ValueError(f"Unknown email outcome: {outcome}")
    session.execute(update(_OUTBOX).where(pending).values(values))
