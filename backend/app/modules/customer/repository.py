"""SQL for customer registration and profile. All writes run as `salon_auth`."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models.identity import Credential, OneTimeToken, TokenKind, User, UserStatus
from app.db.models.messaging import EmailKind, EmailOutbox
from app.db.outbox import enqueue_email


@dataclass(frozen=True)
class VerificationTokenRow:
    id: UUID
    user_id: UUID
    expired: bool

_now = func.clock_timestamp


@dataclass(frozen=True)
class RegistrationUser:
    id: UUID
    status: str
    verified: bool


def find_user_for_registration(session: Session, email: str) -> RegistrationUser | None:
    """Find a user by email (case-insensitive). Returns minimal info for registration logic."""
    row = session.execute(
        select(User.id, User.status, User.email_verified_at)
        .where(func.lower(User.email) == email)
    ).first()
    if row is None:
        return None
    return RegistrationUser(row.id, row.status, row.email_verified_at is not None)


def create_user(session: Session, *, email: str, name: str, phone: str) -> UUID:
    """Insert a new user row with status `invited`. Returns the new user id."""
    user_id = uuid4()
    session.execute(
        insert(User.__table__).values(
            id=user_id,
            email=email,
            name=name,
            phone=phone,
            status=UserStatus.INVITED,
        )
    )
    return user_id


def upsert_credential(session: Session, *, user_id: UUID, password_hash: str) -> None:
    """Insert or replace the credential row for a user."""
    session.execute(
        insert(Credential.__table__)
        .values(user_id=user_id, password_hash=password_hash)
        .on_conflict_do_update(
            index_elements=[Credential.user_id],
            set_={"password_hash": password_hash, "updated_at": _now()},
        )
    )


def supersede_pending_token(session: Session, *, user_id: UUID, kind: str) -> UUID | None:
    """Mark any live (used_at IS NULL) token of this kind as superseded.

    Also marks its outbox row as skipped, so the email worker does not send a stale link.
    Returns the superseded token id, or None if there was none.
    """
    row = session.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.user_id == user_id,
            OneTimeToken.kind == kind,
            OneTimeToken.membership_id.is_(None),
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=_now())
        .returning(OneTimeToken.id)
        .execution_options(synchronize_session=False)
    ).first()
    if row is None:
        return None
    old_token_id: UUID = row.id
    session.execute(
        update(EmailOutbox)
        .where(
            EmailOutbox.token_id == old_token_id,
            EmailOutbox.status == "pending",
        )
        .values(status="skipped", updated_at=_now())
        .execution_options(synchronize_session=False)
    )
    return old_token_id


def create_verification_token(session: Session, *, user_id: UUID) -> UUID:
    """Insert a new email_verification token row (hash and expiry set later by the worker).

    Returns the token id; pass it to `enqueue_verification_email`.
    """
    token_id = uuid4()
    session.execute(
        insert(OneTimeToken.__table__).values(
            id=token_id,
            user_id=user_id,
            kind=TokenKind.EMAIL_VERIFICATION,
            membership_id=None,
            token_hash=None,
            expires_at=None,
            used_at=None,
        )
    )
    return token_id


def enqueue_verification_email(session: Session, *, user_id: UUID, token_id: UUID) -> None:
    """Add an email_verification row to the outbox, keyed by token_id."""
    enqueue_email(
        session,
        kind=EmailKind.EMAIL_VERIFICATION,
        event_id=token_id,
        user_id=user_id,
        token_id=token_id,
    )


def enqueue_account_exists_email(session: Session, *, user_id: UUID) -> None:
    """Notify an already-verified account that someone tried to register with their email."""
    enqueue_email(
        session,
        kind=EmailKind.ACCOUNT_EXISTS,
        event_id=uuid4(),
        user_id=user_id,
    )


def find_verification_token(
    session: Session, *, token_hash: bytes
) -> VerificationTokenRow | None:
    """Look up an email_verification token by its hash.

    Returns the row with `expired=True` when already used or past its expiry.
    Returns None when the hash is unknown.
    """
    row = session.execute(
        select(
            OneTimeToken.id,
            OneTimeToken.user_id,
            (
                OneTimeToken.used_at.isnot(None)
                | (OneTimeToken.expires_at < _now())
            ).label("expired"),
        ).where(
            OneTimeToken.token_hash == token_hash,
            OneTimeToken.kind == TokenKind.EMAIL_VERIFICATION,
        )
    ).first()
    if row is None:
        return None
    return VerificationTokenRow(id=row.id, user_id=row.user_id, expired=bool(row.expired))


def consume_token(session: Session, *, token_id: UUID) -> bool:
    """Atomically mark a token used. Returns True only if this call set it (not a race loser)."""
    result = session.execute(
        update(OneTimeToken)
        .where(OneTimeToken.id == token_id, OneTimeToken.used_at.is_(None))
        .values(used_at=_now())
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def mark_user_verified(session: Session, *, user_id: UUID) -> None:
    """Set status=active and email_verified_at on the user row."""
    session.execute(
        update(User)
        .where(User.id == user_id)
        .values(
            status=UserStatus.ACTIVE,
            email_verified_at=_now(),
            updated_at=_now(),
        )
        .execution_options(synchronize_session=False)
    )
