"""What this package needs from one-time token storage (Sprint 3 contract, `app.db.tokens`).

The module `app.db.tokens` satisfies it as it is. Both calls run in a `salon_auth`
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
