"""Customer membership plans. Configuration only: nothing is sold and no credit is issued.

At most one plan is active. To activate another, retire or redraft the current one first, in the
same transaction.

Revision ID: 0031
Revises: 0030
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

TABLE = """
    CREATE TABLE platform.membership_plans (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        price numeric(10,2) NOT NULL,
        credit_value numeric(10,2) NOT NULL,
        duration_months integer NOT NULL,
        status text NOT NULL DEFAULT 'draft',
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT membership_plans_pkey PRIMARY KEY (id),
        CONSTRAINT membership_plans_price CHECK (price >= 0),
        CONSTRAINT membership_plans_credit_value CHECK (credit_value >= 0),
        CONSTRAINT membership_plans_duration_months CHECK (duration_months > 0),
        CONSTRAINT membership_plans_status CHECK (status IN ('draft', 'active', 'retired'))
    )
"""

ONE_ACTIVE = (
    "CREATE UNIQUE INDEX membership_plans_one_active_key ON platform.membership_plans (status)"
    " WHERE status = 'active'"
)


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
    _run(ONE_ACTIVE)
    # Seeded before row security is forced, which binds salon_owner too.
    _run(
        "INSERT INTO platform.membership_plans"
        " (price, credit_value, duration_months, status) VALUES (399, 500, 12, 'active')"
    )
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.membership_plans"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _secure("platform.membership_plans", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "INSERT", None, "true"),
        ("salon_platform", "UPDATE", "true", "true"),
        # Only a draft can be deleted.
        ("salon_platform", "DELETE", "status = 'draft'", None),
    ))
    _run("GRANT SELECT, INSERT, DELETE ON platform.membership_plans TO salon_platform")
    _run(
        "GRANT UPDATE (price, credit_value, duration_months, status)"
        " ON platform.membership_plans TO salon_platform"
    )


def downgrade() -> None:
    _run("DROP TABLE platform.membership_plans")
