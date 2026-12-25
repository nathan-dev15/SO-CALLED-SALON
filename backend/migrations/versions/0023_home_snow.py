"""Home-page config v1: the snow toggle on the platform settings singleton.

Adds platform.settings.home_snow_enabled (boolean, default true) and opens the home-page
config columns to the public role, so the unauthenticated GET /public/home-config can read
them without a session. salon_platform may write the new column (column-level UPDATE, like
hold_minutes and max_sessions in migration 0012); salon_public may only read it.

platform.settings forces row-level security (migration 0012), so the public read needs a
policy as well as the column grant. The policy added here is reused by home-page config v2
(migration 0024), which only grants the public role SELECT on the further home_* columns.

Revision ID: 0023
Revises: 0022
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

UP = (
    "ALTER TABLE platform.settings ADD COLUMN home_snow_enabled boolean NOT NULL DEFAULT true",
    # The Super Admin writes the toggle; the key and the timestamp stay off-limits (0012).
    "GRANT UPDATE (home_snow_enabled) ON platform.settings TO salon_platform",
    # The home page is public, so the public role reads the home-config columns, and only
    # those. One row, read by key: the table never becomes enumerable through the API.
    "GRANT SELECT (id, home_snow_enabled) ON platform.settings TO salon_public",
    "CREATE POLICY settings_public_read ON platform.settings"
    " FOR SELECT TO salon_public USING (id = 'platform')",
)

DOWN = (
    "DROP POLICY settings_public_read ON platform.settings",
    "REVOKE SELECT (id, home_snow_enabled) ON platform.settings FROM salon_public",
    "REVOKE UPDATE (home_snow_enabled) ON platform.settings FROM salon_platform",
    "ALTER TABLE platform.settings DROP COLUMN home_snow_enabled",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in UP:
        _run(statement)


def downgrade() -> None:
    for statement in DOWN:
        _run(statement)
