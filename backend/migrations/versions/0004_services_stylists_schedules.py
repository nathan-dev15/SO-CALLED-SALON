"""Services, stylists, stylist branches, working and stylist hours and closures.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_HOURS_CHECKS = """
        CONSTRAINT {table}_weekday CHECK (weekday BETWEEN 1 AND 7),
        CONSTRAINT {table}_minutes CHECK (
            start_minute >= 0 AND start_minute < end_minute AND end_minute <= 1440)"""

TABLES = (
    """
    CREATE TABLE salon.services (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        category_id uuid,
        name text NOT NULL,
        price numeric(10,2) NOT NULL,
        duration_minutes integer NOT NULL,
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT services_pkey PRIMARY KEY (id),
        CONSTRAINT services_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT services_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        CONSTRAINT services_category_id_fkey FOREIGN KEY (category_id)
            REFERENCES platform.categories (id),
        CONSTRAINT services_price CHECK (price >= 0),
        CONSTRAINT services_duration CHECK (duration_minutes BETWEEN 1 AND 1440)
    )
    """,
    "CREATE INDEX services_category_id_idx ON salon.services (category_id)",
    """
    CREATE TABLE salon.stylists (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        membership_id uuid NOT NULL,
        display_name text NOT NULL,
        phone text NOT NULL DEFAULT '',
        specialty text NOT NULL DEFAULT '',
        bio text NOT NULL DEFAULT '',
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylists_pkey PRIMARY KEY (id),
        CONSTRAINT stylists_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT stylists_membership_key UNIQUE (tenant_id, membership_id),
        CONSTRAINT stylists_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        CONSTRAINT stylists_membership_id_fkey FOREIGN KEY (tenant_id, membership_id)
            REFERENCES salon.memberships (tenant_id, id)
    )
    """,
    """
    CREATE TABLE salon.stylist_branches (
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        branch_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_branches_pkey PRIMARY KEY (tenant_id, stylist_id, branch_id),
        CONSTRAINT stylist_branches_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_branches_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT stylist_branches_branch_id_fkey FOREIGN KEY (tenant_id, branch_id)
            REFERENCES salon.branches (tenant_id, id)
    )
    """,
    "CREATE INDEX stylist_branches_branch_id_idx ON salon.stylist_branches (tenant_id, branch_id)",
    f"""
    CREATE TABLE salon.working_hours (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        weekday smallint NOT NULL,
        start_minute integer NOT NULL,
        end_minute integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT working_hours_pkey PRIMARY KEY (id),
        CONSTRAINT working_hours_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT working_hours_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),{_HOURS_CHECKS.format(table="working_hours")},
        CONSTRAINT working_hours_no_overlap_excl EXCLUDE USING gist (
            tenant_id WITH =, weekday WITH =, int4range(start_minute, end_minute) WITH &&)
    )
    """,
    # tenant_id is in the exclusion so that an overlap can never be reported across tenants.
    f"""
    CREATE TABLE salon.stylist_hours (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        weekday smallint NOT NULL,
        start_minute integer NOT NULL,
        end_minute integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_hours_pkey PRIMARY KEY (id),
        CONSTRAINT stylist_hours_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT stylist_hours_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_hours_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),{_HOURS_CHECKS.format(table="stylist_hours")},
        CONSTRAINT stylist_hours_no_overlap_excl EXCLUDE USING gist (
            tenant_id WITH =, stylist_id WITH =, weekday WITH =,
            int4range(start_minute, end_minute) WITH &&)
    )
    """,
    "CREATE INDEX stylist_hours_stylist_id_idx ON salon.stylist_hours (tenant_id, stylist_id)",
    """
    CREATE TABLE salon.closures (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        on_date date NOT NULL,
        name text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT closures_pkey PRIMARY KEY (id),
        CONSTRAINT closures_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT closures_date_key UNIQUE (tenant_id, on_date),
        CONSTRAINT closures_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id)
    )
    """,
)

NEW_TABLES = (
    "salon.services",
    "salon.stylists",
    "salon.stylist_branches",
    "salon.working_hours",
    "salon.stylist_hours",
    "salon.closures",
)
UPDATED_AT = tuple(t for t in NEW_TABLES if t != "salon.stylist_branches")

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_STYLIST = f"{OWN_TENANT} AND id = app.current_stylist_id()"
OWN_ROWS = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"


def _published(table: str) -> str:
    """The tenant is visible to the calling role, which its tenants policy limits to listed."""
    return f"EXISTS (SELECT 1 FROM salon.tenants t WHERE t.id = {table}.tenant_id)"


def _visible_stylist(table: str) -> str:
    """The stylists policy of the calling role already requires active and published."""
    return f"EXISTS (SELECT 1 FROM salon.stylists s WHERE s.id = {table}.stylist_id)"


# What customers see until appointments exist. The public sees the same catalogue but no
# schedules (design 3.1).
PUBLIC_TABLES = ("services", "stylists", "stylist_branches")
PUBLISHED = {
    # A service without a category is not listed (design 2.2, Q2).
    "services": f"active AND category_id IS NOT NULL AND {_published('services')}",
    "stylists": f"active AND {_published('stylists')}",
    "stylist_branches": (
        f"{_visible_stylist('stylist_branches')} AND EXISTS"
        " (SELECT 1 FROM salon.branches b WHERE b.id = stylist_branches.branch_id)"
    ),
    "working_hours": _published("working_hours"),
    "stylist_hours": _visible_stylist("stylist_hours"),
    "closures": _published("closures"),
}

# table -> (USING for salon_stylist)
STYLIST_READS = {
    "services": OWN_TENANT,
    "stylists": OWN_STYLIST,  # own profile only (T5)
    "stylist_branches": OWN_ROWS,
    "working_hours": OWN_TENANT,
    "stylist_hours": OWN_ROWS,
    "closures": OWN_TENANT,
}

# Commands of the owner, each limited to the context tenant.
OWNER_COMMANDS = {
    "services": ("SELECT", "INSERT", "UPDATE"),
    "stylists": ("SELECT", "INSERT", "UPDATE"),
    "stylist_branches": ("SELECT", "INSERT", "DELETE"),
    "working_hours": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "stylist_hours": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "closures": ("SELECT", "INSERT", "UPDATE", "DELETE"),
}


def _policies():
    """(table, role, command, USING, WITH CHECK)."""
    for table, visible in PUBLISHED.items():
        if table in PUBLIC_TABLES:
            yield table, "salon_public", "SELECT", visible, None
        yield table, "salon_customer", "SELECT", visible, None
        yield table, "salon_platform", "SELECT", "true", None
        yield table, "salon_stylist", "SELECT", STYLIST_READS[table], None
        for command in OWNER_COMMANDS[table]:
            using = None if command == "INSERT" else OWN_TENANT
            check = OWN_TENANT if command in ("INSERT", "UPDATE") else None
            yield table, "salon_tenant", command, using, check
    yield "stylists", "salon_stylist", "UPDATE", OWN_STYLIST, OWN_STYLIST
    yield "stylist_hours", "salon_stylist", "INSERT", None, OWN_ROWS
    yield "stylist_hours", "salon_stylist", "UPDATE", OWN_ROWS, OWN_ROWS
    yield "stylist_hours", "salon_stylist", "DELETE", OWN_ROWS, None
    # Sign-in: the stylist id of an active membership. The column grant gives ids only.
    yield (
        "stylists", "salon_auth", "SELECT",
        "EXISTS (SELECT 1 FROM salon.memberships m WHERE m.id = stylists.membership_id"
        " AND m.tenant_id = stylists.tenant_id)",
        None,
    )


_ALL_READERS = "salon_tenant, salon_stylist, salon_customer, salon_platform"

GRANTS = (
    # services, stylists: deactivated, never deleted
    f"SELECT ON salon.services TO salon_public, {_ALL_READERS}",
    "INSERT ON salon.services TO salon_tenant",
    "UPDATE (category_id, name, price, duration_minutes, active) ON salon.services"
    " TO salon_tenant",
    "SELECT (id, tenant_id, display_name, specialty, bio, active) ON salon.stylists"
    " TO salon_public, salon_customer",
    "SELECT ON salon.stylists TO salon_tenant, salon_stylist, salon_platform",
    "SELECT (id, tenant_id, membership_id) ON salon.stylists TO salon_auth",
    "INSERT ON salon.stylists TO salon_tenant",
    "UPDATE (display_name, phone, specialty, bio, active) ON salon.stylists TO salon_tenant",
    "UPDATE (display_name, phone) ON salon.stylists TO salon_stylist",
    f"SELECT ON salon.stylist_branches TO salon_public, {_ALL_READERS}",
    "INSERT, DELETE ON salon.stylist_branches TO salon_tenant",
    # schedules
    f"SELECT ON salon.working_hours TO {_ALL_READERS}",
    "INSERT, DELETE ON salon.working_hours TO salon_tenant",
    "UPDATE (weekday, start_minute, end_minute) ON salon.working_hours TO salon_tenant",
    f"SELECT ON salon.stylist_hours TO {_ALL_READERS}",
    "INSERT, DELETE ON salon.stylist_hours TO salon_tenant, salon_stylist",
    "UPDATE (weekday, start_minute, end_minute) ON salon.stylist_hours"
    " TO salon_tenant, salon_stylist",
    f"SELECT ON salon.closures TO {_ALL_READERS}",
    "INSERT, DELETE ON salon.closures TO salon_tenant",
    "UPDATE (on_date, name) ON salon.closures TO salon_tenant",
)

# Policies that read another table; dropped first so the tables can be.
_CROSS_TABLE = (
    ("stylists", "salon_auth"),
    *((table, "salon_customer") for table in PUBLISHED),
    *((table, "salon_public") for table in PUBLIC_TABLES),
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in TABLES:
        _run(statement)
    for table in UPDATED_AT:
        _run(
            f"CREATE TRIGGER set_updated_at BEFORE UPDATE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
        )
    for table in NEW_TABLES:
        _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for table, role, command, using, check in _policies():
        statement = (
            f"CREATE POLICY {table}_{role}_{command.lower()} ON salon.{table}"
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
    for table, role in _CROSS_TABLE:
        _run(f"DROP POLICY {table}_{role}_select ON salon.{table}")
    for table in reversed(NEW_TABLES):
        _run(f"DROP TABLE {table}")
