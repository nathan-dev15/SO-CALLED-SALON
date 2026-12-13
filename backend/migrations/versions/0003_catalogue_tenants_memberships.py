"""Categories, plans, tenants, memberships and branches, with row security and grants.

Also what 0002 had to leave out: foreign keys to tenants and memberships, the owner's view of
its members in `identity.users`, the worker's reads of tenants and branches, and the trigger
pair that keeps Super Admin accounts free of memberships.

Still to come with 0005: "linked to own appointments" for customers. The customer and public
catalogue policies ask whether the tenant row is visible to the caller, so a policy that makes
more tenants visible to customers also widens those, and must be written with that in mind.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = (
    """
    CREATE TABLE platform.categories (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        name text NOT NULL,
        description text NOT NULL DEFAULT '',
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT categories_pkey PRIMARY KEY (id)
    )
    """,
    "CREATE UNIQUE INDEX categories_name_key ON platform.categories (lower(name))",
    """
    CREATE TABLE platform.plans (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        name text NOT NULL,
        price numeric(10,2) NOT NULL,
        billing_interval text NOT NULL,
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT plans_pkey PRIMARY KEY (id),
        CONSTRAINT plans_price CHECK (price >= 0),
        CONSTRAINT plans_billing_interval CHECK (billing_interval IN ('monthly', 'yearly'))
    )
    """,
    """
    CREATE TABLE salon.tenants (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        name text NOT NULL,
        address text NOT NULL DEFAULT '',
        phone text NOT NULL DEFAULT '',
        description text NOT NULL DEFAULT '',
        approved_at timestamptz,
        plan_id uuid,
        subscription_status text NOT NULL DEFAULT 'trial',
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT tenants_pkey PRIMARY KEY (id),
        CONSTRAINT tenants_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES platform.plans (id),
        CONSTRAINT tenants_subscription_status CHECK (
            subscription_status IN ('trial', 'active', 'suspended'))
    )
    """,
    "CREATE INDEX tenants_plan_id_idx ON salon.tenants (plan_id)",
    """
    CREATE TABLE salon.memberships (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        user_id uuid NOT NULL,
        role text NOT NULL,
        status text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT memberships_pkey PRIMARY KEY (id),
        CONSTRAINT memberships_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT memberships_tenant_user_role_key UNIQUE (tenant_id, user_id, role),
        CONSTRAINT memberships_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT memberships_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id),
        CONSTRAINT memberships_role CHECK (role IN ('owner', 'stylist')),
        CONSTRAINT memberships_status CHECK (status IN ('invited', 'active', 'disabled')),
        -- One active business per person (A4); owner and stylist of the same one is allowed.
        CONSTRAINT memberships_one_active_business_excl
            EXCLUDE USING gist (user_id WITH =, tenant_id WITH <>) WHERE (status = 'active')
    )
    """,
    "CREATE UNIQUE INDEX memberships_one_owner_key ON salon.memberships (tenant_id)"
    " WHERE role = 'owner' AND status <> 'disabled'",
    "CREATE INDEX memberships_user_id_idx ON salon.memberships (user_id)",
    """
    CREATE TABLE salon.branches (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        name text NOT NULL,
        address text NOT NULL DEFAULT '',
        city text NOT NULL DEFAULT '',
        area text NOT NULL DEFAULT '',
        phone text NOT NULL DEFAULT '',
        description text NOT NULL DEFAULT '',
        location geography(Point,4326),
        timezone text NOT NULL DEFAULT 'Asia/Kolkata',
        is_primary boolean NOT NULL DEFAULT false,
        active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT branches_pkey PRIMARY KEY (id),
        CONSTRAINT branches_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT branches_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        -- Release 1 is India only (design 5).
        CONSTRAINT branches_timezone CHECK (timezone = 'Asia/Kolkata')
    )
    """,
    "CREATE UNIQUE INDEX branches_one_primary_key ON salon.branches (tenant_id)"
    " WHERE is_primary",
    "CREATE INDEX branches_location_gist ON salon.branches USING gist (location)",
    "CREATE INDEX branches_city_idx ON salon.branches (lower(city))",
)

NEW_TABLES = (
    "platform.categories",
    "platform.plans",
    "salon.tenants",
    "salon.memberships",
    "salon.branches",
)

# The columns 0002 created without a target. A session or token goes with its membership.
FOREIGN_KEYS = (
    (
        "identity.sessions",
        "sessions_membership_id_fkey",
        "(tenant_id, membership_id) REFERENCES salon.memberships (tenant_id, id)"
        " ON DELETE CASCADE",
    ),
    (
        "identity.one_time_tokens",
        "one_time_tokens_membership_id_fkey",
        "(membership_id) REFERENCES salon.memberships (id) ON DELETE CASCADE",
    ),
    ("audit.events", "events_tenant_id_fkey", "(tenant_id) REFERENCES salon.tenants (id)"),
    (
        "messaging.email_outbox",
        "email_outbox_tenant_id_fkey",
        "(tenant_id) REFERENCES salon.tenants (id)",
    ),
)
FOREIGN_KEY_INDEXES = (
    ("one_time_tokens_membership_id_idx", "identity.one_time_tokens", "membership_id"),
    ("email_outbox_tenant_id_idx", "messaging.email_outbox", "tenant_id"),
)

OWN_ID = "id = app.current_tenant_id()"
OWN_TENANT = "tenant_id = app.current_tenant_id()"
LISTED_TENANT = "approved_at IS NOT NULL AND subscription_status <> 'suspended'"
# The tenants policy of the calling role decides what "published" means.
PUBLISHED = "EXISTS (SELECT 1 FROM salon.tenants t WHERE t.id = branches.tenant_id)"

# (table, role, command, USING, WITH CHECK). Commands without a policy are refused.
POLICIES = (
    ("platform.categories", "salon_public", "SELECT", "active", None),
    ("platform.categories", "salon_customer", "SELECT", "active", None),
    ("platform.categories", "salon_tenant", "SELECT", "true", None),
    ("platform.categories", "salon_platform", "SELECT", "true", None),
    ("platform.categories", "salon_platform", "INSERT", None, "true"),
    ("platform.categories", "salon_platform", "UPDATE", "true", "true"),
    ("platform.plans", "salon_tenant", "SELECT",
     "EXISTS (SELECT 1 FROM salon.tenants t WHERE t.plan_id = plans.id"
     " AND t.id = app.current_tenant_id())", None),
    ("platform.plans", "salon_platform", "SELECT", "true", None),
    ("platform.plans", "salon_platform", "INSERT", None, "true"),
    ("platform.plans", "salon_platform", "UPDATE", "true", "true"),
    ("salon.tenants", "salon_public", "SELECT", LISTED_TENANT, None),
    ("salon.tenants", "salon_customer", "SELECT", LISTED_TENANT, None),
    ("salon.tenants", "salon_tenant", "SELECT", OWN_ID, None),
    ("salon.tenants", "salon_tenant", "UPDATE", OWN_ID, OWN_ID),
    ("salon.tenants", "salon_stylist", "SELECT", OWN_ID, None),
    ("salon.tenants", "salon_platform", "SELECT", "true", None),
    ("salon.tenants", "salon_platform", "INSERT", None, "true"),
    ("salon.tenants", "salon_platform", "UPDATE", "true", "true"),
    ("salon.tenants", "salon_worker", "SELECT", OWN_ID, None),
    ("salon.memberships", "salon_auth", "SELECT", "status = 'active'", None),
    ("salon.memberships", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("salon.memberships", "salon_tenant", "INSERT", None, OWN_TENANT),
    ("salon.memberships", "salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT),
    ("salon.memberships", "salon_platform", "SELECT", "true", None),
    ("salon.branches", "salon_public", "SELECT", f"active AND {PUBLISHED}", None),
    ("salon.branches", "salon_customer", "SELECT", f"active AND {PUBLISHED}", None),
    ("salon.branches", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("salon.branches", "salon_tenant", "INSERT", None, OWN_TENANT),
    ("salon.branches", "salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT),
    ("salon.branches", "salon_stylist", "SELECT", OWN_TENANT, None),
    ("salon.branches", "salon_platform", "SELECT", "true", None),
    ("salon.branches", "salon_platform", "INSERT", None, "true"),
    ("salon.branches", "salon_platform", "UPDATE", "true", "true"),
    ("salon.branches", "salon_worker", "SELECT", OWN_TENANT, None),
    ("identity.users", "salon_tenant", "SELECT",
     "EXISTS (SELECT 1 FROM salon.memberships m WHERE m.user_id = users.id"
     " AND m.tenant_id = app.current_tenant_id())", None),
)
# The users policy above belongs to 0002's table, so the downgrade drops it by name.
USERS_MEMBERS_POLICY = "users_salon_tenant_select_members"

# Restrictive: an owner adds and changes stylists only, and only by invitation (T11, SEC-04).
OWNER_LIMITS = (
    ("memberships_stylists_only_insert", "INSERT", None,
     "role = 'stylist' AND status = 'invited'"),
    ("memberships_stylists_only_update", "UPDATE", "role = 'stylist'", "role = 'stylist'"),
)

GRANTS = (
    "USAGE ON SCHEMA salon TO salon_public, salon_auth, salon_tenant, salon_stylist,"
    " salon_customer, salon_platform, salon_worker",
    "USAGE ON SCHEMA platform TO salon_public, salon_tenant, salon_customer, salon_platform",
    # categories and plans
    "SELECT ON platform.categories TO salon_public, salon_tenant, salon_customer,"
    " salon_platform",
    "INSERT ON platform.categories TO salon_platform",
    "UPDATE (name, description, active) ON platform.categories TO salon_platform",
    "SELECT ON platform.plans TO salon_tenant, salon_platform",
    "INSERT ON platform.plans TO salon_platform",
    "UPDATE (name, price, billing_interval, active) ON platform.plans TO salon_platform",
    # tenants: the owner never changes approval, plan or subscription status (IS-9)
    "SELECT (id, name, address, phone, description) ON salon.tenants TO salon_public,"
    " salon_customer",
    "SELECT ON salon.tenants TO salon_tenant, salon_stylist, salon_platform",
    "UPDATE (name, address, phone, description) ON salon.tenants TO salon_tenant",
    "INSERT ON salon.tenants TO salon_platform",
    "UPDATE (name, address, phone, description, approved_at, plan_id, subscription_status)"
    " ON salon.tenants TO salon_platform",
    "SELECT (id, name, address, phone) ON salon.tenants TO salon_worker",
    # memberships
    "SELECT ON salon.memberships TO salon_auth, salon_tenant, salon_platform",
    "INSERT ON salon.memberships TO salon_tenant",
    "UPDATE (status) ON salon.memberships TO salon_tenant",
    # branches: deactivated, never deleted
    "SELECT ON salon.branches TO salon_public, salon_customer, salon_tenant, salon_stylist,"
    " salon_platform",
    "INSERT ON salon.branches TO salon_tenant, salon_platform",
    "UPDATE (name, address, city, area, phone, description, location, timezone, is_primary,"
    " active) ON salon.branches TO salon_tenant",
    "UPDATE (name, address, city, area, phone, description) ON salon.branches"
    " TO salon_platform",
    "SELECT (id, tenant_id, name, address, city, area, phone, timezone) ON salon.branches"
    " TO salon_worker",
)

# Both directions of "a Super Admin account has no membership" (DI-13). The functions run as
# salon_owner because neither writer may read the other table; salon_owner is bound by forced
# row security, hence its own SELECT policy. The advisory lock stops two parallel
# transactions from each passing the other's check.
NO_ADMIN_MEMBERSHIP = """
CREATE FUNCTION salon.reject_platform_admin_membership() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('platform_admin:' || NEW.user_id::text, 0));
    IF identity.is_platform_admin(NEW.user_id) THEN
        RAISE EXCEPTION 'a platform admin account cannot have a membership'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END $$
"""
NO_MEMBER_ADMIN = """
CREATE FUNCTION identity.reject_member_as_platform_admin() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('platform_admin:' || NEW.user_id::text, 0));
    IF EXISTS (SELECT 1 FROM salon.memberships m WHERE m.user_id = NEW.user_id) THEN
        RAISE EXCEPTION 'an account with a membership cannot be a platform admin'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END $$
"""


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in TABLES:
        _run(statement)
    for table in NEW_TABLES:
        _run(
            f"CREATE TRIGGER set_updated_at BEFORE UPDATE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
        )
    # Added before the tables are secured: validation reads them as salon_owner.
    for table, name, definition in FOREIGN_KEYS:
        _run(f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY {definition}")
    for name, table, column in FOREIGN_KEY_INDEXES:
        _run(f"CREATE INDEX {name} ON {table} ({column})")

    _run(NO_ADMIN_MEMBERSHIP)
    _run(NO_MEMBER_ADMIN)
    _run(
        "CREATE TRIGGER memberships_no_platform_admin BEFORE INSERT OR UPDATE"
        " ON salon.memberships FOR EACH ROW"
        " EXECUTE FUNCTION salon.reject_platform_admin_membership()"
    )
    _run(
        "CREATE TRIGGER platform_admins_no_membership BEFORE INSERT OR UPDATE"
        " ON identity.platform_admins FOR EACH ROW"
        " EXECUTE FUNCTION identity.reject_member_as_platform_admin()"
    )
    _run(
        "CREATE POLICY memberships_salon_owner_select ON salon.memberships"
        " FOR SELECT TO salon_owner USING (true)"
    )

    for table in NEW_TABLES:
        _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for table, role, command, using, check in POLICIES:
        name = f"{table.split('.')[1]}_{role}_{command.lower()}"
        if table == "identity.users":
            name = USERS_MEMBERS_POLICY
        statement = f"CREATE POLICY {name} ON {table} FOR {command} TO {role}"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for name, command, using, check in OWNER_LIMITS:
        statement = (
            f"CREATE POLICY {name} ON salon.memberships AS RESTRICTIVE FOR {command}"
            " TO salon_tenant"
        )
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    # A database with data is not expected to be downgraded (design 8).
    _run(f"DROP POLICY {USERS_MEMBERS_POLICY} ON identity.users")
    _run("DROP TRIGGER platform_admins_no_membership ON identity.platform_admins")
    _run("DROP FUNCTION identity.reject_member_as_platform_admin()")
    for name, _table, _column in FOREIGN_KEY_INDEXES:
        _run(f"DROP INDEX {_table.split('.')[0]}.{name}")
    for table, name, _definition in FOREIGN_KEYS:
        _run(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
    # Policies that read another table go first, or that table cannot be dropped.
    _run("DROP POLICY plans_salon_tenant_select ON platform.plans")
    for role in ("salon_public", "salon_customer"):
        _run(f"DROP POLICY branches_{role}_select ON salon.branches")
    for table in reversed(NEW_TABLES):
        _run(f"DROP TABLE {table}")
    _run("DROP FUNCTION salon.reject_platform_admin_membership()")
    _run(
        "REVOKE USAGE ON SCHEMA salon FROM salon_public, salon_auth, salon_tenant,"
        " salon_stylist, salon_customer, salon_platform, salon_worker"
    )
    _run(
        "REVOKE USAGE ON SCHEMA platform FROM salon_public, salon_tenant, salon_customer,"
        " salon_platform"
    )
