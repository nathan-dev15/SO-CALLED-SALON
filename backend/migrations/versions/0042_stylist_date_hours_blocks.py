"""A stylist's hours for single dates and blocks of part of a day; customers lose leave reasons.

Any `stylist_date_hours` row for a date replaces the weekly and salon hours of that date. A block
over several dates is one row per date with one `group_id`. A closed date stays leave
(`stylist_days_off`). Customers read both tables and leave to offer and confirm bookings, but
never a reason. The exclusion constraints and policies live here; autogenerate does not compare
them.

Revision ID: 0042
Revises: 0041
"""

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def _table(name: str, extra_columns: str = "", extra_constraints: str = "") -> str:
    # tenant_id is in the exclusion so that an overlap can never be reported across tenants.
    return f"""
    CREATE TABLE salon.{name} (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        on_date date NOT NULL,
        start_minute integer NOT NULL,
        end_minute integer NOT NULL,{extra_columns}
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT {name}_pkey PRIMARY KEY (id),
        CONSTRAINT {name}_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT {name}_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT {name}_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT {name}_minutes CHECK (
            start_minute >= 0 AND start_minute < end_minute AND end_minute <= 1440),
        {extra_constraints}
        CONSTRAINT {name}_no_overlap_excl EXCLUDE USING gist (
            tenant_id WITH =, stylist_id WITH =, on_date WITH =,
            int4range(start_minute, end_minute) WITH &&)
    )
    """


TABLES = {
    "stylist_date_hours": _table("stylist_date_hours"),
    "stylist_time_blocks": _table(
        "stylist_time_blocks",
        """
        group_id uuid NOT NULL,
        reason varchar(80) NOT NULL DEFAULT '',""",
        # The same block is recognised by its trimmed reason.
        "CONSTRAINT stylist_time_blocks_reason_trimmed CHECK"
        " (reason = btrim(reason, E' \\t\\n\\r\\f\\x0B')),",
    ),
}
# What the owner may change on an existing row.
UPDATABLE = {
    "stylist_date_hours": "start_minute, end_minute",
    "stylist_time_blocks": "start_minute, end_minute, reason",
}
# What a customer may read.
CUSTOMER_COLUMNS = {
    "stylist_date_hours": None,  # the whole table
    "stylist_time_blocks": "id, tenant_id, stylist_id, on_date, start_minute, end_minute",
}

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_ROWS = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"


def _policies(table: str):
    """(role, command, USING, WITH CHECK)."""
    # What a customer may use: an active stylist of a salon that can be booked.
    bookable = (
        f"salon.is_bookable_tenant({table}.tenant_id) AND EXISTS (SELECT 1 FROM"
        f" salon.stylists s WHERE s.tenant_id = {table}.tenant_id"
        f" AND s.id = {table}.stylist_id AND s.active)"
    )
    return (
        ("salon_customer", "SELECT", bookable, None),
        ("salon_platform", "SELECT", "true", None),
        ("salon_stylist", "SELECT", OWN_ROWS, None),
        ("salon_tenant", "SELECT", OWN_TENANT, None),
        ("salon_tenant", "INSERT", None, OWN_TENANT),
        ("salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT),
        ("salon_tenant", "DELETE", OWN_TENANT, None),
    )


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for table, create in TABLES.items():
        _run(create)
        _run(
            f"CREATE TRIGGER set_updated_at BEFORE UPDATE ON salon.{table}"
            " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
        )
        _run(f"ALTER TABLE salon.{table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE salon.{table} FORCE ROW LEVEL SECURITY")
        for role, command, using, check in _policies(table):
            statement = (
                f"CREATE POLICY {table}_{role}_{command.lower()} ON salon.{table}"
                f" FOR {command} TO {role}"
            )
            if using:
                statement += f" USING ({using})"
            if check:
                statement += f" WITH CHECK ({check})"
            _run(statement)
        _run(f"GRANT SELECT ON salon.{table} TO salon_tenant, salon_stylist, salon_platform")
        _run(f"GRANT INSERT, DELETE ON salon.{table} TO salon_tenant")
        _run(f"GRANT UPDATE ({UPDATABLE[table]}) ON salon.{table} TO salon_tenant")
        columns = CUSTOMER_COLUMNS[table]
        select = f"SELECT ({columns})" if columns else "SELECT"
        _run(f"GRANT {select} ON salon.{table} TO salon_customer")
    # 0009 let customers read the whole table, the reason included.
    _run("REVOKE SELECT ON salon.stylist_days_off FROM salon_customer")
    _run(
        "GRANT SELECT (id, tenant_id, stylist_id, on_date) ON salon.stylist_days_off"
        " TO salon_customer"
    )


def downgrade() -> None:
    _run("REVOKE SELECT ON salon.stylist_days_off FROM salon_customer")
    _run("GRANT SELECT ON salon.stylist_days_off TO salon_customer")
    for table in reversed(TABLES):
        _run(f"DROP TABLE salon.{table}")
