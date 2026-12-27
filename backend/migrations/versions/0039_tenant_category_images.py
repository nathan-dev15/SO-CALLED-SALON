"""A picture for each tenant category, which the public home page may read.

Revision ID: 0039
Revises: 0038
"""

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

COLUMNS = "(id, name, position, active, image_upload_id)"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("ALTER TABLE platform.tenant_categories ADD COLUMN image_upload_id uuid")
    _run(
        "CREATE POLICY tenant_categories_salon_public_select ON platform.tenant_categories"
        " FOR SELECT TO salon_public USING (active)"
    )
    _run(f"GRANT SELECT {COLUMNS} ON platform.tenant_categories TO salon_public")


def downgrade() -> None:
    _run(f"REVOKE SELECT {COLUMNS} ON platform.tenant_categories FROM salon_public")
    _run("DROP POLICY tenant_categories_salon_public_select ON platform.tenant_categories")
    _run("ALTER TABLE platform.tenant_categories DROP COLUMN image_upload_id")
