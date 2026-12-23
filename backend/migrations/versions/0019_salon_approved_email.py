"""Let the platform queue the "salon approved" email.

Like 0018 for `salon_rejected`: the kind check accepts `salon_approved` (no token, no appointment,
empty snapshot, so the other checks already fit it) and the platform role may insert that kind
as well. The policy still requires a new pending row with no attempts.

Revision ID: 0019
Revises: 0018
"""

from alembic import op

revision = "0019"
down_revision = "0018"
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
    _kinds(", 'salon_rejected', 'salon_approved'")
    _run(
        f"ALTER POLICY {POLICY} ON messaging.email_outbox WITH CHECK ({NEW_MAIL}"
        " AND kind IN ('invitation', 'salon_rejected', 'salon_approved'))"
    )


def downgrade() -> None:
    _run("DELETE FROM messaging.email_outbox WHERE kind = 'salon_approved'")
    _kinds(", 'salon_rejected'")
    _run(
        f"ALTER POLICY {POLICY} ON messaging.email_outbox WITH CHECK ({NEW_MAIL}"
        " AND kind IN ('invitation', 'salon_rejected'))"
    )
