"""Platform fee slabs and the launch waiver. Configuration only: nothing is charged.

A slab runs from `from_amount` up to the next slab's `from_amount`, so only the lower bound is
stored. The slab that starts at 0 can be neither deleted (policy) nor moved (trigger): without
it a small amount would have no fee at all.

Revision ID: 0029
Revises: 0028
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

SLABS = """
    CREATE TABLE platform.fee_slabs (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        from_amount numeric(10,2) NOT NULL,
        fee numeric(10,2) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fee_slabs_pkey PRIMARY KEY (id),
        CONSTRAINT fee_slabs_from_amount_key UNIQUE (from_amount),
        CONSTRAINT fee_slabs_from_amount CHECK (from_amount >= 0),
        CONSTRAINT fee_slabs_fee CHECK (fee >= 0)
    )
"""

# One row, like platform.settings.
SETTINGS = """
    CREATE TABLE platform.fee_settings (
        id text NOT NULL DEFAULT 'platform',
        launch_waiver boolean NOT NULL DEFAULT true,
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fee_settings_pkey PRIMARY KEY (id),
        CONSTRAINT fee_settings_singleton CHECK (id = 'platform')
    )
"""

KEEP_ZERO_SLAB = """
    CREATE FUNCTION platform.keep_zero_fee_slab() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp
    AS $$
    BEGIN
        IF OLD.from_amount = 0 AND NEW.from_amount <> 0 THEN
            RAISE EXCEPTION 'the slab that starts at 0 cannot be moved'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END $$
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
    _run(SLABS)
    _run(SETTINGS)
    # Seeded before row security is forced, which binds salon_owner too.
    _run(
        "INSERT INTO platform.fee_slabs (from_amount, fee)"
        " VALUES (0, 30), (200, 40), (500, 50)"
    )
    _run("INSERT INTO platform.fee_settings DEFAULT VALUES")
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.fee_slabs"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.fee_settings"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _run(KEEP_ZERO_SLAB)
    _run("REVOKE EXECUTE ON FUNCTION platform.keep_zero_fee_slab() FROM PUBLIC")
    _run(
        "CREATE TRIGGER fee_slabs_keep_zero BEFORE UPDATE ON platform.fee_slabs"
        " FOR EACH ROW EXECUTE FUNCTION platform.keep_zero_fee_slab()"
    )
    _secure("platform.fee_slabs", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "INSERT", None, "true"),
        ("salon_platform", "UPDATE", "true", "true"),
        ("salon_platform", "DELETE", "from_amount > 0", None),
    ))
    _secure("platform.fee_settings", (
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "UPDATE", "true", "true"),
    ))
    _run("GRANT SELECT, INSERT, DELETE ON platform.fee_slabs TO salon_platform")
    _run("GRANT UPDATE (from_amount, fee) ON platform.fee_slabs TO salon_platform")
    _run("GRANT SELECT ON platform.fee_settings TO salon_platform")
    _run("GRANT UPDATE (launch_waiver) ON platform.fee_settings TO salon_platform")


def downgrade() -> None:
    _run("DROP TABLE platform.fee_settings")
    _run("DROP TABLE platform.fee_slabs")
    _run("DROP FUNCTION platform.keep_zero_fee_slab()")
