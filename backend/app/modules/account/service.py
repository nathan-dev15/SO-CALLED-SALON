"""Deleting one's own account (rule 14, D-018 rule 7, Q3): bookings first, then the person.

Appointments stay, tied to an anonymised person. Each deletion is one transaction: either the
account is gone and signed out everywhere, or nothing changed.

* Customer: future bookings cancelled and holds released under their own rights.
* Owner: `salon.close_own_salon()` suspends the salon and cancels everything in it.
* Stylist: `salon.leave_as_stylist()` ends their record and cancels their bookings.

Customers of bookings cancelled by an owner or stylist are emailed; a customer's own
cancellations send none, as before (D-018 rule 7).
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.roles import DbRole
from app.db.session import Scope, advisory_lock, set_scope, switch_role
from app.modules.account import repository
from app.modules.booking import service as booking
from app.modules.identity import repository as identity
from app.modules.identity.actor import Actor


def _anonymise(session: Session, user_id: UUID) -> None:
    """The last step of every deletion: the person, their sign-ins and their sessions."""
    switch_role(session, DbRole.AUTH)
    if not repository.anonymise_user(session, user_id):
        raise AppError(404)
    repository.delete_credentials(session, user_id)
    repository.delete_one_time_tokens(session, user_id)
    identity.revoke_all_sessions(session, user_id)


def _tell_customers(
    session: Session, tenant_id: UUID, cancelled: Sequence[repository.Cancelled]
) -> None:
    for booking_row in cancelled:
        booking.notify_cancelled_by_salon(
            session,
            tenant_id=tenant_id,
            customer_id=booking_row.customer_id,
            appointment_id=booking_row.appointment_id,
            starts_at=booking_row.starts_at,
            ends_at=booking_row.ends_at,
            total=booking_row.total,
        )


def delete_customer(actor: Actor) -> None:
    user_id = actor.principal.user_id
    with actor.db.transaction() as session:
        advisory_lock(session, "account", user_id)
        cancelled = booking.cancel_future_bookings_for_user(session, customer_id=user_id)
        released = booking.release_holds_for_user(session, customer_id=user_id)
        # The bookings were cancelled under each salon's scope; the audit row has none.
        set_scope(session, Scope(user_id=user_id))
        actor.audit(
            session,
            "account.deleted",
            "user",
            user_id,
            changes={"cancelled_bookings": cancelled, "released_holds": released},
        )
        _anonymise(session, user_id)


def delete_owner(actor: Actor) -> None:
    user_id, tenant_id = actor.principal.user_id, actor.tenant_id
    with actor.db.transaction() as session:
        advisory_lock(session, "account", user_id)
        advisory_lock(session, "catalog", tenant_id)
        cancelled = repository.close_own_salon(session)
        changes = {"cancelled_bookings": len(cancelled)}
        actor.audit(session, "tenant.closed", "tenant", tenant_id, tenant_id=tenant_id,
                    changes=changes)
        actor.audit(session, "account.deleted", "user", user_id, tenant_id=tenant_id,
                    changes=changes)
        _tell_customers(session, tenant_id, cancelled)
        _anonymise(session, user_id)


def delete_stylist(actor: Actor) -> None:
    user_id, tenant_id = actor.principal.user_id, actor.tenant_id
    with actor.db.transaction() as session:
        advisory_lock(session, "account", user_id)
        advisory_lock(session, "catalog", tenant_id)
        cancelled = repository.leave_as_stylist(session)
        actor.audit(session, "account.deleted", "user", user_id, tenant_id=tenant_id,
                    changes={"cancelled_bookings": len(cancelled)})
        # A stylist may not write to the outbox; the salon's role may, for this salon only.
        switch_role(session, DbRole.TENANT)
        _tell_customers(session, tenant_id, cancelled)
        _anonymise(session, user_id)
