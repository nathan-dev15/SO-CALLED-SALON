"""Customer registration and email verification (design 7.2 and 8).

Registration always returns {accepted: true}:
- New account: creates user, credential and a pending verification token.
- Known unverified account: replaces the password, supersedes the old token and queues a fresh one.
- Known verified active account: queues an account_exists notification; account unchanged.
- Disabled account: does nothing quietly.

Verify: consumes the token, marks the account active.
Resend: always {accepted: true}; re-queues a token for unverified accounts only.

The token hash and link are set by the email worker, not here.
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.rate_limit import REGISTRATION_IP, RESEND_EMAIL, RESEND_IP, VERIFY_IP, RateLimiter
from app.core.security import hash_password, hash_token
from app.db.models.identity import UserStatus
from app.db.roles import DbRole
from app.db.session import Database, advisory_lock_text
from app.modules.customer import repository as repo


class CustomerService:
    def __init__(
        self,
        database: Database,
        limiter: RateLimiter,
        clock: Callable[[], float],
    ) -> None:
        self._database = database
        self._limiter = limiter
        self._clock = clock

    def register(
        self,
        *,
        email: str,
        name: str,
        phone: str,
        password: str,
        caller: Caller,
    ) -> None:
        """Register a new customer or re-trigger verification for an unverified one.

        Rate-limited by IP. Always succeeds (never reveals account existence).
        """
        ip = caller.source_ip or "unknown"
        self._limiter.count([(REGISTRATION_IP, ip)])

        password_hash = hash_password(password)

        def work(session: Session) -> None:
            # Serialise concurrent registrations for the same email to prevent double-create.
            advisory_lock_text(session, "register", email)

            user = repo.find_user_for_registration(session, email)

            if user is None:
                user_id = repo.create_user(session, email=email, name=name, phone=phone)
                repo.upsert_credential(session, user_id=user_id, password_hash=password_hash)
                token_id = repo.create_verification_token(session, user_id=user_id)
                repo.enqueue_verification_email(session, user_id=user_id, token_id=token_id)
                return

            if user.status == UserStatus.DISABLED:
                return

            if user.status == UserStatus.ACTIVE and user.verified:
                repo.enqueue_account_exists_email(session, user_id=user.id)
                return

            # Invited or active-but-unverified: replace password and re-issue the token.
            repo.upsert_credential(session, user_id=user.id, password_hash=password_hash)
            repo.supersede_pending_token(session, user_id=user.id, kind="email_verification")
            token_id = repo.create_verification_token(session, user_id=user.id)
            repo.enqueue_verification_email(session, user_id=user.id, token_id=token_id)

        self._database.run(work, DbRole.AUTH)

    def verify_email(self, *, token: str, caller: Caller) -> None:
        """Consume an email verification token and mark the account active.

        Raises 422 when the token is unknown, already used or expired.
        Rate-limited by IP to prevent brute-force scanning.
        """
        ip = caller.source_ip or "unknown"
        self._limiter.count([(VERIFY_IP, ip)])

        token_hash = hash_token(token)

        def work(session: Session) -> None:
            row = repo.find_verification_token(session, token_hash=token_hash)
            if row is None or row.expired:
                raise AppError(422, message="invalid or expired token")
            if not repo.consume_token(session, token_id=row.id):
                # Another concurrent request consumed it first.
                raise AppError(422, message="invalid or expired token")
            repo.mark_user_verified(session, user_id=row.user_id)

        self._database.run(work, DbRole.AUTH)

    def resend_verification(self, *, email: str, caller: Caller) -> None:
        """Re-queue a verification email for an unverified account.

        Always returns without error; unknown or already-verified emails are silently ignored.
        Rate-limited by email (3/hr) and IP (10/hr).
        """
        ip = caller.source_ip or "unknown"
        self._limiter.count([(RESEND_EMAIL, email), (RESEND_IP, ip)])

        def work(session: Session) -> None:
            advisory_lock_text(session, "register", email)
            user = repo.find_user_for_registration(session, email)
            if user is None or user.status == UserStatus.DISABLED:
                return
            if user.status == UserStatus.ACTIVE and user.verified:
                return
            repo.supersede_pending_token(session, user_id=user.id, kind="email_verification")
            token_id = repo.create_verification_token(session, user_id=user.id)
            repo.enqueue_verification_email(session, user_id=user.id, token_id=token_id)

        self._database.run(work, DbRole.AUTH)
