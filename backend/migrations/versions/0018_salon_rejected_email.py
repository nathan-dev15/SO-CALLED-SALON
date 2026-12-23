"""Let the platform queue the "salon not approved" email.

Two changes to `messaging.email_outbox`:

* the kind check accepts `salon_rejected`. Like `account_exists` it has no token, no appointment
  and an empty snapshot, so the other checks already fit it;
* the platform role may insert that kind as well as `invitation`. The policy still requires a new
  pending row with no attempts, and the table grant is unchanged.

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

BOOKING = "'booking_confirmed', 'booking_rescheduled', 'booking_cancelled'"
ACCOUNT = "'invitation', 'email_verification', 'password_reset', 'account_exists'"
NEW_MAIL = "status = 'pending' AND attempts = 0"
POLICY = "email_outbox_salon_platform_insert"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _kinds(extra: str) -> None:
    _run("ALTER TABLE messaging.email_outbox DROP CONSTRAINT email_outbox_kind")
    _run(
        "ALTER TABLE messaging.email_outbox ADD CONSTRAINT email_outbox_kind"
        f" CHECK (kind IN ({BOOKING}, {ACCOUNT}{extra}))"
    )


def upgrade() -> None:
    _kinds(", 'salon_rejected'")
    _run(
        f"ALTER POLICY {POLICY} ON messaging.email_outbox"
        f" WITH CHECK ({NEW_MAIL} AND kind IN ('invitation', 'salon_rejected'))"
    )


def downgrade() -> None:
    _run("DELETE FROM messaging.email_outbox WHERE kind = 'salon_rejected'")
    _kinds("")
    _run(
        f"ALTER POLICY {POLICY} ON messaging.email_outbox"
        f" WITH CHECK ({NEW_MAIL} AND kind = 'invitation')"
    )
