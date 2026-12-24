"""Forgot and reset password (design 4.4, EM-04).

`request` gives the same answer for every address. The link is made by the email worker, so no
token value passes through here on the way out.
"""

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.rate_limit import (
    FORGOT_EMAIL,
    FORGOT_IP,
    FORGOT_IP_KEYLESS,
    RESET_IP,
    RESET_IP_KEYLESS,
    RateLimiter,
)
from app.core.security import hash_password, hash_token
from app.db.audit import record_event
from app.db.identity import is_platform_admin
from app.db.models.identity import TokenKind, UserStatus
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.roles import DbRole
from app.db.session import Database
from app.modules.identity import repository
from app.modules.identity.token_store import TokenStore


def invalid_link() -> AppError:
    return AppError(422, code="invalid_link", message="This link is invalid or has expired")


class PasswordReset:
    def __init__(self, database: Database, limiter: RateLimiter, tokens: TokenStore) -> None:
        self._database = database
        self._limiter = limiter
        self._tokens = tokens

    def request(self, email: str, caller: Caller) -> None:
        """Queue a link for an active account. `email` is already trimmed and lower-cased.

        Nothing is queued for an unknown, invited, disabled, anonymised or Super Admin
        account, and nothing tells the caller which of these it was.
        """
        checks = []
        if caller.limit_ip:  # keyless callers are now metered too, on the peer address
            checks.append((FORGOT_IP if caller.trusted else FORGOT_IP_KEYLESS, caller.limit_ip))
        self._limiter.count([*checks, (FORGOT_EMAIL, email)])

        with self._database.transaction(DbRole.AUTH) as session:
            account = repository.find_account(session, email)
            # The database refuses a token for a Super Admin, so ask before issuing.
            if account is None or is_platform_admin(session, account.id):
                return
            if account.status != UserStatus.ACTIVE:
                return
            token_id = self._tokens.issue_token(
                session, user_id=account.id, kind=TokenKind.PASSWORD_RESET
            )
            enqueue_email(
                session,
                kind=EmailKind.PASSWORD_RESET,
                event_id=token_id,
                user_id=account.id,
                token_id=token_id,
            )

    def reset(self, token: str, password: str, caller: Caller) -> None:
        """Set the password, verify the email and end every session, all or nothing."""
        if caller.limit_ip:
            self._limiter.count(
                [(RESET_IP if caller.trusted else RESET_IP_KEYLESS, caller.limit_ip)]
            )
        try:
            password_hash = hash_password(password)  # outside the transaction: Argon2 is slow
        except UnicodeEncodeError:
            raise AppError(422) from None
        try:
            digest = hash_token(token)
        except UnicodeEncodeError:
            raise invalid_link() from None

        with self._database.transaction(DbRole.AUTH) as session:
            used = self._tokens.consume_token(
                session, token_hash=digest, kind=TokenKind.PASSWORD_RESET
            )
            # Raising rolls back, so a refused link is not marked used.
            if used is None or is_platform_admin(session, used.user_id):
                raise invalid_link()
            status = repository.find_user_status(session, used.user_id)
            if status not in (UserStatus.ACTIVE, UserStatus.INVITED):
                raise invalid_link()
            repository.replace_password(session, used.user_id, password_hash)
            repository.mark_email_verified(session, used.user_id)
            repository.revoke_all_sessions(session, used.user_id)
            record_event(
                session,
                action="auth.password_reset",
                entity_type="user",
                entity_id=used.user_id,
                actor_user_id=used.user_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
