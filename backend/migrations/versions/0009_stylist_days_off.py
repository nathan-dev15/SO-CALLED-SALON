"""A single day off for one stylist (D-018 rule 6).

One row is one calendar date in the branch's time zone (India: Asia/Kolkata). The stylist
has no slots on that date; their weekly hours and the salon's closures are unchanged. The
owner and the stylist manage the rows; customers read them so that slot queries can leave the
day out. Adding a day off over booked appointments is for the API to refuse under the
exclusive tenant lock, as for closures (design 4.5).

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TABLE = """
CREATE TABLE salon.stylist_days_off (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL,
    stylist_id uuid NOT NULL,
    on_date date NOT NULL,
    reason text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT stylist_days_off_pkey PRIMARY KEY (id),
    CONSTRAINT stylist_days_off_tenant_id_id_key UNIQUE (tenant_id, id),
    CONSTRAINT stylist_days_off_date_key UNIQUE (tenant_id, stylist_id, on_date),
    CONSTRAINT stylist_days_off_tenant_id_fkey FOREIGN KEY (tenant_id)
        REFERENCES salon.tenants (id),
    CONSTRAINT stylist_days_off_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
        REFERENCES salon.stylists (tenant_id, id)
)
"""

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_ROWS = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"
# What a customer may use: an active stylist of a salon that can be booked.
BOOKABLE = (
    "salon.is_bookable_tenant(stylist_days_off.tenant_id) AND EXISTS (SELECT 1 FROM"
    " salon.stylists s WHERE s.tenant_id = stylist_days_off.tenant_id"
    " AND s.id = stylist_days_off.stylist_id AND s.active)"
)

# (role, command, USING, WITH CHECK)
POLICIES = (
    ("salon_customer", "SELECT", BOOKABLE, None),
    ("salon_platform", "SELECT", "true", None),
    ("salon_tenant", "SELECT", OWN_TENANT, None),
    ("salon_tenant", "INSERT", None, OWN_TENANT),
    ("salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT),
    ("salon_tenant", "DELETE", OWN_TENANT, None),
    ("salon_stylist", "SELECT", OWN_ROWS, None),
    ("salon_stylist", "INSERT", None, OWN_ROWS),
    ("salon_stylist", "UPDATE", OWN_ROWS, OWN_ROWS),
    ("salon_stylist", "DELETE", OWN_ROWS, None),
)

GRANTS = (
    "SELECT ON salon.stylist_days_off TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT, DELETE ON salon.stylist_days_off TO salon_tenant, salon_stylist",
    "UPDATE (on_date, reason) ON salon.stylist_days_off TO salon_tenant, salon_stylist",
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run(TABLE)
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON salon.stylist_days_off"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _run("ALTER TABLE salon.stylist_days_off ENABLE ROW LEVEL SECURITY")
    _run("ALTER TABLE salon.stylist_days_off FORCE ROW LEVEL SECURITY")
    for role, command, using, check in POLICIES:
        statement = (
            f"CREATE POLICY stylist_days_off_{role}_{command.lower()} ON salon.stylist_days_off"
            f" FOR {command} TO {role}"
        )
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    _run("DROP TABLE salon.stylist_days_off")
