"""A Super Admin's own account. Every function reads and writes the caller's own row only."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.rate_limit import ADMIN_PASSWORD_CHANGE, RateLimiter
from app.core.security import hash_password, verify_password
from app.db.audit import record_event
from app.db.models.identity import Credential, User
from app.db.models.identity import Session as SessionRow
from app.db.models.uploads import Upload, UploadStatus
from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.identity import repository
from app.modules.identity.service import AdminAccess
from app.modules.identity.totp import matching_step


def _run(admin: AdminAccess, user_id: UUID, work):
    return admin.database.run(work, DbRole.PLATFORM, Scope(user_id=user_id))


def _audit(session: Session, action: str, user_id: UUID, caller: Caller) -> None:
    record_event(
        session,
        action=action,
        entity_type="user",
        entity_id=user_id,
        actor_user_id=user_id,
        actor_role=Role.SUPER_ADMIN.value,
        request_id=caller.request_id,
        source_ip=caller.source_ip,
    )


def read(admin: AdminAccess, user_id: UUID) -> dict:
    def work(session: Session) -> dict:
        found = session.execute(
            select(User.email, User.name, User.phone, User.avatar_upload_id).where(
                User.id == user_id
            )
        ).one()
        return {
            "email": found.email or "",
            "name": found.name,
            "phone": found.phone,
            "picture_upload_id": str(found.avatar_upload_id) if found.avatar_upload_id else None,
        }

    return _run(admin, user_id, work)


def save_profile(
    admin: AdminAccess, user_id: UUID, *, name: str, phone: str, caller: Caller
) -> None:
    def work(session: Session) -> None:
        session.execute(update(User).where(User.id == user_id).values(name=name, phone=phone))
        _audit(session, "account.profile_changed", user_id, caller)

    _run(admin, user_id, work)


def set_picture(
    admin: AdminAccess, user_id: UUID, upload_id: UUID | None, *, caller: Caller
) -> None:
    """Only a ready image this same account uploaded, or none."""

    def work(session: Session) -> None:
        if upload_id is not None:
            own = session.scalar(
                select(Upload.id).where(
                    Upload.id == upload_id,
                    Upload.user_id == user_id,
                    Upload.status == UploadStatus.READY,
                    Upload.content_type.like("image/%"),
                )
            )
            if own is None:
                raise AppError(
                    422, code="invalid_picture", message="Choose an image you uploaded."
                )
        session.execute(
            update(User).where(User.id == user_id).values(avatar_upload_id=upload_id)
        )
        _audit(session, "account.picture_changed", user_id, caller)

    _run(admin, user_id, work)


def change_password(
    admin: AdminAccess,
    limiter: RateLimiter,
    now: float,
    user_id: UUID,
    *,
    current_password: str,
    new_password: str,
    otp: str,
    keep_token_hash: bytes,
    caller: Caller,
) -> None:
    """Needs the current password and a fresh authenticator code; ends every other session."""
    limiter.count([(ADMIN_PASSWORD_CHANGE, str(user_id))])
    if new_password == current_password:
        raise AppError(422, code="same_password", message="Choose a new password.")
    stored, encrypted = _run(
        admin,
        user_id,
        lambda s: (
            s.scalar(select(Credential.password_hash).where(Credential.user_id == user_id)),
            repository.find_totp_secret(s, user_id),
        ),
    )
    wrong = AppError(
        422, code="wrong_credentials", message="The current password or the code is not correct."
    )
    if not verify_password(current_password, stored) or not encrypted:
        raise wrong
    step = matching_step(admin.secrets.decrypt(encrypted, owner=str(user_id)), otp, now)
    if step is None:
        raise wrong
    password_hash = hash_password(new_password)  # outside the transaction: Argon2 is slow

    def work(session: Session) -> None:
        # A code is good once, here as at sign-in.
        if not repository.claim_totp_step(session, user_id, step):
            raise wrong
        session.execute(
            update(Credential)
            .where(Credential.user_id == user_id)
            .values(password_hash=password_hash)
            .execution_options(synchronize_session=False)
        )
        session.execute(
            update(SessionRow)
            .where(
                SessionRow.user_id == user_id,
                SessionRow.revoked_at.is_(None),
                SessionRow.token_hash != keep_token_hash,
            )
            .values(revoked_at=repository._now())
            .execution_options(synchronize_session=False)
        )
        _audit(session, "account.password_changed", user_id, caller)

    _run(admin, user_id, work)
