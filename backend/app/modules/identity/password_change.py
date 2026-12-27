"""A signed-in account replaces its password, which ends a temporary one."""

from uuid import UUID

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.rate_limit import PASSWORD_CHANGE, RateLimiter
from app.core.security import hash_password, verify_password
from app.db.audit import record_event
from app.db.roles import DbRole
from app.db.session import Database
from app.modules.identity import repository


class PasswordChange:
    def __init__(self, database: Database, limiter: RateLimiter) -> None:
        self._database = database
        self._limiter = limiter

    def change(self, user_id: UUID, current: str, new: str, caller: Caller) -> None:
        """Every session ends, this one too, so the next sign-in uses the new password.

        A wrong current password is a 422, not a 401: the session itself is good.
        """
        self._limiter.count([(PASSWORD_CHANGE, str(user_id))])
        if new == current:
            raise AppError(422, code="same_password", message="Choose a new password.")
        with self._database.transaction(DbRole.AUTH) as session:
            stored = repository.find_password_hash(session, user_id)
        wrong = AppError(
            422, code="wrong_credentials", message="The current password is not correct."
        )
        try:
            if not verify_password(current, stored):  # outside the transaction: Argon2 is slow
                raise wrong
            password_hash = hash_password(new)
        except UnicodeEncodeError:
            raise AppError(422) from None

        with self._database.transaction(DbRole.AUTH) as session:
            repository.replace_password(session, user_id, password_hash)
            repository.revoke_all_sessions(session, user_id)
            record_event(
                session,
                action="auth.password_changed",
                entity_type="user",
                entity_id=user_id,
                actor_user_id=user_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
