"""Invitation acceptance, owner onboarding and stylist deactivation.

An invited membership shows nothing about its account and only `salon.accept_invitation` can
activate it. Design section 8 planned 0005 for booking, which moves to 0007.

Password reset (`salon_auth`) and the email worker (`salon_worker`) need no new grant or
policy: 0002 and 0003 already give what their steps use, and the tests of this migration run
them under those roles.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

USERS_MEMBERS_POLICY = "users_salon_tenant_select_members"  # created by 0003
MEMBER_OF_TENANT = (
    "EXISTS (SELECT 1 FROM salon.memberships m WHERE m.user_id = users.id"
    " AND m.tenant_id = app.current_tenant_id(){condition})"
)

# The owner activates only a membership of their own account (listing themself as a stylist).
OWNER_UPDATE_CHECK = (
    "role = 'stylist' AND (status <> 'active' OR user_id = app.current_user_id())"
)

# (name, command, role, USING, WITH CHECK). The platform creates and withdraws owner
# invitations; an accepted owner is out of its reach.
PLATFORM_POLICIES = (
    ("memberships_salon_platform_insert", "INSERT", None, "true"),
    ("memberships_salon_platform_update", "UPDATE", "true", "true"),
)
PLATFORM_LIMITS = (
    ("memberships_owner_invitations_only_insert", "INSERT", None,
     "role = 'owner' AND status = 'invited' AND accepted_at IS NULL"),
    ("memberships_owner_invitations_only_update", "UPDATE",
     "role = 'owner' AND accepted_at IS NULL",
     "role = 'owner' AND status IN ('invited', 'disabled')"),
)

# What `salon.accept_invitation` needs: it runs as salon_owner, which forced row security
# binds too. (name, table, command, USING, WITH CHECK)
OWNER_POLICIES = (
    ("one_time_tokens_salon_owner_select", "identity.one_time_tokens", "SELECT",
     "kind = 'invitation'", None),
    ("one_time_tokens_salon_owner_update", "identity.one_time_tokens", "UPDATE",
     "kind = 'invitation'", "kind = 'invitation'"),
    ("memberships_salon_owner_update", "salon.memberships", "UPDATE",
     "status = 'invited'", "status = 'active' AND accepted_at IS NOT NULL"),
    ("users_salon_owner_select", "identity.users", "SELECT",
     "status IN ('invited', 'active')", None),
)

# The one way to activate a membership (design 3.3: reviewed, pinned search_path). The token
# row is locked first, so of two parallel calls one finds it used. It is marked used only
# after the activation; an error such as 23P01 undoes the whole statement.
ACCEPT_INVITATION = """
CREATE FUNCTION salon.accept_invitation(invitation_hash bytea)
RETURNS TABLE (user_id uuid, membership_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    link record;
BEGIN
    SELECT t.id, t.user_id, t.membership_id INTO link
    FROM identity.one_time_tokens t
    WHERE t.token_hash = invitation_hash AND t.kind = 'invitation' AND t.used_at IS NULL
        AND t.expires_at > clock_timestamp()
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN;
    END IF;

    UPDATE salon.memberships m SET status = 'active', accepted_at = clock_timestamp()
    WHERE m.id = link.membership_id AND m.user_id = link.user_id AND m.status = 'invited'
        AND EXISTS (SELECT 1 FROM identity.users u
                    WHERE u.id = link.user_id AND u.status IN ('invited', 'active'));
    IF NOT FOUND THEN
        RETURN;
    END IF;

    UPDATE identity.one_time_tokens t SET used_at = clock_timestamp() WHERE t.id = link.id;
    user_id := link.user_id;
    membership_id := link.membership_id;
    RETURN NEXT;
END $$
"""

# Runs with the caller's rights. An owner membership is never touched.
DISABLE_MEMBERSHIP = """
CREATE FUNCTION salon.disable_stylist_membership() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE salon.memberships SET status = 'disabled'
    WHERE tenant_id = NEW.tenant_id AND id = NEW.membership_id AND role = 'stylist';
    RETURN NEW;
END $$
"""


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _create_policy(name, table, command, role, using, check, *, restrictive=False) -> None:
    kind = " AS RESTRICTIVE" if restrictive else ""
    statement = f"CREATE POLICY {name} ON {table}{kind} FOR {command} TO {role}"
    if using:
        statement += f" USING ({using})"
    if check:
        statement += f" WITH CHECK ({check})"
    _run(statement)


def upgrade() -> None:
    _run("ALTER TABLE salon.memberships ADD COLUMN accepted_at timestamptz")
    _run("ALTER TABLE salon.memberships ADD COLUMN invited_email text")

    # Whoever is active today has joined. Forced row security would hide every row from this
    # update without a policy.
    _run(
        "CREATE POLICY memberships_backfill ON salon.memberships FOR UPDATE TO salon_owner"
        " USING (true) WITH CHECK (true)"
    )
    _run("UPDATE salon.memberships SET accepted_at = created_at WHERE status = 'active'")
    _run("DROP POLICY memberships_backfill ON salon.memberships")

    _run(
        "ALTER POLICY memberships_stylists_only_insert ON salon.memberships"
        " WITH CHECK (role = 'stylist' AND status = 'invited' AND accepted_at IS NULL)"
    )
    _run(
        "ALTER POLICY memberships_stylists_only_update ON salon.memberships"
        f" WITH CHECK ({OWNER_UPDATE_CHECK})"
    )
    _run(
        f"ALTER POLICY {USERS_MEMBERS_POLICY} ON identity.users USING ("
        + MEMBER_OF_TENANT.format(condition=" AND m.accepted_at IS NOT NULL")
        + ")"
    )

    for name, command, using, check in PLATFORM_POLICIES:
        _create_policy(name, "salon.memberships", command, "salon_platform", using, check)
    for name, command, using, check in PLATFORM_LIMITS:
        _create_policy(
            name, "salon.memberships", command, "salon_platform", using, check, restrictive=True
        )
    _run("GRANT INSERT ON salon.memberships TO salon_platform")
    _run("GRANT UPDATE (status) ON salon.memberships TO salon_platform")

    for name, table, command, using, check in OWNER_POLICIES:
        _create_policy(name, table, command, "salon_owner", using, check)
    _run(ACCEPT_INVITATION)
    _run("GRANT EXECUTE ON FUNCTION salon.accept_invitation(bytea) TO salon_auth")

    _run(DISABLE_MEMBERSHIP)
    _run(
        "CREATE TRIGGER stylists_disable_membership AFTER UPDATE OF active ON salon.stylists"
        " FOR EACH ROW WHEN (OLD.active AND NOT NEW.active)"
        " EXECUTE FUNCTION salon.disable_stylist_membership()"
    )


def downgrade() -> None:
    _run("DROP TRIGGER stylists_disable_membership ON salon.stylists")
    _run("DROP FUNCTION salon.disable_stylist_membership()")
    _run("DROP FUNCTION salon.accept_invitation(bytea)")
    for name, table, _command, _using, _check in OWNER_POLICIES:
        _run(f"DROP POLICY {name} ON {table}")
    for name, *_ in (*PLATFORM_POLICIES, *PLATFORM_LIMITS):
        _run(f"DROP POLICY {name} ON salon.memberships")
    _run("REVOKE INSERT, UPDATE (status) ON salon.memberships FROM salon_platform")
    # Back to the definitions of 0003, before the column they would depend on goes.
    _run(
        f"ALTER POLICY {USERS_MEMBERS_POLICY} ON identity.users USING ("
        + MEMBER_OF_TENANT.format(condition="")
        + ")"
    )
    _run(
        "ALTER POLICY memberships_stylists_only_update ON salon.memberships"
        " WITH CHECK (role = 'stylist')"
    )
    _run(
        "ALTER POLICY memberships_stylists_only_insert ON salon.memberships"
        " WITH CHECK (role = 'stylist' AND status = 'invited')"
    )
    _run("ALTER TABLE salon.memberships DROP COLUMN invited_email")
    _run("ALTER TABLE salon.memberships DROP COLUMN accepted_at")
