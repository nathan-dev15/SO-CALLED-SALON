"""Bring 0011 up to the table conventions: forced row security, updated_at trigger, column grants.

0011 is already pushed, so it is corrected forward here rather than edited.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

UP = (
    "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.settings"
    " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()",
    "ALTER TABLE platform.settings FORCE ROW LEVEL SECURITY",
    # The Super Admin changes the two values only, never the key or the timestamp.
    "REVOKE UPDATE ON platform.settings FROM salon_platform",
    "GRANT UPDATE (hold_minutes, max_sessions) ON platform.settings TO salon_platform",
    # Rejection is a Super Admin decision, like approval (IS-9): the owner never writes it.
    "GRANT UPDATE (rejected_at) ON salon.tenants TO salon_platform",
)

DOWN = (
    "REVOKE UPDATE (rejected_at) ON salon.tenants FROM salon_platform",
    "REVOKE UPDATE (hold_minutes, max_sessions) ON platform.settings FROM salon_platform",
    "GRANT UPDATE ON platform.settings TO salon_platform",
    "ALTER TABLE platform.settings NO FORCE ROW LEVEL SECURITY",
    "DROP TRIGGER set_updated_at ON platform.settings",
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in UP:
        _run(statement)


def downgrade() -> None:
    for statement in DOWN:
        _run(statement)
