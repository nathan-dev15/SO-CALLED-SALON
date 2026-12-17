"""Customer registration (design 7.2 and 8).

A registration always returns {accepted: true}:
- New account: creates user, credential and a pending verification token.
- Known unverified account: replaces the password, supersedes the old token and queues a fresh one.
- Known verified active account: queues an account_exists notification; account unchanged.
- Disabled account: does nothing quietly.

The token hash and link are set by the email worker, not here.
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.caller import Caller
from app.core.rate_limit import REGISTRATION_IP, RateLimiter
from app.core.security import hash_password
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
