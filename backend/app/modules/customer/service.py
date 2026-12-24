"""Customer registration, email verification and profile (design 7.2 and 8).

Registration always returns {accepted: true}:
- New account: creates user, credential and a pending verification token.
- Known unverified account: replaces the password and re-issues the token.
- Known verified active account: queues an account_exists notification; account unchanged.
- Disabled account: does nothing quietly.

Verify: consumes the token, marks the account active.
Resend: always {accepted: true}; re-issues a token for unverified accounts only.
Profile: own row only. D-018 rule 10 forbids changing the email; a differing value is 422.

The token hash and link are set by the email worker, not here.
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.rate_limit import (
    GLOBAL_KEY,
    REGISTRATION_ALL,
    REGISTRATION_EMAIL,
    REGISTRATION_IP,
    REGISTRATION_IP_KEYLESS,
    RESEND_EMAIL,
    RESEND_IP,
    RESEND_IP_KEYLESS,
    VERIFY_IP,
    VERIFY_IP_KEYLESS,
    RateLimiter,
)
from app.core.security import hash_password, hash_token
from app.db.models.identity import UserStatus
from app.db.roles import DbRole
from app.db.session import Database, Scope, advisory_lock_text
from app.modules.customer import repository as repo
from app.modules.customer.schemas import Profile
from app.modules.identity.principal import Principal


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

    # Registration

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

        Rate-limited by IP, by email and overall. Always succeeds (never reveals account
        existence).
        """
        ip = caller.limit_ip or "unknown"
        registration_ip = REGISTRATION_IP if caller.trusted else REGISTRATION_IP_KEYLESS
        self._limiter.count(
            [(registration_ip, ip), (REGISTRATION_EMAIL, email), (REGISTRATION_ALL, GLOBAL_KEY)]
        )

        password_hash = hash_password(password)

        def work(session: Session) -> None:
            # Serialise concurrent registrations for the same email to prevent double-create.
            advisory_lock_text(session, "register", email)

            user = repo.find_user_for_registration(session, email)

            if user is None:
                user_id = repo.create_user(session, email=email, name=name, phone=phone)
                repo.upsert_credential(session, user_id=user_id, password_hash=password_hash)
                token_id = repo.issue_verification_token(session, user_id=user_id)
                repo.enqueue_verification_email(session, user_id=user_id, token_id=token_id)
                return

            if user.status == UserStatus.DISABLED:
                return

            if user.status == UserStatus.ACTIVE and user.verified:
                repo.enqueue_account_exists_email(session, user_id=user.id)
                return

            # Invited or active-but-unverified: replace password and re-issue the token.
            repo.upsert_credential(session, user_id=user.id, password_hash=password_hash)
            token_id = repo.issue_verification_token(session, user_id=user.id)
            repo.enqueue_verification_email(session, user_id=user.id, token_id=token_id)

        self._database.run(work, DbRole.AUTH)

    def verify_email(self, *, token: str, caller: Caller) -> None:
        """Consume an email verification token and mark the account active.

        Raises 422 when the token is unknown, already used or expired.
        Rate-limited by IP to prevent brute-force scanning.
        """
        ip = caller.limit_ip or "unknown"
        self._limiter.count([(VERIFY_IP if caller.trusted else VERIFY_IP_KEYLESS, ip)])

        token_hash = hash_token(token)

        def work(session: Session) -> None:
            user_id = repo.consume_verification_token(session, token_hash=token_hash)
            if user_id is None:
                raise AppError(422, code="invalid_link", message="Invalid or expired token")
            repo.mark_user_verified(session, user_id=user_id)

        self._database.run(work, DbRole.AUTH)

    def resend_verification(self, *, email: str, caller: Caller) -> None:
        """Re-queue a verification email for an unverified account.

        Always returns without error; unknown or already-verified emails are silently ignored.
        Rate-limited by email (3/hr) and per IP (10/hr for the web, 60/hr keyless).
        """
        ip = caller.limit_ip or "unknown"
        self._limiter.count(
            [(RESEND_EMAIL, email), (RESEND_IP if caller.trusted else RESEND_IP_KEYLESS, ip)]
        )

        def work(session: Session) -> None:
            advisory_lock_text(session, "register", email)
            user = repo.find_user_for_registration(session, email)
            if user is None or user.status == UserStatus.DISABLED:
                return
            if user.status == UserStatus.ACTIVE and user.verified:
                return
            token_id = repo.issue_verification_token(session, user_id=user.id)
            repo.enqueue_verification_email(session, user_id=user.id, token_id=token_id)

        self._database.run(work, DbRole.AUTH)

    # Profile

    def get_profile(self, principal: Principal) -> Profile:
        """The caller's own name, email and phone."""

        def work(session: Session) -> Profile:
            row = repo.find_profile(session, user_id=principal.user_id)
            assert row is not None, "a signed-in caller always has a user row"
            return Profile(name=row.name, email=row.email, phone=row.phone)

        return self._database.run(work, DbRole.CUSTOMER, Scope(user_id=principal.user_id))

    def update_profile(self, principal: Principal, *, name: str, email: str, phone: str) -> Profile:
        """Update name and phone. D-018 rule 10: a differing email is refused with 422.

        The email is never written: the grant to `salon_customer` has no `email` column, so
        this check happens before the database is touched at all.
        """

        def work(session: Session) -> Profile:
            current = repo.find_profile(session, user_id=principal.user_id)
            assert current is not None, "a signed-in caller always has a user row"
            if email != current.email:
                raise AppError(422, message="The email address cannot be changed")
            row = repo.update_profile(session, user_id=principal.user_id, name=name, phone=phone)
            return Profile(name=row.name, email=row.email, phone=row.phone)

        return self._database.run(work, DbRole.CUSTOMER, Scope(user_id=principal.user_id))
