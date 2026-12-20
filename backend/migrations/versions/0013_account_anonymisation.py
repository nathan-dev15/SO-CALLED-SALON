"""Let the account service anonymise a person (DATABASE_DESIGN rule 14, D-018 rule 7).

Until now no role could: 0002 gave `salon_auth` no grant on `anonymised_at` and a policy that
refuses to write `status = 'anonymised'`. This adds one more permissive UPDATE policy that
accepts exactly the anonymised shape of a row that is not yet anonymised, and the column grant
it needs. `users_anonymised` and `users_email_present` still hold at the table.

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

UP = (
    "GRANT UPDATE (anonymised_at) ON identity.users TO salon_auth",
    "CREATE POLICY users_salon_auth_anonymise ON identity.users FOR UPDATE TO salon_auth"
    " USING (status <> 'anonymised')"
    " WITH CHECK (status = 'anonymised' AND email IS NULL AND phone = ''"
    " AND name = 'Deleted account' AND anonymised_at IS NOT NULL)",
)

DOWN = (
    "DROP POLICY users_salon_auth_anonymise ON identity.users",
    "REVOKE UPDATE (anonymised_at) ON identity.users FROM salon_auth",
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in UP:
        _run(statement)


def downgrade() -> None:
    for statement in DOWN:
        _run(statement)
