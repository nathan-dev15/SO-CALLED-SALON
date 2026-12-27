"""Business types of tenants, kept by Super Admin, and the type of each business.

A business made before this has none until an administrator edits it.

Revision ID: 0038
Revises: 0037
"""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

NAMES = (
    "Unisex Salon", "Beauty Parlour (Ladies)", "Men''s Salon / Barber Shop", "Spa",
    "Massage Centre", "Makeup Artist (Solo)", "Bridal Makeup Studio", "Hair Stylist (Solo)",
    "Nail Studio", "Skin & Beauty Clinic", "Tattoo Studio", "Mehndi Artist", "Kids Salon",
    "Home Service Beautician", "Ayurveda & Wellness Centre", "Beauty Academy",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("""
        CREATE TABLE platform.tenant_categories (
            id uuid NOT NULL DEFAULT gen_random_uuid(),
            name text NOT NULL,
            position integer NOT NULL DEFAULT 0,
            active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT tenant_categories_pkey PRIMARY KEY (id),
            CONSTRAINT tenant_categories_name CHECK (char_length(name) BETWEEN 1 AND 60),
            CONSTRAINT tenant_categories_position CHECK (position BETWEEN 0 AND 9999)
        )
    """)
    _run(
        "CREATE UNIQUE INDEX tenant_categories_name_key"
        " ON platform.tenant_categories (lower(name))"
    )
    # Seeded before row security is forced, which binds salon_owner too.
    seed = ", ".join(f"('{name}', {(place + 1) * 10})" for place, name in enumerate(NAMES))
    _run(f"INSERT INTO platform.tenant_categories (name, position) VALUES {seed}")
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.tenant_categories"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _run("ALTER TABLE platform.tenant_categories ENABLE ROW LEVEL SECURITY")
    _run("ALTER TABLE platform.tenant_categories FORCE ROW LEVEL SECURITY")
    for command, clause in (
        ("select", "USING (true)"),
        ("insert", "WITH CHECK (true)"),
        ("update", "USING (true) WITH CHECK (true)"),
        ("delete", "USING (true)"),
    ):
        _run(
            f"CREATE POLICY tenant_categories_salon_platform_{command}"
            f" ON platform.tenant_categories FOR {command.upper()} TO salon_platform {clause}"
        )
    _run("GRANT SELECT, INSERT, UPDATE, DELETE ON platform.tenant_categories TO salon_platform")

    _run(
        "ALTER TABLE salon.tenants ADD COLUMN category_id uuid,"
        " ADD CONSTRAINT tenants_category_id_fkey FOREIGN KEY (category_id)"
        " REFERENCES platform.tenant_categories (id)"
    )
    _run("CREATE INDEX tenants_category_id_idx ON salon.tenants (category_id)")
    _run("GRANT UPDATE (category_id) ON salon.tenants TO salon_platform")


def downgrade() -> None:
    _run("ALTER TABLE salon.tenants DROP COLUMN category_id")
    _run("DROP TABLE platform.tenant_categories")
