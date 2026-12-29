"""GST service codes the Super Admin keeps, and the optional link from a service category.

Configuration only: nothing is taxed, calculated or charged. The CHECK constraints and the
row-security policies live here; autogenerate does not compare them.

Revision ID: 0040
Revises: 0039
"""

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

CODES = """
    CREATE TABLE platform.gst_codes (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        code text NOT NULL,
        name text NOT NULL,
        description text NOT NULL DEFAULT '',
        rate numeric(5,2) NOT NULL,
        itc_allowed boolean NOT NULL,
        used_for text NOT NULL,
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT gst_codes_pkey PRIMARY KEY (id),
        CONSTRAINT gst_codes_code_key UNIQUE (code),
        CONSTRAINT gst_codes_code CHECK (code ~ '^[0-9]{6}$'),
        CONSTRAINT gst_codes_rate CHECK (rate >= 0 AND rate <= 100),
        CONSTRAINT gst_codes_used_for CHECK (used_for IN ('salon_service', 'platform_fee'))
    )
"""

# The accountant confirms the codes and rates; these are a starting point (design note).
SEED = """
    INSERT INTO platform.gst_codes (code, name, rate, itc_allowed, used_for) VALUES
        ('999721', 'Hairdressing and barber services', 5, false, 'salon_service'),
        ('999722', 'Cosmetic treatment, manicuring and pedicuring', 5, false, 'salon_service'),
        ('999723', 'Physical well-being services (spa, massage, steam)', 5, false, 'salon_service'),
        ('999729', 'Other beauty treatment services', 5, false, 'salon_service'),
        ('998314', 'Information technology design and development (SaaS / platform fees)',
            18, true, 'platform_fee'),
        ('998315', 'Hosting and IT infrastructure provisioning', 18, true, 'platform_fee')
"""


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _secure(table: str, policies: tuple) -> None:
    name = table.split(".")[1]
    _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for role, command, using, check in policies:
        statement = f"CREATE POLICY {name}_{role}_{command.lower()} ON {table}"
        statement += f" FOR {command} TO {role}"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)


def upgrade() -> None:
    _run(CODES)
    # Seeded before row security is forced, which binds salon_platform too.
    _run(SEED)
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.gst_codes"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _secure("platform.gst_codes", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "INSERT", None, "true"),
        ("salon_platform", "UPDATE", "true", "true"),
        ("salon_platform", "DELETE", "true", None),
    ))
    _run("GRANT SELECT, INSERT, DELETE ON platform.gst_codes TO salon_platform")
    _run(
        "GRANT UPDATE (code, name, description, rate, itc_allowed, used_for, active)"
        " ON platform.gst_codes TO salon_platform"
    )
    # A category may point at a code; a code a category uses cannot be deleted (RESTRICT).
    _run(
        "ALTER TABLE platform.categories ADD COLUMN gst_code_id uuid"
        " REFERENCES platform.gst_codes (id) ON DELETE RESTRICT"
    )
    _run("GRANT UPDATE (gst_code_id) ON platform.categories TO salon_platform")


def downgrade() -> None:
    _run("ALTER TABLE platform.categories DROP COLUMN gst_code_id")
    _run("DROP TABLE platform.gst_codes")
