"""Make the anonymise policy of 0013/0015 bind the caller where it actually counts (M-5).

0015 put `id = app.current_user_id()` in the policy's USING clause only. Permissive policies
are OR-ed separately for USING and for WITH CHECK, and `users_salon_auth_update` still lets any
row that is not anonymised be selected; the new row then only had to match the anonymised
shape, so one person could anonymise another. The binding belongs in WITH CHECK, where a row
that is not the session's own, or is a platform admin, is refused outright.

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

SHAPE = (
    "status = 'anonymised' AND email IS NULL AND phone = '' AND name = 'Deleted account'"
    " AND anonymised_at IS NOT NULL"
)
CHECK_NEW = f"id = app.current_user_id() AND NOT identity.is_platform_admin(id) AND {SHAPE}"
CHECK_OLD = SHAPE


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run(f"ALTER POLICY users_salon_auth_anonymise ON identity.users WITH CHECK ({CHECK_NEW})")


def downgrade() -> None:
    _run(f"ALTER POLICY users_salon_auth_anonymise ON identity.users WITH CHECK ({CHECK_OLD})")
