"""SQL for anonymising a person, as `salon_auth` (migration 0013 and the 0002 grants).

The anonymised row is the one shape `users_anonymised` and the 0013 policy accept: a fixed
name, no email, no phone, no verification time.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app.db.models.identity import Credential, OneTimeToken, User, UserStatus
from app.db.models.salon import Membership, MembershipStatus

PLACEHOLDER_NAME = "Deleted account"


def password_hash(session: Session, user_id: UUID) -> str | None:
    """As `salon_auth`, which sign-in already uses to read it."""
    return session.execute(
        select(Credential.password_hash).where(Credential.user_id == user_id)
    ).scalar_one_or_none()


def has_active_membership(session: Session, user_id: UUID) -> bool:
    """As `salon_auth`: it sees active memberships, which are the ones that matter here."""
    return (
        session.execute(
            select(Membership.id).where(
                Membership.user_id == user_id, Membership.status == MembershipStatus.ACTIVE
            )
        ).first()
        is not None
    )


def anonymise_user(session: Session, user_id: UUID) -> bool:
    """False when the account was already anonymised or does not exist."""
    result = session.execute(
        update(User)
        .where(User.id == user_id, User.status != UserStatus.ANONYMISED)
        .values(
            name=PLACEHOLDER_NAME,
            email=None,
            phone="",
            status=UserStatus.ANONYMISED,
            email_verified_at=None,
            anonymised_at=func.now(),
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def delete_credentials(session: Session, user_id: UUID) -> None:
    session.execute(delete(Credential).where(Credential.user_id == user_id))


def delete_one_time_tokens(session: Session, user_id: UUID) -> None:
    """Links still in an inbox stop working; their queued emails go with them (foreign key)."""
    session.execute(delete(OneTimeToken).where(OneTimeToken.user_id == user_id))


@dataclass(frozen=True)
class Cancelled:
    appointment_id: UUID
    customer_id: UUID
    starts_at: datetime
    ends_at: datetime
    total: Decimal


_COLUMNS = "out_appointment_id, out_customer_id, out_starts_at, out_ends_at, out_total"


def _cancelled(session: Session, function: str) -> list[Cancelled]:
    # `function` is one of the two constants below, never caller input.
    rows = session.execute(text(f"SELECT {_COLUMNS} FROM {function}()")).all()
    return [Cancelled(*row) for row in rows]


def close_own_salon(session: Session) -> list[Cancelled]:
    """The owner's salon is suspended and emptied (migration 0014); returns what was cancelled."""
    return _cancelled(session, "salon.close_own_salon")


def leave_as_stylist(session: Session) -> list[Cancelled]:
    """The stylist's record and bookings end (migration 0014); returns what was cancelled."""
    return _cancelled(session, "salon.leave_as_stylist")
