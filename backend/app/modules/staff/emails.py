"""The email address the owner sees for each stylist.

Migration 0005 hides an account until its invitation is accepted and adds
`salon.memberships.invited_email` for what the owner typed. Reading and writing that column is
the replacement for `AccountEmails`; nothing else changes.
"""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.staff import repository


class StaffEmails(Protocol):
    """Both calls run in the owner's transaction."""

    def record(self, session: Session, membership_id: UUID, email: str) -> None: ...

    def find(self, session: Session, membership_ids: Sequence[UUID]) -> dict[UUID, str]: ...


class AccountEmails:
    """Reads the account, which the schema up to 0004 lets an owner see."""

    def record(self, session: Session, membership_id: UUID, email: str) -> None:
        """The account already holds it."""

    def find(self, session: Session, membership_ids: Sequence[UUID]) -> dict[UUID, str]:
        return repository.account_emails(session, membership_ids)
