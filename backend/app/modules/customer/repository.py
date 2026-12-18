"""SQL for customer registration, verification and profile. All writes run as `salon_auth`,

except the profile update, which runs as `salon_customer` (grants restrict it to the
`name` and `phone` columns; row security restricts it to the caller's own row).

Token issuing and consuming reuse `app.db.tokens`: it already replaces an unused token (and,
through `ON DELETE CASCADE`, its outbox row) without needing an `UPDATE` grant on
`messaging.email_outbox`, which only the email worker holds.

`identity.users` and `identity.credentials` carry a `set_updated_at` trigger, so `updated_at`
is never in a `SET` clause here: the grants to `salon_auth` and `salon_customer` do not cover
that column, and the trigger maintains it regardless.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models.identity import Credential, TokenKind, User, UserStatus
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.tokens import consume_token as _consume_token
from app.db.tokens import issue_token

_now = func.clock_timestamp


@dataclass(frozen=True)
class RegistrationUser:
    id: UUID
    status: str
    verified: bool


@dataclass(frozen=True)
class ProfileRow:
    name: str
    email: str
    phone: str


def find_user_for_registration(session: Session, email: str) -> RegistrationUser | None:
    """Find a user by email (case-insensitive). Returns minimal info for registration logic."""
    row = session.execute(
        select(User.id, User.status, User.email_verified_at).where(
            func.lower(User.email) == email
        )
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
            set_={"password_hash": password_hash},
        )
    )


def issue_verification_token(session: Session, *, user_id: UUID) -> UUID:
    """Replace any live `email_verification` token (and its outbox row). Returns the new id."""
    return issue_token(session, user_id=user_id, kind=TokenKind.EMAIL_VERIFICATION)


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
    enqueue_email(session, kind=EmailKind.ACCOUNT_EXISTS, event_id=uuid4(), user_id=user_id)


def consume_verification_token(session: Session, *, token_hash: bytes) -> UUID | None:
    """Consume a live `email_verification` token. Returns its `user_id`, or None.

    None covers unknown, expired, already used and raced tokens alike (`app.db.tokens`
    does not distinguish them, and neither does the 422 this causes).
    """
    row = _consume_token(session, token_hash=token_hash, kind=TokenKind.EMAIL_VERIFICATION)
    return None if row is None else row.user_id


def mark_user_verified(session: Session, *, user_id: UUID) -> None:
    """Set status=active and email_verified_at on the user row."""
    session.execute(
        update(User)
        .where(User.id == user_id)
        .values(status=UserStatus.ACTIVE, email_verified_at=_now())
        .execution_options(synchronize_session=False)
    )


def find_profile(session: Session, *, user_id: UUID) -> ProfileRow | None:
    """The caller's own row (row security restricts this to `app.current_user_id()`)."""
    row = session.execute(
        select(User.name, User.email, User.phone).where(User.id == user_id)
    ).first()
    if row is None:
        return None
    return ProfileRow(name=row.name, email=row.email or "", phone=row.phone)


def update_profile(session: Session, *, user_id: UUID, name: str, phone: str) -> ProfileRow:
    """Update `name` and `phone` only: the grant to `salon_customer` has no other column.

    Never pass `email` here; D-018 rule 10 forbids a customer from changing it.
    """
    row = session.execute(
        update(User)
        .where(User.id == user_id)
        .values(name=name, phone=phone)
        .returning(User.name, User.email, User.phone)
        .execution_options(synchronize_session=False)
    ).first()
    assert row is not None, "the caller's own row always exists"
    return ProfileRow(name=row.name, email=row.email or "", phone=row.phone)
