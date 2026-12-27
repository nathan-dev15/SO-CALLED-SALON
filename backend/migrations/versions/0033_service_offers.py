"""A salon's own service offers, which Super Admin lists and blocks or unblocks.

Tenant owned. Super Admin changes `status` only. The salon may read its rows; it gets no write
grant until an owner screen exists, and must never get one on `status`.

Revision ID: 0033
Revises: 0032
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

TABLE = """
    CREATE TABLE salon.service_offers (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        name text NOT NULL,
        services text NOT NULL,
        offer_price numeric(10,2) NOT NULL,
        starts_on date NOT NULL,
        ends_on date NOT NULL,
        status text NOT NULL DEFAULT 'active',
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT service_offers_pkey PRIMARY KEY (id),
        CONSTRAINT service_offers_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT service_offers_name CHECK (char_length(name) BETWEEN 1 AND 120),
        CONSTRAINT service_offers_services CHECK (char_length(services) BETWEEN 1 AND 500),
        CONSTRAINT service_offers_offer_price CHECK (offer_price >= 0),
        CONSTRAINT service_offers_validity CHECK (starts_on <= ends_on),
        CONSTRAINT service_offers_status CHECK (status IN ('active', 'blocked'))
    )
"""

INDEXES = (
    "CREATE INDEX service_offers_tenant_id_idx ON salon.service_offers (tenant_id)",
)

OWN_TENANT = "tenant_id = app.current_tenant_id()"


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
    for statement in INDEXES:
        _run(statement)
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON salon.service_offers"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _secure("salon.service_offers", (
        ("salon_tenant", "SELECT", OWN_TENANT, None),
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "UPDATE", "true", "true"),
    ))
    _run("GRANT SELECT ON salon.service_offers TO salon_tenant, salon_platform")
    _run("GRANT UPDATE (status) ON salon.service_offers TO salon_platform")


def downgrade() -> None:
    _run("DROP TABLE salon.service_offers")
