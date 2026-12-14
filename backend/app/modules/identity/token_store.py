"""What this package needs from one-time token storage (Sprint 3 contract, `app.db.tokens`).

The module `app.db.tokens` satisfies it as it is. All calls run in a `salon_auth`
transaction of the caller.
"""

from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models.identity import TokenKind


class ConsumedToken(Protocol):
    user_id: UUID
    membership_id: UUID | None


class TokenStore(Protocol):
    def issue_token(
        self,
        session: Session,
        *,
        user_id: UUID,
        kind: TokenKind,
        membership_id: UUID | None = None,
    ) -> UUID:
        """Locks the account, replaces the unused token and returns the new token's id."""

    def consume_token(
        self, session: Session, *, token_hash: bytes, kind: TokenKind
    ) -> ConsumedToken | None:
        """Marks a live token used. None if unknown, expired, used or of another kind."""

    def accept_invitation(
        self, session: Session, *, token_hash: bytes
    ) -> tuple[UUID, UUID] | None:
        """Consumes an invitation and activates its membership: (user_id, membership_id).

        None, with the link left unused, if it cannot be accepted. SQLSTATE 23P01 if the
        person is already active at another business.
        """
