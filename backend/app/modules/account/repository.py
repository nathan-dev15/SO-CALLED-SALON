"""SQL for anonymising a person, as `salon_auth` (migration 0013 and the 0002 grants).

The anonymised row is the one shape `users_anonymised` and the 0013 policy accept: a fixed
name, no email, no phone, no verification time.
"""

from uuid import UUID

from sqlalchemy import delete, func, update
from sqlalchemy.orm import Session

from app.db.models.identity import Credential, OneTimeToken, User, UserStatus

PLACEHOLDER_NAME = "Deleted account"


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
