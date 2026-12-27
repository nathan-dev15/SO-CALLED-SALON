"""What happened on the platform, and which of it this admin has read. Run as `salon_platform`."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Row, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models.platform_pages import NotificationRead

# The newest events of each kind. Reviews and approvals are news for 30 days; a salon that is
# still waiting stays until someone decides.
_EVENTS = text(
    """
    SELECT * FROM (
        SELECT 'salon_pending:' || t.id AS key, 'salons' AS category, t.name AS salon,
               t.created_at AS at, NULL::integer AS rating
        FROM salon.tenants t
        WHERE t.approved_at IS NULL AND t.rejected_at IS NULL AND t.closed_at IS NULL
        UNION ALL
        SELECT 'salon_approved:' || t.id, 'salons', t.name, t.approved_at, NULL
        FROM salon.tenants t
        WHERE t.approved_at >= now() - interval '30 days' AND t.closed_at IS NULL
        UNION ALL
        SELECT 'review:' || r.id, 'reviews', t.name, r.created_at, r.rating
        FROM salon.reviews r JOIN salon.tenants t ON t.id = r.tenant_id
        WHERE r.created_at >= now() - interval '30 days' AND r.status = 'visible'
    ) AS events
    ORDER BY at DESC, key
    LIMIT 200
    """
)


def events(session: Session) -> Sequence[Row]:
    return session.execute(_EVENTS).all()


def read_keys(session: Session, user_id: UUID) -> set[str]:
    query = select(NotificationRead.key).where(NotificationRead.user_id == user_id)
    return set(session.scalars(query).all())


def mark_read(session: Session, user_id: UUID, keys: Sequence[str]) -> None:
    if keys:
        values = [{"user_id": user_id, "key": key} for key in keys]
        session.execute(insert(NotificationRead).values(values).on_conflict_do_nothing())
