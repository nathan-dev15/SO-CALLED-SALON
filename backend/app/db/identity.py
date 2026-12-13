"""Questions about accounts that the calling role may not answer by reading tables."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def is_platform_admin(session: Session, user_id: UUID) -> bool:
    """Whether the account is a Super Admin. Callable as `salon_auth` only.

    App sign-in refuses such an account. Admin sign-in uses the admin pool.
    """
    return session.execute(
        text("SELECT identity.is_platform_admin(:user_id)"), {"user_id": user_id}
    ).scalar_one()
