"""Invitations: the account, the email and acceptance (design 4.4, EM-05).

`Invitations` is used by salon onboarding and by the owner's Stylists screen, inside a
`salon_auth` transaction of the caller. `InvitationAcceptance` is the public route.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.rate_limit import ACCEPT_IP, ACCEPT_IP_KEYLESS, RateLimiter
from app.core.security import hash_password, hash_token
from app.db.audit import record_event
from app.db.identity import is_platform_admin
from app.db.models.identity import TokenKind
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.roles import DbRole
from app.db.session import Database, advisory_lock
from app.db.tokens import ACCOUNT_LOCK
from app.modules.identity import repository
from app.modules.identity.password_reset import invalid_link
from app.modules.identity.token_store import TokenStore


class Invitations:
    def __init__(self, tokens: TokenStore) -> None:
        self._tokens = tokens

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
        # The database refuses a token for a Super Admin, so ask before issuing.
        if is_platform_admin(session, user_id):
            raise AppError(422, message="This email address cannot be invited")
        token_id = self._tokens.issue_token(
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

    def withdraw(self, session: Session, *, user_id: UUID, membership_id: UUID) -> None:
        """The link stops working and an email not yet sent is dropped."""
        # The order of the email worker and `issue_token`: the account first.
        advisory_lock(session, ACCOUNT_LOCK, user_id)
        repository.delete_unused_invitations(session, membership_id)


class InvitationAcceptance:
    def __init__(self, database: Database, limiter: RateLimiter, tokens: TokenStore) -> None:
        self._database = database
        self._limiter = limiter
        self._tokens = tokens

    def accept(self, token: str, password: str, caller: Caller) -> None:
        """Activate the membership, set the password, verify the email and end every
        session, all or nothing. A refused link stays unused.
        """
        if caller.limit_ip:
            self._limiter.count(
                [(ACCEPT_IP if caller.trusted else ACCEPT_IP_KEYLESS, caller.limit_ip)]
            )
        try:
            password_hash = hash_password(password)  # outside the transaction: Argon2 is slow
        except UnicodeEncodeError:
            raise AppError(422) from None
        try:
            digest = hash_token(token)
        except UnicodeEncodeError:
            raise invalid_link() from None

        # SQLSTATE 23P01 (active at another business) rolls back and is answered 409.
        with self._database.transaction(DbRole.AUTH) as session:
            accepted = self._tokens.accept_invitation(session, token_hash=digest)
            if accepted is None:
                raise invalid_link()
            user_id, membership_id = accepted
            if is_platform_admin(session, user_id):
                raise invalid_link()  # raising rolls the acceptance back
            repository.replace_password(session, user_id, password_hash)
            repository.mark_email_verified(session, user_id)
            repository.activate_account(session, user_id)
            repository.revoke_all_sessions(session, user_id)
            record_event(
                session,
                action="auth.invitation_accepted",
                entity_type="membership",
                entity_id=membership_id,
                tenant_id=repository.membership_tenant(session, membership_id),
                actor_user_id=user_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
