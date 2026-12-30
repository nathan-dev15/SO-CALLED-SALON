"""Logo, banner and chairs of a salon, and what its owner may change on the shop profile.

The owner's row policies from 0003 already limit every new grant to their own tenant. The CHECK
constraint, the grants and the policy live here; autogenerate does not compare them.

Revision ID: 0041
Revises: 0040
"""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

# (privilege and columns, table, role)
GRANTS = (
    ("UPDATE (logo_upload_id, banner_upload_id, chairs, category_id)",
     "salon.tenants", "salon_tenant"),
    ("UPDATE (state, postal_code)", "salon.branches", "salon_tenant"),
    ("SELECT (id, name, active, position)", "platform.tenant_categories", "salon_tenant"),
    ("SELECT (logo_upload_id, banner_upload_id)", "salon.tenants", "salon_public"),
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    # No foreign key on the images, like identity.users.avatar_upload_id. 0 chairs = not stated.
    _run(
        "ALTER TABLE salon.tenants ADD COLUMN logo_upload_id uuid,"
        " ADD COLUMN banner_upload_id uuid,"
        " ADD COLUMN chairs integer NOT NULL DEFAULT 0,"
        " ADD CONSTRAINT tenants_chairs CHECK (chairs BETWEEN 0 AND 200)"
    )
    # Retired categories too: a salon keeps the one it has until the owner changes it.
    _run(
        "CREATE POLICY tenant_categories_salon_tenant_select ON platform.tenant_categories"
        " FOR SELECT TO salon_tenant USING (true)"
    )
    for privilege, table, role in GRANTS:
        _run(f"GRANT {privilege} ON {table} TO {role}")


def downgrade() -> None:
    for privilege, table, role in reversed(GRANTS):
        _run(f"REVOKE {privilege} ON {table} FROM {role}")
    _run("DROP POLICY tenant_categories_salon_tenant_select ON platform.tenant_categories")
    _run(
        "ALTER TABLE salon.tenants DROP COLUMN chairs, DROP COLUMN banner_upload_id,"
        " DROP COLUMN logo_upload_id"
    )
