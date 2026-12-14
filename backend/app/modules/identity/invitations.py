"""Accounts for invited people and the invitation email (design 4.4).

Used by salon onboarding and by the owner's Stylists screen. Accepting and resending are
EM-05. All calls run in a `salon_auth` transaction of the caller.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.identity import is_platform_admin
from app.db.models.identity import TokenKind
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.modules.identity import repository
from app.modules.identity.token_store import TokenStore


class Invitations:
    def __init__(self, tokens: TokenStore | None) -> None:
        self._tokens = tokens

    def require_available(self) -> TokenStore:
        """503 until token storage is wired, so that nobody is added without a link."""
        if self._tokens is None:
            raise AppError(503)
        return self._tokens

    def account_for(self, session: Session, *, email: str, name: str) -> UUID | None:
        """The account with that email, created if there is none. An existing account keeps
        its name. None for a Super Admin account, which can never join a business.
        """
        account = repository.find_account(session, email)
        if account is None:
            return repository.add_invited_account(session, email=email, name=name)
        return None if is_platform_admin(session, account.id) else account.id

    def send(
        self, session: Session, *, user_id: UUID, membership_id: UUID, tenant_id: UUID
    ) -> None:
        """Queue a new link; an earlier unused one stops working."""
        token_id = self.require_available().issue_token(
            session, user_id=user_id, kind=TokenKind.INVITATION, membership_id=membership_id
        )
        enqueue_email(
            session,
            kind=EmailKind.INVITATION,
            event_id=token_id,
            user_id=user_id,
            tenant_id=tenant_id,
            token_id=token_id,
        )
