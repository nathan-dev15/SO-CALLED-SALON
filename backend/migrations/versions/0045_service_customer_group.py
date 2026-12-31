"""Who a service is for. Every existing service starts as `everyone`.

The owner's row policies from 0004 limit the grant to their own salon. The CHECK constraint and the
grant live here; autogenerate does not compare them.

Revision ID: 0045
Revises: 0044
"""

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    # ALTER TABLE takes an exclusive lock on salon.services: give up rather than queue for it.
    _run("SET LOCAL lock_timeout = '5s'")
    _run(
        "ALTER TABLE salon.services"
        " ADD COLUMN customer_group text NOT NULL DEFAULT 'everyone',"
        " ADD CONSTRAINT services_customer_group"
        " CHECK (customer_group IN ('everyone', 'men', 'women', 'kids'))"
    )
    _run("GRANT UPDATE (customer_group) ON salon.services TO salon_tenant")


def downgrade() -> None:
    _run("REVOKE UPDATE (customer_group) ON salon.services FROM salon_tenant")
    _run("ALTER TABLE salon.services DROP COLUMN customer_group")
