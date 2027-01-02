"""SQL for identity. The caller opens the transaction with the role each function names."""

from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.orm import Session

from app.db.models.identity import (
    Credential,
    MfaFactor,
    OneTimeToken,
    PlatformAdmin,
    TokenKind,
    User,
    UserStatus,
)
from app.db.models.identity import Session as SessionRow
from app.db.models.salon import Membership, Tenant

_now = func.clock_timestamp


@dataclass(frozen=True)
class Account:
    id: UUID
    status: str
    verified: bool
    password_hash: str | None
    expired: bool = False  # a temporary password past its time

    @property
    def usable(self) -> bool:
        return self.status == UserStatus.ACTIVE and self.verified and not self.expired


@dataclass(frozen=True)
class StoredSession:
    id: UUID
    user_id: UUID
    role: str
    audience: str
    membership_id: UUID | None
    tenant_id: UUID | None
    mfa_verified: bool
    name: str
    user_status: str
    platform_admin: bool
    must_change: bool = False


def _email_is(email: str):
    return func.lower(User.email) == email


def find_account(session: Session, email: str) -> Account | None:
    """As `salon_auth`: the only role that reads password hashes for sign-in."""
    return _account(session, _email_is(email))


def find_branch_account(session: Session, login_id: str) -> Account | None:
    """As `salon_auth`. A branch account has no email, so none is verified."""
    found = _account(session, func.lower(User.login_id) == login_id)
    return found and replace(found, verified=True)


def _account(session: Session, matches) -> Account | None:
    row = session.execute(
        select(
            User.id,
            User.status,
            User.email_verified_at,
            Credential.password_hash,
            (Credential.temporary_expires_at <= _now()).label("expired"),
        )
        .outerjoin(Credential, Credential.user_id == User.id)
        .where(matches)
    ).first()
    if row is None:
        return None
    return Account(
        row.id,
        row.status,
        row.email_verified_at is not None,
        row.password_hash,
        bool(row.expired),
    )


def set_password_hash(session: Session, user_id: UUID, password_hash: str) -> None:
    session.execute(
        update(Credential)
        .where(Credential.user_id == user_id)
        .values(password_hash=password_hash)
    )


def find_session(session: Session, token_hash: bytes) -> StoredSession | None:
    """As `salon_auth`. Revoked and expired sessions are not found."""
    row = session.execute(
        select(
            SessionRow.id,
            SessionRow.user_id,
            SessionRow.role,
            SessionRow.audience,
            SessionRow.membership_id,
            SessionRow.tenant_id,
            SessionRow.mfa_verified,
            User.name,
            User.status.label("user_status"),
            func.identity.is_platform_admin(SessionRow.user_id).label("platform_admin"),
            func.coalesce(Credential.must_change, False).label("must_change"),
        )
        .join(User, User.id == SessionRow.user_id)
        .outerjoin(Credential, Credential.user_id == SessionRow.user_id)
        .where(
            SessionRow.token_hash == token_hash,
            SessionRow.revoked_at.is_(None),
            SessionRow.expires_at > _now(),
        )
    ).first()
    return None if row is None else StoredSession(**row._mapping)


def add_session(
    session: Session,
    *,
    token_hash: bytes,
    user_id: UUID,
    role: str,
    audience: str,
    lifetime_seconds: int,
    membership_id: UUID | None = None,
    tenant_id: UUID | None = None,
    mfa_verified: bool = False,
) -> UUID:
    session_id = uuid4()
    session.execute(
        insert(SessionRow)
        .values(
            id=session_id,
            token_hash=token_hash,
            user_id=user_id,
            role=role,
            audience=audience,
            membership_id=membership_id,
            tenant_id=tenant_id,
            mfa_verified=mfa_verified,
            expires_at=_now() + timedelta(seconds=lifetime_seconds),
            created_at=_now(),  # not the transaction's start, so the newest sorts first
        )
        .inline()
    )
    return session_id


def revoke_older_sessions(session: Session, user_id: UUID, *, new: UUID, keep: int) -> None:
    """Leave `new` and the `keep - 1` most recent other live sessions of the account."""
    surplus = (
        select(SessionRow.id)
        .where(
            SessionRow.user_id == user_id,
            SessionRow.id != new,
            SessionRow.revoked_at.is_(None),
            SessionRow.expires_at > _now(),
        )
        .order_by(SessionRow.created_at.desc())
        .offset(keep - 1)
    )
    session.execute(
        update(SessionRow)
        .where(SessionRow.id.in_(surplus))
        .values(revoked_at=_now())
        .execution_options(synchronize_session=False)
    )


def revoke_session(session: Session, token_hash: bytes) -> tuple[UUID, str] | None:
    """As `salon_auth`, for both audiences. Returns the owner when a live session ended."""
    row = session.execute(
        update(SessionRow)
        .where(SessionRow.token_hash == token_hash, SessionRow.revoked_at.is_(None))
        .values(revoked_at=_now())
        .returning(SessionRow.user_id, SessionRow.role)
        .execution_options(synchronize_session=False)
    ).first()
    return None if row is None else (row.user_id, row.role)


# Invitations and password reset, as `salon_auth`.


def add_branch_account(session: Session, *, login_id: str, name: str) -> UUID:
    """A branch signs in with a User ID. It has no email, so no link is ever sent to it."""
    user_id = uuid4()
    session.execute(
        insert(User)
        .values(
            id=user_id,
            login_id=login_id,
            name=name,
            status=UserStatus.ACTIVE,
            email_verified_at=_now(),
        )
        .inline()
    )
    return user_id


def set_login_id(session: Session, user_id: UUID, login_id: str) -> None:
    session.execute(
        update(User)
        .where(User.id == user_id)
        .values(login_id=login_id)
        .execution_options(synchronize_session=False)
    )


def set_name(session: Session, user_id: UUID, name: str) -> None:
    session.execute(update(User).where(User.id == user_id).values(name=name))


def add_invited_account(session: Session, *, email: str, name: str) -> UUID:
    """No password and not verified, so it cannot sign in before a link is used."""
    user_id = uuid4()
    session.execute(
        insert(User)
        .values(id=user_id, email=email, name=name, status=UserStatus.INVITED)
        .inline()
    )
    return user_id


def find_user_status(session: Session, user_id: UUID) -> str | None:
    return session.execute(select(User.status).where(User.id == user_id)).scalar_one_or_none()


def replace_password(session: Session, user_id: UUID, password_hash: str) -> None:
    """Also for an account that had no password yet. A temporary password stops being one."""
    values = {
        "password_hash": password_hash,
        "must_change": False,
        "temporary_expires_at": None,
    }
    session.execute(
        upsert(Credential.__table__)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
        .inline()
    )


def set_temporary_password(
    session: Session, user_id: UUID, password_hash: str, lifetime: timedelta
) -> None:
    """One that must be replaced at first sign-in and dies unused after `lifetime`."""
    values = {
        "password_hash": password_hash,
        "must_change": True,
        "temporary_expires_at": _now() + lifetime,
    }
    session.execute(
        upsert(Credential.__table__)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
        .inline()
    )


def has_temporary_password(session: Session, user_id: UUID) -> bool:
    return bool(
        session.scalar(select(Credential.must_change).where(Credential.user_id == user_id))
    )


def activate_new_owner(session: Session, membership_id: UUID) -> bool:
    """False unless the membership is an invited owner whose account is active and verified."""
    return bool(session.scalar(select(func.salon.activate_new_owner(membership_id))))


def find_password_hash(session: Session, user_id: UUID) -> str | None:
    return session.scalar(
        select(Credential.password_hash).where(Credential.user_id == user_id)
    )


def mark_email_verified(session: Session, user_id: UUID) -> None:
    session.execute(
        update(User)
        .where(User.id == user_id, User.email_verified_at.is_(None))
        .values(email_verified_at=_now())
        .execution_options(synchronize_session=False)
    )


def activate_account(session: Session, user_id: UUID) -> None:
    """An invited account becomes usable; a disabled one stays disabled."""
    session.execute(
        update(User)
        .where(User.id == user_id, User.status == UserStatus.INVITED)
        .values(status=UserStatus.ACTIVE)
        .execution_options(synchronize_session=False)
    )


def membership_tenant(session: Session, membership_id: UUID) -> UUID | None:
    """`salon_auth` sees active memberships only."""
    return session.execute(
        select(Membership.tenant_id).where(Membership.id == membership_id)
    ).scalar_one_or_none()


def revoke_all_sessions(session: Session, user_id: UUID) -> None:
    session.execute(
        update(SessionRow)
        .where(SessionRow.user_id == user_id, SessionRow.revoked_at.is_(None))
        .values(revoked_at=_now())
        .execution_options(synchronize_session=False)
    )


def revoke_membership_sessions(session: Session, membership_id: UUID) -> None:
    session.execute(
        update(SessionRow)
        .where(SessionRow.membership_id == membership_id, SessionRow.revoked_at.is_(None))
        .values(revoked_at=_now())
        .execution_options(synchronize_session=False)
    )


def delete_unused_invitations(session: Session, membership_id: UUID) -> None:
    """A queued email goes with its token (foreign key)."""
    session.execute(
        delete(OneTimeToken)
        .where(
            OneTimeToken.membership_id == membership_id,
            OneTimeToken.kind == TokenKind.INVITATION,
            OneTimeToken.used_at.is_(None),
        )
        .execution_options(synchronize_session=False)
    )


# Admin pool, as `salon_platform`.


def is_listed_admin(session: Session, user_id: UUID) -> bool:
    return (
        session.execute(
            select(PlatformAdmin.user_id)
            .join(User, User.id == PlatformAdmin.user_id)
            .where(PlatformAdmin.user_id == user_id, User.status == UserStatus.ACTIVE)
        ).first()
        is not None
    )


def find_totp_secret(session: Session, user_id: UUID) -> bytes | None:
    return session.execute(
        select(MfaFactor.secret_encrypted).where(
            MfaFactor.user_id == user_id, MfaFactor.confirmed_at.is_not(None)
        )
    ).scalar_one_or_none()


def claim_totp_step(session: Session, user_id: UUID, step: int) -> bool:
    """False if this step or a later one was already used. Atomic under parallel attempts."""
    result = session.execute(
        update(MfaFactor)
        .where(
            MfaFactor.user_id == user_id,
            func.coalesce(MfaFactor.last_used_step, -1) < step,
        )
        .values(last_used_step=step)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def touch_admin_session(session: Session, session_id: UUID, idle_seconds: int) -> bool:
    """Record activity. False if the session sat idle too long or is no longer live."""
    idle = timedelta(seconds=idle_seconds)
    result = session.execute(
        update(SessionRow)
        .where(
            SessionRow.id == session_id,
            SessionRow.revoked_at.is_(None),
            SessionRow.expires_at > _now(),
            func.coalesce(SessionRow.last_seen_at, SessionRow.created_at) > _now() - idle,
        )
        .values(last_seen_at=_now())
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


# Operator connection (cli.py).


def find_user_id(session: Session, email: str) -> UUID | None:
    return session.execute(select(User.id).where(_email_is(email))).scalar_one_or_none()


def is_operator_listed_admin(session: Session, user_id: UUID) -> bool:
    query = select(PlatformAdmin.user_id).where(PlatformAdmin.user_id == user_id)
    return session.execute(query).first() is not None


def add_admin_account(session: Session, *, email: str, name: str) -> UUID:
    user_id = uuid4()
    session.execute(
        insert(User)
        .values(
            id=user_id,
            email=email,
            name=name,
            status=UserStatus.ACTIVE,
            email_verified_at=_now(),
        )
        .inline()
    )
    session.execute(insert(PlatformAdmin).values(user_id=user_id).inline())
    return user_id


def replace_admin_secrets(
    session: Session, user_id: UUID, *, password_hash: str, secret_encrypted: bytes
) -> None:
    """New password and TOTP secret; every session of the account ends."""
    session.execute(
        update(User)
        .where(User.id == user_id)
        .values(status=UserStatus.ACTIVE)
        .execution_options(synchronize_session=False)
    )
    # Delete and insert: the operator may not read hashes or secrets, which an upsert needs.
    for table in (Credential, MfaFactor):
        session.execute(
            delete(table)
            .where(table.user_id == user_id)
            .execution_options(synchronize_session=False)
        )
    session.execute(
        insert(Credential).values(user_id=user_id, password_hash=password_hash).inline()
    )
    session.execute(
        insert(MfaFactor)
        .values(
            id=uuid4(),
            user_id=user_id,
            secret_encrypted=secret_encrypted,
            confirmed_at=_now(),
        )
        .inline()
    )
    session.execute(
        update(SessionRow)
        .where(SessionRow.user_id == user_id, SessionRow.revoked_at.is_(None))
        .values(revoked_at=_now())
        .execution_options(synchronize_session=False)
    )


def salon_subscription_status(session: Session, tenant_id: UUID) -> str | None:
    """The salon's subscription status as `salon_stylist` may read it: its own row only."""
    return session.scalar(select(Tenant.subscription_status).where(Tenant.id == tenant_id))
