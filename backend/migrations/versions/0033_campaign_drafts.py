"""Growth and campaign drafts: referral, sponsored placement, service package. Drafts only:
nothing is sent, sold or rewarded.

`config` is a JSON object whose keys depend on `kind`; the API validates them.

Revision ID: 0033
Revises: 0032
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

TABLE = """
    CREATE TABLE platform.campaign_drafts (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        kind text NOT NULL,
        name text NOT NULL,
        config jsonb NOT NULL DEFAULT '{}'::jsonb,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT campaign_drafts_pkey PRIMARY KEY (id),
        CONSTRAINT campaign_drafts_kind CHECK (kind IN ('referral', 'sponsored', 'package')),
        CONSTRAINT campaign_drafts_name CHECK (char_length(name) BETWEEN 1 AND 120),
        CONSTRAINT campaign_drafts_config CHECK (jsonb_typeof(config) = 'object')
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
        "INSERT INTO platform.campaign_drafts (kind, name, config) VALUES"
        " ('referral', 'Referral policy',"
        """ '{"referrer_points": 500, "friend_points": 500, "invite_limit": 50}')"""
    )
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.campaign_drafts"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _secure("platform.campaign_drafts", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "INSERT", None, "true"),
        ("salon_platform", "UPDATE", "true", "true"),
        ("salon_platform", "DELETE", "true", None),
    ))
    _run("GRANT SELECT, INSERT, DELETE ON platform.campaign_drafts TO salon_platform")
    _run("GRANT UPDATE (kind, name, config) ON platform.campaign_drafts TO salon_platform")


def downgrade() -> None:
    _run("DROP TABLE platform.campaign_drafts")
