"""How many weeks ahead a salon takes bookings. NULL, the start for every salon, is 60 days.

The owner changes it; customer booking reads it. The owner's row policies from 0003 limit the
grant to their own salon, the customer's to listed salons. The CHECK constraint and the grants
live here; autogenerate does not compare them.

Revision ID: 0044
Revises: 0043
"""

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

GRANTS = (
    ("UPDATE (advance_booking_weeks)", "salon_tenant"),
    ("SELECT (advance_booking_weeks)", "salon_customer"),
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    # ALTER TABLE takes an exclusive lock on salon.tenants: give up rather than queue for it.
    _run("SET LOCAL lock_timeout = '5s'")
    _run(
        "ALTER TABLE salon.tenants ADD COLUMN advance_booking_weeks smallint,"
        " ADD CONSTRAINT tenants_advance_booking_weeks"
        " CHECK (advance_booking_weeks BETWEEN 1 AND 4)"
    )
    for privilege, role in GRANTS:
        _run(f"GRANT {privilege} ON salon.tenants TO {role}")


def downgrade() -> None:
    for privilege, role in reversed(GRANTS):
        _run(f"REVOKE {privilege} ON salon.tenants FROM {role}")
    _run("ALTER TABLE salon.tenants DROP COLUMN advance_booking_weeks")
