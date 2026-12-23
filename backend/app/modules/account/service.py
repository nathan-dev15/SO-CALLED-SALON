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
from app.core.rate_limit import ACCOUNT_CLOSURE, RateLimiter
from app.core.security import verify_password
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


def _end_own_bookings(actor: Actor, session: Session, user_id: UUID) -> None:
    """Staff may also have booked as a customer at other salons (L-7).

    Without this their future appointments would stay confirmed for a person who no longer
    exists. Runs after the salon work and before the person is anonymised.
    """
    switch_role(session, DbRole.CUSTOMER)
    cancelled = booking.cancel_future_bookings_for_user(session, customer_id=user_id)
    released = booking.release_holds_for_user(session, customer_id=user_id)
    set_scope(session, Scope(user_id=user_id))
    if cancelled or released:
        # The customer role only audits as a customer; the sign-in role takes any row.
        switch_role(session, DbRole.AUTH)
        actor.audit(
            session,
            "account.own_bookings_cancelled",
            "user",
            user_id,
            changes={"cancelled_bookings": cancelled, "released_holds": released},
        )


def confirm_password(actor: Actor, limiter: RateLimiter, password: str) -> None:
    """The person must prove it is them, not just hold a session. Guesses are rate limited.

    Counted before the check and given back on success, as at sign-in. Runs before the
    deletion transaction, so the slow hash check holds no locks.
    """
    user_id = actor.principal.user_id
    attempt = limiter.count([(ACCOUNT_CLOSURE, str(user_id))])
    with actor.db.transaction() as session:
        switch_role(session, DbRole.AUTH)
        stored = repository.password_hash(session, user_id)
    if not verify_password(password, stored):
        raise AppError(403, message="The password is not correct")
    limiter.give_back(attempt)


def delete_customer(actor: Actor) -> None:
    user_id = actor.principal.user_id
    with actor.db.transaction() as session:
        advisory_lock(session, "account", user_id)
        # Someone who runs or works at a salon signs in as a customer too. Erasing them here
        # would leave the salon open with nobody to manage it, so they close it or leave first.
        switch_role(session, DbRole.AUTH)
        if repository.has_active_membership(session, user_id):
            raise AppError(
                409,
                message="Close your salon or leave it as a stylist before deleting this account",
            )
        switch_role(session, DbRole.CUSTOMER)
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
        _end_own_bookings(actor, session, user_id)
        _anonymise(session, user_id)


def delete_stylist(actor: Actor) -> None:
    user_id, tenant_id = actor.principal.user_id, actor.tenant_id
    with actor.db.transaction() as session:
        advisory_lock(session, "account", user_id)
        advisory_lock(session, "catalog", tenant_id)
        cancelled = repository.leave_as_stylist(session)
        actor.audit(session, "account.deleted", "user", user_id, tenant_id=tenant_id,
                    changes={"cancelled_bookings": len(cancelled)})
        # An owner can list themself as a stylist and sign in as one. Leaving ends only that
        # membership, and erasing the person would leave the salon open with nobody to run it, so
        # the deletion is refused as a whole: the rollback takes the leaving back too.
        switch_role(session, DbRole.AUTH)
        if repository.has_active_membership(session, user_id):
            raise AppError(
                409, message="Close your salon from the owner screens before deleting this account"
            )
        # A stylist may not write to the outbox; the salon's role may, for this salon only.
        switch_role(session, DbRole.TENANT)
        _tell_customers(session, tenant_id, cancelled)
        _end_own_bookings(actor, session, user_id)
        _anonymise(session, user_id)
