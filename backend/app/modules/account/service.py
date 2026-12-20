"""Deleting one's own account: bookings and holds first, then the person (rule 14, D-018 rule 7).

Appointments stay, tied to an anonymised person. The whole thing is one transaction: either the
account is gone and signed out everywhere, or nothing changed.
"""

from app.core.errors import AppError
from app.db.roles import DbRole
from app.db.session import Scope, advisory_lock, set_scope, switch_role
from app.modules.account import repository
from app.modules.booking import service as booking
from app.modules.identity import repository as identity
from app.modules.identity.actor import Actor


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
        switch_role(session, DbRole.AUTH)
        if not repository.anonymise_user(session, user_id):
            raise AppError(404)
        repository.delete_credentials(session, user_id)
        repository.delete_one_time_tokens(session, user_id)
        identity.revoke_all_sessions(session, user_id)
