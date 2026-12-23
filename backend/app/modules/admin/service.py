"""Super Admin management: users, audit trail, reports, settings and the salon status (D-021)."""

from uuid import UUID

from app.core.errors import AppError
from app.core.paging import Page
from app.core.schemas import ModuleData, Row
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.session import advisory_lock
from app.modules.admin import repository
from app.modules.admin.schemas import StatusChanged
from app.modules.identity.actor import Actor

# A salon's status is derived from the stored columns; only these moves are allowed.
_TRANSITIONS = frozenset(
    {
        ("pending", "active"),
        ("pending", "rejected"),
        ("active", "suspended"),
        ("suspended", "active"),
    }
)


def list_users(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.users(session, limit=page.limit + 1, offset=page.offset)
    rows = [
        Row(
            id=str(u.id),
            values={
                "name": u.name,
                "email": u.email or "",
                "role": u.role,
                "status": u.status,
                "created_at": u.created_at.isoformat(),
            },
        )
        for u in found[: page.limit]
    ]
    return ModuleData(rows=rows, next_cursor=page.next_cursor(found))


def list_audit(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.audit_events(session, limit=page.limit + 1, offset=page.offset)
    rows = [
        Row(
            id=str(e.id),
            values={
                "actor": e.actor_name or e.actor_role or "system",
                "action": e.action,
                "target": f"{e.entity_type} {e.entity_id}" if e.entity_id else e.entity_type,
                "created_at": e.occurred_at.isoformat(),
            },
        )
        for e in found[: page.limit]
    ]
    return ModuleData(rows=rows, next_cursor=page.next_cursor(found))


def report(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.daily_report(session)
    return ModuleData(
        rows=[
            Row(
                id=str(r.period),
                values={
                    "period": str(r.period),
                    "revenue": f"{r.revenue:.2f}",
                    "bookings": int(r.bookings),
                    "new_salons": int(r.new_salons),
                },
            )
            for r in found
        ]
    )


def _settings_data(stored) -> ModuleData:
    return ModuleData(
        rows=[
            Row(
                id="platform",
                values={
                    "booking_hold_minutes": stored.hold_minutes,
                    "max_sessions": stored.max_sessions,
                },
            )
        ]
    )


def read_settings(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        stored = repository.settings(session)
    if stored is None:
        raise AppError(404)
    return _settings_data(stored)


def update_settings(actor: Actor, changes: dict) -> ModuleData:
    columns = {
        "hold_minutes" if name == "booking_hold_minutes" else name: value
        for name, value in changes.items()
    }
    with actor.db.transaction() as session:
        stored = repository.change_settings(session, **columns)
        if stored is None:
            raise AppError(404)
        if changes:
            actor.audit(session, "settings.updated", "settings", None, changes=changes)
        return _settings_data(stored)


def _state(found) -> str:
    # A closed salon has no way back: it is in no transition below.
    if getattr(found, "closed_at", None) is not None:
        return "closed"
    if found.rejected_at is not None:
        return "rejected"
    if found.subscription_status == "suspended":
        return "suspended"
    return "active" if found.approved_at is not None else "pending"


def change_tenant_status(actor: Actor, tenant_id: UUID, status: str) -> StatusChanged:
    with actor.db.transaction() as session:
        advisory_lock(session, "catalog", tenant_id)
        found = repository.tenant_state(session, tenant_id)
        if found is None:
            raise AppError(404)
        before = _state(found)
        if (before, status) not in _TRANSITIONS:
            raise AppError(422, message=f"A salon that is {before} cannot become {status}")
        if status == "rejected":
            repository.reject_tenant(session, tenant_id)
            # The salon id is the event id, so a repeat of this step cannot send it twice.
            for owner_id in repository.owner_user_ids(session, tenant_id):
                enqueue_email(
                    session,
                    kind=EmailKind.SALON_REJECTED,
                    event_id=tenant_id,
                    user_id=owner_id,
                    tenant_id=tenant_id,
                )
        elif before == "pending":
            repository.approve_tenant(session, tenant_id)
            for owner_id in repository.owner_user_ids(session, tenant_id):
                enqueue_email(
                    session,
                    kind=EmailKind.SALON_APPROVED,
                    event_id=tenant_id,
                    user_id=owner_id,
                    tenant_id=tenant_id,
                )
        elif status == "suspended":
            repository.set_subscription_status(session, tenant_id, "suspended")
        else:
            reinstated = "active" if found.plan_id is not None else "trial"
            repository.set_subscription_status(session, tenant_id, reinstated)
        actor.audit(
            session,
            "tenant.status_changed",
            "tenant",
            tenant_id,
            tenant_id=tenant_id,
            changes={"from": before, "to": status},
        )
    return StatusChanged(status=status)
