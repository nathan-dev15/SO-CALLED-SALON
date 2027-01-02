"""Branch logins, branch logos, soft-deleted branches and one branch per stylist.

A branch account signs in with a User ID instead of an email address and works as the database
role `salon_branch`, which `python -m app.db.bootstrap` creates. It is granted only what the
branch portal reads and writes, each row limited to its own branch by `app.branch_id`.

Revision ID: 0047
Revises: 0046
"""

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

ROLES_OLD = "'CUSTOMER', 'TENANT_ADMIN', 'STYLIST', 'SUPER_ADMIN'"
ROLES_NEW = f"{ROLES_OLD}, 'BRANCH'"

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_BRANCH_ROW = f"{OWN_TENANT} AND branch_id = app.current_branch_id()"
# `stylist_branches` has a plain policy of its own, so these subqueries cannot recurse.
STYLIST_HERE = (
    "EXISTS (SELECT 1 FROM salon.stylist_branches sb WHERE sb.tenant_id = stylists.tenant_id"
    " AND sb.stylist_id = stylists.id AND sb.branch_id = app.current_branch_id())"
)
OWN_STYLIST_MEMBER = f"{OWN_TENANT} AND role = 'stylist'"
MEMBER_HERE = (
    f"{OWN_STYLIST_MEMBER} AND EXISTS (SELECT 1 FROM salon.stylists s"
    " WHERE s.tenant_id = memberships.tenant_id AND s.membership_id = memberships.id)"
)
INVITED = f"{OWN_STYLIST_MEMBER} AND status = 'invited' AND accepted_at IS NULL"

# (name, table, command, USING, WITH CHECK), all for salon_branch.
POLICIES = (
    ("branches_salon_branch_select", "salon.branches", "SELECT",
     f"{OWN_TENANT} AND id = app.current_branch_id()", None),
    ("stylist_branches_salon_branch_select", "salon.stylist_branches", "SELECT",
     OWN_BRANCH_ROW, None),
    ("stylist_branches_salon_branch_insert", "salon.stylist_branches", "INSERT",
     None, OWN_BRANCH_ROW),
    ("stylists_salon_branch_select", "salon.stylists", "SELECT",
     f"{OWN_TENANT} AND {STYLIST_HERE}", None),
    ("stylists_salon_branch_insert", "salon.stylists", "INSERT", None, OWN_TENANT),
    ("stylists_salon_branch_update", "salon.stylists", "UPDATE",
     f"{OWN_TENANT} AND {STYLIST_HERE}", OWN_TENANT),
    ("memberships_salon_branch_select", "salon.memberships", "SELECT", MEMBER_HERE, None),
    ("memberships_salon_branch_insert", "salon.memberships", "INSERT", None, INVITED),
    # A branch may invite again or deactivate, never activate.
    ("memberships_salon_branch_update", "salon.memberships", "UPDATE",
     MEMBER_HERE, f"{OWN_STYLIST_MEMBER} AND status IN ('invited', 'disabled')"),
    ("users_salon_branch_select", "identity.users", "SELECT",
     "id = app.current_user_id() OR EXISTS (SELECT 1 FROM salon.memberships m"
     " WHERE m.user_id = users.id AND m.accepted_at IS NOT NULL)", None),
    ("events_salon_branch_insert", "audit.events", "INSERT", None,
     f"{OWN_TENANT} AND actor_user_id = app.current_user_id() AND actor_role = 'BRANCH'"),
)

GRANTS = (
    "USAGE ON SCHEMA app TO salon_branch",
    "EXECUTE ON FUNCTION app.current_user_id() TO salon_branch",
    "EXECUTE ON FUNCTION app.current_tenant_id() TO salon_branch",
    "EXECUTE ON FUNCTION app.current_stylist_id() TO salon_branch",
    "EXECUTE ON FUNCTION app.current_branch_id() TO salon_branch",
    "USAGE ON SCHEMA salon TO salon_branch",
    "USAGE ON SCHEMA identity TO salon_branch",
    "USAGE ON SCHEMA audit TO salon_branch",
    "SELECT ON salon.branches TO salon_branch",
    "SELECT ON salon.stylists TO salon_branch",
    "INSERT ON salon.stylists TO salon_branch",
    "UPDATE (display_name, specialty, bio, active) ON salon.stylists TO salon_branch",
    "SELECT, INSERT ON salon.stylist_branches TO salon_branch",
    "SELECT, INSERT ON salon.memberships TO salon_branch",
    "UPDATE (status) ON salon.memberships TO salon_branch",
    "SELECT (id, name, email, login_id) ON identity.users TO salon_branch",
    "SELECT (login_id) ON identity.users TO salon_tenant",
    "INSERT ON audit.events TO salon_branch",
    "INSERT (login_id) ON identity.users TO salon_auth",
    "UPDATE (login_id) ON identity.users TO salon_auth",
    "UPDATE (logo_upload_id, deleted_at) ON salon.branches TO salon_tenant",
)

# What the owner may now do to memberships: stylists as before, and branch logins.
OWNER_INSERT = (
    "(role = 'stylist' AND status = 'invited' AND accepted_at IS NULL AND branch_id IS NULL)"
    " OR (role = 'branch' AND branch_id IS NOT NULL)"
)
OWNER_USING = "role IN ('stylist', 'branch')"
OWNER_CHECK = (
    "(role = 'stylist' AND (status <> 'active' OR user_id = app.current_user_id()))"
    " OR role = 'branch'"
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _role_checks(values: str, staff: str) -> None:
    _run("ALTER TABLE identity.sessions DROP CONSTRAINT sessions_role")
    _run(
        "ALTER TABLE identity.sessions ADD CONSTRAINT sessions_role"
        f" CHECK (role IN ({values}))"
    )
    _run("ALTER TABLE identity.sessions DROP CONSTRAINT sessions_staff_scope")
    _run(
        "ALTER TABLE identity.sessions ADD CONSTRAINT sessions_staff_scope CHECK ("
        f"(role IN ({staff})) = (membership_id IS NOT NULL)"
        " AND (membership_id IS NULL) = (tenant_id IS NULL))"
    )
    _run("ALTER TABLE audit.events DROP CONSTRAINT events_actor_role")
    _run(
        "ALTER TABLE audit.events ADD CONSTRAINT events_actor_role"
        f" CHECK (actor_role IN ({values}))"
    )


def upgrade() -> None:
    # Stops here, before anything changes, rather than dropping one of a stylist's branches.
    _run(
        "CREATE UNIQUE INDEX stylist_branches_stylist_key"
        " ON salon.stylist_branches (tenant_id, stylist_id)"
    )
    _run(
        "ALTER TABLE salon.branches ADD COLUMN logo_upload_id uuid,"
        " ADD COLUMN deleted_at timestamptz,"
        " ADD CONSTRAINT branches_deleted_is_inactive CHECK (deleted_at IS NULL OR NOT active)"
    )
    _run("DROP INDEX salon.branches_tenant_id_name_key")
    _run(
        "CREATE UNIQUE INDEX branches_tenant_id_name_key"
        " ON salon.branches (tenant_id, lower(name)) WHERE deleted_at IS NULL"
    )

    _run("ALTER TABLE identity.users ADD COLUMN login_id text")
    _run("CREATE UNIQUE INDEX users_login_id_key ON identity.users (lower(login_id))")
    _run("ALTER TABLE identity.users DROP CONSTRAINT users_email_present")
    _run(
        "ALTER TABLE identity.users ADD CONSTRAINT users_email_present CHECK ("
        "CASE WHEN email IS NULL THEN status = 'anonymised' OR login_id IS NOT NULL"
        " ELSE email <> '' END),"
        " ADD CONSTRAINT users_login_id CHECK ("
        "login_id IS NULL OR login_id ~ '^[a-z0-9._-]{4,40}$')"
    )

    _run("ALTER TABLE salon.memberships ADD COLUMN branch_id uuid")
    _run(
        "ALTER TABLE salon.memberships ADD CONSTRAINT memberships_branch_id_fkey"
        " FOREIGN KEY (tenant_id, branch_id) REFERENCES salon.branches (tenant_id, id)"
    )
    _run("ALTER TABLE salon.memberships DROP CONSTRAINT memberships_role")
    _run(
        "ALTER TABLE salon.memberships ADD CONSTRAINT memberships_role"
        " CHECK (role IN ('owner', 'stylist', 'branch')),"
        " ADD CONSTRAINT memberships_branch_scope"
        " CHECK ((role = 'branch') = (branch_id IS NOT NULL))"
    )
    _run(
        "CREATE UNIQUE INDEX memberships_one_login_per_branch"
        " ON salon.memberships (tenant_id, branch_id) WHERE role = 'branch'"
    )
    _run(
        "ALTER POLICY memberships_stylists_only_insert ON salon.memberships"
        f" WITH CHECK ({OWNER_INSERT})"
    )
    _run(
        "ALTER POLICY memberships_stylists_only_update ON salon.memberships"
        f" USING ({OWNER_USING}) WITH CHECK ({OWNER_CHECK})"
    )

    _role_checks(ROLES_NEW, "'TENANT_ADMIN', 'STYLIST', 'BRANCH'")

    _run(
        "CREATE FUNCTION app.current_branch_id() RETURNS uuid LANGUAGE sql STABLE"
        " RETURN nullif(current_setting('app.branch_id', true), '')::uuid"
    )
    for grant in GRANTS:
        _run(f"GRANT {grant}")
    _run(
        "GRANT EXECUTE ON FUNCTION app.current_branch_id() TO salon_public, salon_auth,"
        " salon_tenant, salon_stylist, salon_customer, salon_platform, salon_worker"
    )
    for name, table, command, using, check in POLICIES:
        statement = f"CREATE POLICY {name} ON {table} FOR {command} TO salon_branch"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)


def downgrade() -> None:
    for name, table, *_ in POLICIES:
        _run(f"DROP POLICY {name} ON {table}")
    for grant in reversed(GRANTS):
        _run(f"REVOKE {grant.replace(' TO ', ' FROM ')}")
    _run("DROP FUNCTION app.current_branch_id()")
    # Branch sign-ins and their audit trail cannot be expressed in the older checks.
    _run("DELETE FROM identity.sessions WHERE role = 'BRANCH'")
    _run(
        "ALTER POLICY memberships_stylists_only_update ON salon.memberships"
        " USING (role = 'stylist')"
        " WITH CHECK (role = 'stylist' AND (status <> 'active' OR user_id ="
        " app.current_user_id()))"
    )
    _run(
        "ALTER POLICY memberships_stylists_only_insert ON salon.memberships"
        " WITH CHECK (role = 'stylist' AND status = 'invited' AND accepted_at IS NULL)"
    )
    _role_checks(ROLES_OLD, "'TENANT_ADMIN', 'STYLIST'")
    _run("DROP INDEX salon.memberships_one_login_per_branch")
    _run("ALTER TABLE salon.memberships DROP CONSTRAINT memberships_branch_scope")
    _run("ALTER TABLE salon.memberships DROP CONSTRAINT memberships_role")
    _run(
        "ALTER TABLE salon.memberships ADD CONSTRAINT memberships_role"
        " CHECK (role IN ('owner', 'stylist'))"
    )
    _run("ALTER TABLE salon.memberships DROP COLUMN branch_id")
    _run("ALTER TABLE identity.users DROP CONSTRAINT users_login_id")
    _run("ALTER TABLE identity.users DROP CONSTRAINT users_email_present")
    _run(
        "ALTER TABLE identity.users ADD CONSTRAINT users_email_present CHECK ("
        "CASE WHEN email IS NULL THEN status = 'anonymised' ELSE email <> '' END)"
    )
    _run("ALTER TABLE identity.users DROP COLUMN login_id")
    _run("DROP INDEX salon.branches_tenant_id_name_key")
    _run(
        "CREATE UNIQUE INDEX branches_tenant_id_name_key"
        " ON salon.branches (tenant_id, lower(name))"
    )
    _run(
        "ALTER TABLE salon.branches DROP CONSTRAINT branches_deleted_is_inactive,"
        " DROP COLUMN deleted_at, DROP COLUMN logo_upload_id"
    )
    _run("DROP INDEX salon.stylist_branches_stylist_key")
