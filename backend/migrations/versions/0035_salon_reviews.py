"""Customer reviews of a salon, which Super Admin hides or restores.

Tenant owned. Super Admin changes `status` only, never the rating or the words. Nothing writes a
review yet: the customer flow will add its own grant and policy.

Revision ID: 0035
Revises: 0034
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

TABLE = """
    CREATE TABLE salon.reviews (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        customer_user_id uuid NOT NULL,
        rating integer NOT NULL,
        body text NOT NULL DEFAULT '',
        status text NOT NULL DEFAULT 'visible',
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT reviews_pkey PRIMARY KEY (id),
        CONSTRAINT reviews_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        CONSTRAINT reviews_customer_user_id_fkey FOREIGN KEY (customer_user_id)
            REFERENCES identity.users (id),
        CONSTRAINT reviews_rating CHECK (rating BETWEEN 1 AND 5),
        CONSTRAINT reviews_body CHECK (char_length(body) <= 2000),
        CONSTRAINT reviews_status CHECK (status IN ('visible', 'hidden'))
    )
"""

INDEXES = (
    "CREATE INDEX reviews_tenant_id_idx ON salon.reviews (tenant_id, created_at DESC)",
    "CREATE INDEX reviews_customer_user_id_idx ON salon.reviews (customer_user_id)",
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
    _secure("salon.reviews", (
        ("salon_tenant", "SELECT", OWN_TENANT, None),
        ("salon_platform", "SELECT", "true", None),
        ("salon_platform", "UPDATE", "true", "true"),
    ))
    _run("GRANT SELECT ON salon.reviews TO salon_tenant, salon_platform")
    _run("GRANT UPDATE (status) ON salon.reviews TO salon_platform")


def downgrade() -> None:
    _run("DROP TABLE salon.reviews")
