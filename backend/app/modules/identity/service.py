"""Sign-in, session lookup and sign-out (design 4).

Password checks run outside any transaction, so no connection is held while Argon2 works.
Every refusal at sign-in is the same 401.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.caller import BffApp, Caller
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.rate_limit import (
    ADMIN_LOGIN_ACCOUNT,
    LOGIN_ACCOUNT,
    LOGIN_ACCOUNT_AND_IP,
    LOGIN_IP,
    RateLimiter,
)
from app.core.secretbox import SecretBox
from app.core.security import (
    BRANCH_PASSWORD_MIN_LENGTH,
    PASSWORD_MIN_LENGTH,
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    verify_password,
)
from app.db.audit import record_event
from app.db.identity import is_platform_admin
from app.db.roles import DbRole
from app.db.session import Database, advisory_lock, switch_role
from app.modules.identity import repository
from app.modules.identity.memberships import STAFF_ROLES, Membership, MembershipDirectory
from app.modules.identity.principal import Principal
from app.modules.identity.totp import matching_step, new_secret

SESSION_SECONDS = 3600  # absolute, matching the frontend's cookie
APP_SESSIONS_PER_ACCOUNT = 5
ADMIN_SESSIONS_PER_ACCOUNT = 1
_APP, _ADMIN = "app", "admin"
_DUMMY_TOTP_SECRET = new_secret()


def unauthorized() -> AppError:
    return AppError(401, headers={"WWW-Authenticate": "Bearer"})


@dataclass(frozen=True)
class AdminAccess:
    """What Super Admin sign-in and admin sessions need."""

    database: Database
    secrets: SecretBox
    idle_seconds: int
    require_admin_key: bool  # the admin app's key (design 4.3); always on in production


class IdentityService:
    def __init__(
        self,
        database: Database,
        limiter: RateLimiter,
        memberships: MembershipDirectory,
        admin: AdminAccess | None,
        clock: Callable[[], float],
    ) -> None:
        self._database = database
        self._limiter = limiter
        self._memberships = memberships
        self._admin = admin
        self._clock = clock

    # Sign-in

    def sign_in(
        self, *, email: str, password: str, role: Role, otp: str | None, caller: Caller
    ) -> str:
        """Returns the new session token. `email` is already trimmed and lower-cased."""
        is_admin = role is Role.SUPER_ADMIN
        # Before any counting, so that outsiders cannot use up the Super Admin's limit.
        admin = self._admin_access(caller) if is_admin else None

        checks = []
        if caller.client_ip:  # without a trusted address all callers would share one counter
            checks.append((LOGIN_ACCOUNT_AND_IP, f"{email}\0{caller.client_ip}"))
            checks.append((LOGIN_IP, caller.client_ip))
        checks.append((ADMIN_LOGIN_ACCOUNT if is_admin else LOGIN_ACCOUNT, email))
        attempt = self._limiter.count(checks)  # before the password is checked

        token = new_token()
        if admin:
            signed_in = self._sign_in_admin(admin, email, password, otp, token, caller)
        else:
            signed_in = self._sign_in_app(email, password, role, token, caller)
        if not signed_in:
            raise unauthorized()
        self._limiter.give_back(attempt)
        return token

    def admin(self, caller: Caller) -> AdminAccess:
        """The Super Admin database and secrets, refused for any caller but the admin app."""
        return self._admin_access(caller)

    def now(self) -> float:
        return self._clock()

    def _admin_access(self, caller: Caller) -> AdminAccess:
        if self._admin is None:
            raise AppError(503)
        if self._admin.require_admin_key and caller.app is not BffApp.ADMIN:
            raise unauthorized()
        return self._admin

    def _sign_in_app(
        self, email: str, password: str, role: Role, token: str, caller: Caller
    ) -> bool:
        with self._database.transaction(DbRole.AUTH) as session:
            find = (
                repository.find_branch_account
                if role is Role.BRANCH
                else repository.find_account
            )
            account = find(session, email)
            admin_account = account is not None and is_platform_admin(session, account.id)
        password_ok = verify_password(password, account.password_hash if account else None)
        allowed = bool(password_ok and account and account.usable and not admin_account)

        with self._database.transaction(DbRole.AUTH) as session:
            membership = None
            if allowed and role in STAFF_ROLES:
                membership = self._membership(session, account.id, role)
                allowed = membership is not None
            if not allowed:
                self._audit_failure(session, account, role, caller)
                return False
            advisory_lock(session, "sessions", account.id)
            session_id = repository.add_session(
                session,
                token_hash=hash_token(token),
                user_id=account.id,
                role=role,
                audience=_APP,
                lifetime_seconds=SESSION_SECONDS,
                membership_id=membership.membership_id if membership else None,
                tenant_id=membership.tenant_id if membership else None,
            )
            repository.revoke_older_sessions(
                session, account.id, new=session_id, keep=APP_SESSIONS_PER_ACCOUNT
            )
            if password_needs_rehash(account.password_hash):
                shortest = (
                    BRANCH_PASSWORD_MIN_LENGTH if role is Role.BRANCH else PASSWORD_MIN_LENGTH
                )
                repository.set_password_hash(
                    session, account.id, hash_password(password, min_length=shortest)
                )
            self._audit(session, "auth.sign_in", account.id, role, caller)
        return True

    def _sign_in_admin(
        self,
        admin: AdminAccess,
        email: str,
        password: str,
        otp: str | None,
        token: str,
        caller: Caller,
    ) -> bool:
        listed, encrypted = False, None
        with admin.database.transaction(DbRole.AUTH) as session:
            account = repository.find_account(session, email)
            if account:
                switch_role(session, DbRole.PLATFORM)
                listed = repository.is_listed_admin(session, account.id)
                encrypted = repository.find_totp_secret(session, account.id)
        password_ok = verify_password(password, account.password_hash if account else None)
        secret = (
            admin.secrets.decrypt(encrypted, owner=str(account.id))
            if encrypted
            else _DUMMY_TOTP_SECRET
        )
        step = matching_step(secret, otp, self._clock())

        verified = password_ok and account and account.usable and listed and encrypted
        if verified and step is not None:
            # The password hash is never rewritten here: `salon_auth` may not change it.
            with admin.database.transaction(DbRole.PLATFORM) as session:
                advisory_lock(session, "sessions", account.id)
                if repository.claim_totp_step(session, account.id, step):
                    session_id = repository.add_session(
                        session,
                        token_hash=hash_token(token),
                        user_id=account.id,
                        role=Role.SUPER_ADMIN,
                        audience=_ADMIN,
                        lifetime_seconds=SESSION_SECONDS,
                        mfa_verified=True,
                    )
                    repository.revoke_older_sessions(
                        session, account.id, new=session_id, keep=ADMIN_SESSIONS_PER_ACCOUNT
                    )
                    self._audit(session, "auth.sign_in", account.id, Role.SUPER_ADMIN, caller)
                    return True
        with admin.database.transaction(DbRole.AUTH) as session:
            self._audit_failure(session, account, Role.SUPER_ADMIN, caller)
        return False

    # Every request

    def authenticate(self, token: str, caller: Caller) -> Principal:
        """Account, membership and tenant are read now, so deactivation acts at once."""
        membership = None
        with self._database.transaction(DbRole.AUTH) as session:
            stored = repository.find_session(session, hash_token(token))
            if stored is None or stored.user_status != "active":
                raise unauthorized()
            role = Role(stored.role)
            if stored.audience == _APP:
                if stored.platform_admin:
                    raise unauthorized()
                if role in STAFF_ROLES:
                    membership = self._membership(
                        session, stored.user_id, role, stored.membership_id
                    )
                    if membership is None or membership.tenant_id != stored.tenant_id:
                        raise unauthorized()

        if stored.audience == _ADMIN:
            admin = self._admin_access(caller)
            with admin.database.transaction(DbRole.PLATFORM) as session:
                if not (
                    repository.is_listed_admin(session, stored.user_id)
                    and repository.touch_admin_session(session, stored.id, admin.idle_seconds)
                ):
                    raise unauthorized()

        return Principal(
            user_id=stored.user_id,
            role=role,
            tenant_id=stored.tenant_id,
            mfa_verified=stored.mfa_verified,
            membership_id=stored.membership_id,
            stylist_id=membership.stylist_id if membership else None,
            branch_id=membership.branch_id if membership else None,
            display_name=stored.name,
            must_change_password=stored.must_change,
        )

    # Sign-out

    def sign_out(self, token: str, caller: Caller) -> None:
        """Revoke the token. Unknown and already revoked tokens are not an error."""
        with self._database.transaction(DbRole.AUTH) as session:
            ended = repository.revoke_session(session, hash_token(token))
            if ended:
                user_id, role = ended
                self._audit(session, "auth.sign_out", user_id, Role(role), caller)

    # Helpers

    def _membership(
        self, session: Session, user_id: UUID, role: Role, membership_id: UUID | None = None
    ) -> Membership | None:
        found = self._memberships.find_active(session, user_id, role, membership_id)
        if found and role is Role.STYLIST and found.stylist_id is None:
            return None  # a stylist without a stylist record has no scope
        return found

    def _audit(
        self, session: Session, action: str, user_id: UUID, role: Role, caller: Caller
    ) -> None:
        record_event(
            session,
            action=action,
            entity_type="user",
            entity_id=user_id,
            actor_user_id=user_id,
            actor_role=role,
            request_id=caller.request_id,
            source_ip=caller.source_ip,
        )

    def _audit_failure(
        self,
        session: Session,
        account: repository.Account | None,
        role: Role,
        caller: Caller,
    ) -> None:
        # No actor: nobody proved who they are. No email address in audit rows.
        record_event(
            session,
            action="auth.sign_in_failed",
            entity_type="user",
            entity_id=account.id if account else None,
            actor_role=role,
            request_id=caller.request_id,
            source_ip=caller.source_ip,
        )
