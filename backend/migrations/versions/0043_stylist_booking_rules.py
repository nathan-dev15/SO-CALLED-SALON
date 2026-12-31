"""Booking rules of a stylist, services a stylist does not perform, and the salon's switch that
lets stylists edit their own hours and leave.

No rules row means a 15 minute interval, 60 minutes' notice and appointments accepted; no
exclusion means every service. So nothing changes until an owner saves something. With the switch
off, restrictive policies stop the stylist's writes: a refused insert is an error, a refused
update or delete matches no row. The CHECK constraints and policies live here; autogenerate does
not compare them.

Revision ID: 0043
Revises: 0042
"""

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

TABLES = {
    "stylist_booking_rules": """
    CREATE TABLE salon.stylist_booking_rules (
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        slot_interval_minutes integer NOT NULL DEFAULT 15,
        advance_notice_minutes integer NOT NULL DEFAULT 60,
        accepts_bookings boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_booking_rules_pkey PRIMARY KEY (tenant_id, stylist_id),
        CONSTRAINT stylist_booking_rules_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_booking_rules_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT stylist_booking_rules_slot_interval CHECK (
            slot_interval_minutes IN (5, 10, 15, 20, 30, 60)),
        CONSTRAINT stylist_booking_rules_advance_notice CHECK (
            advance_notice_minutes IN (0, 5, 10, 15, 30, 60, 120))
    )
    """,
    "stylist_service_exclusions": """
    CREATE TABLE salon.stylist_service_exclusions (
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        service_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_service_exclusions_pkey
            PRIMARY KEY (tenant_id, stylist_id, service_id),
        CONSTRAINT stylist_service_exclusions_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_service_exclusions_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT stylist_service_exclusions_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id)
    )
    """,
}
INDEX = (
    "CREATE INDEX stylist_service_exclusions_service_id_idx"
    " ON salon.stylist_service_exclusions (tenant_id, service_id)"
)

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_ROWS = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"

# Commands of the owner. Rules are changed in place; exclusions are added and removed.
OWNER_COMMANDS = {
    "stylist_booking_rules": ("SELECT", "INSERT", "UPDATE"),
    "stylist_service_exclusions": ("SELECT", "INSERT", "DELETE"),
}

GRANTS = (
    "SELECT ON salon.stylist_booking_rules TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT ON salon.stylist_booking_rules TO salon_tenant",
    "UPDATE (slot_interval_minutes, advance_notice_minutes, accepts_bookings)"
    " ON salon.stylist_booking_rules TO salon_tenant",
    "SELECT ON salon.stylist_service_exclusions TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT, DELETE ON salon.stylist_service_exclusions TO salon_tenant",
    "UPDATE (stylists_can_edit) ON salon.tenants TO salon_tenant",
)

# The stylist's own tables that the switch closes to them.
SWITCHED = ("stylist_hours", "stylist_days_off")


def _policies(table: str):
    """(role, command, USING, WITH CHECK)."""
    bookable = (
        f"salon.is_bookable_tenant({table}.tenant_id) AND EXISTS (SELECT 1 FROM"
        f" salon.stylists s WHERE s.tenant_id = {table}.tenant_id"
        f" AND s.id = {table}.stylist_id AND s.active)"
    )
    yield "salon_customer", "SELECT", bookable, None
    yield "salon_platform", "SELECT", "true", None
    yield "salon_stylist", "SELECT", OWN_ROWS, None
    for command in OWNER_COMMANDS[table]:
        using = None if command == "INSERT" else OWN_TENANT
        check = OWN_TENANT if command in ("INSERT", "UPDATE") else None
        yield "salon_tenant", command, using, check


def _can_edit(table: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM salon.tenants t WHERE t.id = {table}.tenant_id"
        " AND t.stylists_can_edit)"
    )


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _policy(name: str, table: str, kind: str, command: str, role: str, using, check) -> None:
    statement = f"CREATE POLICY {name} ON salon.{table}{kind} FOR {command} TO {role}"
    if using:
        statement += f" USING ({using})"
    if check:
        statement += f" WITH CHECK ({check})"
    _run(statement)


def upgrade() -> None:
    # ALTER TABLE takes an exclusive lock on salon.tenants: give up rather than queue for it.
    _run("SET LOCAL lock_timeout = '5s'")
    _run("ALTER TABLE salon.tenants ADD COLUMN stylists_can_edit boolean NOT NULL DEFAULT true")
    for table, create in TABLES.items():
        _run(create)
        _run(f"ALTER TABLE salon.{table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE salon.{table} FORCE ROW LEVEL SECURITY")
        for role, command, using, check in _policies(table):
            name = f"{table}_{role}_{command.lower()}"
            _policy(name, table, "", command, role, using, check)
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON salon.stylist_booking_rules"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _run(INDEX)
    for grant in GRANTS:
        _run(f"GRANT {grant}")
    for table in SWITCHED:
        allowed = _can_edit(table)
        for command in ("INSERT", "UPDATE", "DELETE"):
            _policy(
                f"{table}_salon_stylist_{command.lower()}_switch",
                table,
                " AS RESTRICTIVE",
                command,
                "salon_stylist",
                None if command == "INSERT" else allowed,
                None if command == "DELETE" else allowed,
            )


def downgrade() -> None:
    for table in SWITCHED:
        for command in ("insert", "update", "delete"):
            _run(f"DROP POLICY {table}_salon_stylist_{command}_switch ON salon.{table}")
    for table in reversed(TABLES):
        _run(f"DROP TABLE salon.{table}")
    _run("REVOKE UPDATE (stylists_can_edit) ON salon.tenants FROM salon_tenant")
    _run("ALTER TABLE salon.tenants DROP COLUMN stylists_can_edit")
