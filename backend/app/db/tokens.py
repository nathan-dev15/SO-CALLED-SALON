"""One-time link tokens: invitation, password reset and email verification.

All three functions run in a `salon_auth` transaction. No raw token passes through here when a
link is issued: the email worker creates it and stores its hash. To use a link, pass
`hash_token(raw)` from `app.core.security`.
"""

import uuid
from uuid import UUID

from sqlalchemy import Row, delete, func, insert, text, update
from sqlalchemy.orm import Session

from app.db.models.identity import OneTimeToken, TokenKind
from app.db.session import advisory_lock

ACCOUNT_LOCK = "one_time_tokens"  # advisory lock namespace, by user id
_TOKENS = OneTimeToken.__table__


def issue_token(
    session: Session,
    *,
    user_id: UUID,
    kind: TokenKind,
    membership_id: UUID | None = None,
) -> UUID:
    """Replace the unused token of this account, kind and membership. Returns the new id.

    The caller queues the email in the same transaction, with `event_id` and `token_id` set to
    that id. The replaced token's outbox row goes with it. `membership_id` is for invitations
    only, and a Super Admin account is refused by the database.
    """
    kind = TokenKind(kind)
    # Two requests for one account would otherwise both insert and hit the unused-token index.
    advisory_lock(session, ACCOUNT_LOCK, user_id)
    session.execute(
        delete(_TOKENS).where(
            _TOKENS.c.user_id == user_id,
            _TOKENS.c.kind == kind,
            _TOKENS.c.membership_id.is_not_distinct_from(membership_id),
            _TOKENS.c.used_at.is_(None),
        )
    )
    token_id = uuid.uuid4()
    session.execute(
        insert(_TOKENS)
        .values(id=token_id, user_id=user_id, kind=kind, membership_id=membership_id)
        .inline()
    )
    return token_id


def consume_token(session: Session, *, token_hash: bytes, kind: TokenKind) -> Row | None:
    """Mark a live token of this kind used. Returns `user_id` and `membership_id`, or None.

    None means unknown, expired, used, replaced or of another kind. Of two parallel calls one
    gets the row. For an invitation use `accept_invitation`, which also activates.
    """
    return session.execute(
        update(_TOKENS)
        .where(
            _TOKENS.c.token_hash == token_hash,
            _TOKENS.c.kind == TokenKind(kind),
            _TOKENS.c.used_at.is_(None),
            _TOKENS.c.expires_at > func.clock_timestamp(),
        )
        .values(used_at=func.clock_timestamp())
        .returning(_TOKENS.c.user_id, _TOKENS.c.membership_id)
    ).first()


def accept_invitation(session: Session, *, token_hash: bytes) -> tuple[UUID, UUID] | None:
    """Consume an invitation and activate its membership. Returns (user_id, membership_id).

    None, with the token left unused, when the link is not live, the membership is no longer
    `invited`, or the account is disabled or anonymised. A person already active at another
    business raises `IntegrityError` (`ExclusionViolation`, SQLSTATE 23P01): let it end the
    transaction, and the link stays usable.
    """
    row = session.execute(
        text("SELECT user_id, membership_id FROM salon.accept_invitation(:token_hash)"),
        {"token_hash": token_hash},
    ).first()
    return None if row is None else (row.user_id, row.membership_id)
