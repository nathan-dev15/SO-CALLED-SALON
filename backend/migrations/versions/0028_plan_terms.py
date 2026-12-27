"""A plan can run for 3 or 6 months, and carries a short description.

`billing_interval` stays the one record of a plan's term; it gains `quarterly` and `half_yearly`.
Reading and inserting are already covered by the table grants.

Revision ID: 0028
Revises: 0027
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def _allow(intervals: str) -> None:
    op.execute("ALTER TABLE platform.plans DROP CONSTRAINT plans_billing_interval")
    op.execute(
        "ALTER TABLE platform.plans ADD CONSTRAINT plans_billing_interval"
        f" CHECK (billing_interval IN ({intervals}))"
    )


def upgrade() -> None:
    op.execute("ALTER TABLE platform.plans ADD COLUMN description text NOT NULL DEFAULT ''")
    op.execute("GRANT UPDATE (description) ON platform.plans TO salon_platform")
    _allow("'monthly', 'quarterly', 'half_yearly', 'yearly'")


def downgrade() -> None:
    # The older rule has no 3 or 6 month term.
    op.execute(
        "UPDATE platform.plans SET billing_interval = 'monthly'"
        " WHERE billing_interval IN ('quarterly', 'half_yearly')"
    )
    _allow("'monthly', 'yearly'")
    op.execute("ALTER TABLE platform.plans DROP COLUMN description")
