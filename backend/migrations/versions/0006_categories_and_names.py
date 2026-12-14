"""The five categories, and limits on the names of salons and their catalogue.

Names are 1 to 120 characters. Two branches, or two services, of one business cannot share a
name, ignoring case; a deactivated one keeps its name. Salons may share a name.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# The names the marketplace accepts (design F11).
CATEGORIES = (
    ("Hair", "Cuts, styling, colouring and hair treatments"),
    ("Skin", "Facials, clean-ups and skin care"),
    ("Nails", "Manicure, pedicure and nail art"),
    ("Spa", "Massage, body treatments and relaxation"),
    ("Grooming", "Shaving, beard care, waxing and threading"),
)

# (table, constraint, column)
NAME_CHECKS = (
    ("salon.tenants", "tenants_name_length", "name"),
    ("salon.branches", "branches_name_length", "name"),
    ("salon.services", "services_name_length", "name"),
    ("salon.stylists", "stylists_display_name_length", "display_name"),
    ("platform.categories", "categories_name_length", "name"),
)
# (index, table)
UNIQUE_NAMES = (
    ("branches_tenant_id_name_key", "salon.branches"),
    ("services_tenant_id_name_key", "salon.services"),
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for table, name, column in NAME_CHECKS:
        _run(
            f"ALTER TABLE {table} ADD CONSTRAINT {name}"
            f" CHECK (char_length({column}) BETWEEN 1 AND 120)"
        )
    for name, table in UNIQUE_NAMES:
        _run(f"CREATE UNIQUE INDEX {name} ON {table} (tenant_id, lower(name))")

    # Forced row security binds salon_owner too: policies for the length of the seed.
    _run(
        "CREATE POLICY categories_seed ON platform.categories TO salon_owner"
        " USING (true) WITH CHECK (true)"
    )
    for name, description in CATEGORIES:
        # A category of that name may exist already (test data, or a downgrade and upgrade).
        _run(
            "INSERT INTO platform.categories (name, description)"
            f" VALUES ('{name}', '{description}') ON CONFLICT DO NOTHING"
        )
        _run(
            f"UPDATE platform.categories SET description = '{description}'"
            f" WHERE lower(name) = lower('{name}') AND description = ''"
        )
    _run("DROP POLICY categories_seed ON platform.categories")


def downgrade() -> None:
    # The categories stay: services may refer to them, and the upgrade accepts them again.
    for name, table in UNIQUE_NAMES:
        _run(f"DROP INDEX {table.split('.')[0]}.{name}")
    for table, name, _column in NAME_CHECKS:
        _run(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
