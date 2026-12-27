"""Platform offers and promotions as Super Admin lists them. Text only: nothing is applied
to a booking.

Not `marketing.offers` (0022), which holds priced, dated discounts for a future offer engine.

Revision ID: 0032
Revises: 0031
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

TABLE = """
    CREATE TABLE platform.offers (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        name text NOT NULL,
        eligibility text NOT NULL,
        benefit text NOT NULL,
        status text NOT NULL DEFAULT 'draft',
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT offers_pkey PRIMARY KEY (id),
        CONSTRAINT offers_name CHECK (char_length(name) BETWEEN 1 AND 120),
        CONSTRAINT offers_eligibility CHECK (char_length(eligibility) BETWEEN 1 AND 255),
        CONSTRAINT offers_benefit CHECK (char_length(benefit) BETWEEN 1 AND 255),
        CONSTRAINT offers_status CHECK (status IN ('draft', 'active'))
    )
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
    _run(TABLE)
    # Seeded before row security is forced, which binds salon_owner too.
    _run(
        "INSERT INTO platform.offers (name, eligibility, benefit, status) VALUES"
        " ('Launch waiver', 'All marketplace bookings', '100% fee waiver', 'active'),"
        " ('Welcome rewards', 'Verified customers', '250 points', 'active'),"
        " ('Pongal offer', 'Chennai', '₹10 off', 'draft')"
    )
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.offers"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _secure("platform.offers", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "INSERT", None, "true"),
        ("salon_platform", "UPDATE", "true", "true"),
        # Only a draft can be deleted.
        ("salon_platform", "DELETE", "status = 'draft'", None),
    ))
    _run("GRANT SELECT, INSERT, DELETE ON platform.offers TO salon_platform")
    _run(
        "GRANT UPDATE (name, eligibility, benefit, status)"
        " ON platform.offers TO salon_platform"
    )


def downgrade() -> None:
    _run("DROP TABLE platform.offers")
