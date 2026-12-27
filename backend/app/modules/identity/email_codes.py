"""A six-digit code, emailed to an owner, that proves the address before a business is made.

The API only queues the request: the email worker makes the code when it sends it and stores
its hash. A code belongs to the Super Admin who asked for it.
"""

import hmac
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.rate_limit import EMAIL_CODE_SEND, RateLimiter
from app.core.security import hash_email_code
from app.db.models.identity import EmailCode, User
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.roles import DbRole
from app.db.session import Database, switch_role
from app.modules.identity.actor import Actor
from app.modules.identity.invitations import Invitations
from app.modules.tenants import repository as tenants

MAX_TRIES = 5
# How long a verified address may still be used to create the business.
VERIFIED_FOR_SECONDS = 30 * 60


class EmailCodes:
    """`database` is the admin login: the platform role, which may switch to `salon_auth`."""

    def __init__(
        self, database: Database, invitations: Invitations, limiter: RateLimiter
    ) -> None:
        self._database = database
        self._invitations = invitations
        self._limiter = limiter

    def request(self, actor: Actor, *, email: str, name: str) -> UUID:
        """Queue a new code; earlier unused ones of this admin and address stop working."""
        admin_id = actor.principal.user_id
        self._limiter.count([(EMAIL_CODE_SEND, email)])
        code_id = uuid4()
        with self._database.transaction(DbRole.PLATFORM) as session:
            switch_role(session, DbRole.AUTH)
            user_id = self._invitations.account_for(session, email=email, name=name)
            if user_id is None:
                raise AppError(422, message="This email address cannot be invited")
            switch_role(session, DbRole.PLATFORM)
            if tenants.works_at_a_business(session, user_id):
                raise AppError(409, message="This email address already works at a business")
            switch_role(session, DbRole.AUTH)
            session.execute(
                update(EmailCode)
                .where(
                    EmailCode.user_id == user_id,
                    EmailCode.requested_by == admin_id,
                    EmailCode.used_at.is_(None),
                )
                .values(used_at=func.clock_timestamp())
            )
            session.add(EmailCode(id=code_id, user_id=user_id, requested_by=admin_id))
            session.flush()
            enqueue_email(
                session, kind=EmailKind.OWNER_EMAIL_CODE, event_id=code_id, user_id=user_id
            )
            switch_role(session, DbRole.PLATFORM)
            actor.audit(session, "tenant.email_code_requested", "email_code", code_id)
        return code_id

    def verify(self, actor: Actor, code_id: UUID, code: str) -> None:
        """Every try is counted and kept, also when it is refused: the refusal is raised
        after the transaction has committed.
        """
        mine = (EmailCode.id == code_id) & (EmailCode.requested_by == actor.principal.user_id)
        with self._database.transaction(DbRole.AUTH) as session:
            found = session.execute(
                update(EmailCode)
                .where(mine, EmailCode.used_at.is_(None), EmailCode.attempts < MAX_TRIES)
                .values(attempts=EmailCode.attempts + 1)
                .returning(
                    EmailCode.code_hash, EmailCode.expires_at > func.clock_timestamp()
                )
            ).first()
            if found is None:
                tries = session.scalar(select(EmailCode.attempts).where(mine))
            else:
                stored, live = found
                right = bool(live) and hmac.compare_digest(
                    stored, hash_email_code(code_id, code)
                )
                if right:
                    session.execute(
                        update(EmailCode)
                        .where(mine)
                        .values(verified_at=func.clock_timestamp())
                    )
            # Someone else's id, or one that does not exist, is not this administrator's step.
            if found is not None or tries is not None:
                switch_role(session, DbRole.PLATFORM)
                outcome = "verified" if found is not None and right else "refused"
                actor.audit(session, f"tenant.email_code_{outcome}", "email_code", code_id)
        if found is None:
            if tries is None:
                raise AppError(404)
            if tries >= MAX_TRIES:
                raise AppError(429, message="Too many wrong codes. Send a new one.")
        if found is None or not right:
            raise AppError(422, message="That code is wrong or has expired")

    def verified_account(
        self, session: Session, *, code_id: UUID, email: str, requested_by: UUID
    ) -> UUID:
        """In the caller's `salon_auth` transaction. Marks the code used, so it serves once."""
        same_address = select(User.id).where(
            User.id == EmailCode.user_id, func.lower(User.email) == email.lower()
        )
        age = func.extract("epoch", func.clock_timestamp() - EmailCode.verified_at)
        user_id = session.scalar(
            update(EmailCode)
            .where(
                EmailCode.id == code_id,
                EmailCode.requested_by == requested_by,
                EmailCode.used_at.is_(None),
                age < VERIFIED_FOR_SECONDS,
                same_address.exists(),
            )
            .values(used_at=func.clock_timestamp())
            .returning(EmailCode.user_id)
        )
        if user_id is None:
            raise AppError(422, message="Verify the owner's email address first")
        return user_id
