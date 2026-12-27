"""Reward policy: joining points and redemption limits. Configuration only: no points are granted.

`max_redemption` is in points, per booking; `point_value` is rupees per point. At most one policy
is active. To activate another, retire or redraft the current one first, in the same transaction.

Revision ID: 0030
Revises: 0029
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

TABLE = """
    CREATE TABLE platform.reward_policies (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        joining_points integer NOT NULL,
        max_redemption integer NOT NULL,
        point_value numeric(10,2) NOT NULL,
        validity_days integer NOT NULL,
        status text NOT NULL DEFAULT 'draft',
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT reward_policies_pkey PRIMARY KEY (id),
        CONSTRAINT reward_policies_joining_points CHECK (joining_points >= 0),
        CONSTRAINT reward_policies_max_redemption CHECK (max_redemption >= 0),
        CONSTRAINT reward_policies_point_value CHECK (point_value > 0),
        CONSTRAINT reward_policies_validity_days CHECK (validity_days > 0),
        CONSTRAINT reward_policies_status CHECK (status IN ('draft', 'active', 'retired'))
    )
"""

ONE_ACTIVE = (
    "CREATE UNIQUE INDEX reward_policies_one_active_key ON platform.reward_policies (status)"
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
        "INSERT INTO platform.reward_policies"
        " (joining_points, max_redemption, point_value, validity_days, status)"
        " VALUES (250, 10, 1, 90, 'active')"
    )
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.reward_policies"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _secure("platform.reward_policies", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "INSERT", None, "true"),
        ("salon_platform", "UPDATE", "true", "true"),
        # Only a draft can be deleted.
        ("salon_platform", "DELETE", "status = 'draft'", None),
    ))
    _run("GRANT SELECT, INSERT, DELETE ON platform.reward_policies TO salon_platform")
    _run(
        "GRANT UPDATE (joining_points, max_redemption, point_value, validity_days, status)"
        " ON platform.reward_policies TO salon_platform"
    )


def downgrade() -> None:
    _run("DROP TABLE platform.reward_policies")
