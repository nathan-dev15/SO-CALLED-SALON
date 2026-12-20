"""Close the gaps found in the Sprint 6 security review (M-2, M-5, M-6).

* M-2: `salon.tenants.closed_at` marks a salon its owner closed. A check keeps such a salon
  suspended for good, so no admin action or subscription change can bring it back.
* M-6: `close_own_salon()` now ends every membership of the salon, not only the caller's.
  Sessions re-read the membership on each request, so every co-owner and stylist is out at once.
* M-5: the anonymise policy of 0013 is bound to the session's own person, and never applies to
  a platform admin.

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

ME = "app.current_user_id()"
MY_TENANT = "app.current_tenant_id()"

CLOSE_POLICY = (
    "CREATE POLICY memberships_salon_owner_close ON salon.memberships FOR UPDATE TO salon_owner"
    f" USING (tenant_id = {MY_TENANT} AND status <> 'disabled')"
    f" WITH CHECK (tenant_id = {MY_TENANT} AND status = 'disabled')"
)

RETURNS = """TABLE (
    out_appointment_id uuid, out_customer_id uuid, out_starts_at timestamptz,
    out_ends_at timestamptz, out_total numeric)"""

CHECK_OWNER = """
    IF me IS NULL OR my_tenant IS NULL OR NOT EXISTS (
        SELECT 1 FROM salon.memberships m
        WHERE m.tenant_id = my_tenant AND m.user_id = me AND m.role = 'owner'
            AND m.status = 'active'
    ) THEN
        RAISE EXCEPTION 'only the active owner can close the salon'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
"""

# Memberships first, so that the stylist trigger below finds nothing left to disable.
CLOSE_OWN_SALON_NEW = f"""
CREATE OR REPLACE FUNCTION salon.close_own_salon()
RETURNS {RETURNS}
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    me uuid := app.current_user_id();
    my_tenant uuid := app.current_tenant_id();
BEGIN{CHECK_OWNER}
    UPDATE salon.tenants SET subscription_status = 'suspended', closed_at = clock_timestamp()
    WHERE id = my_tenant;
    UPDATE salon.memberships SET status = 'disabled', invited_email = NULL
    WHERE tenant_id = my_tenant AND status <> 'disabled';
    UPDATE salon.stylists s
    SET active = false, display_name = 'Former stylist', phone = '', specialty = '', bio = ''
    WHERE s.tenant_id = my_tenant AND EXISTS (
        SELECT 1 FROM salon.memberships m
        WHERE m.tenant_id = s.tenant_id AND m.id = s.membership_id AND m.user_id = me);
    RETURN QUERY SELECT * FROM salon.cancel_future_appointments(my_tenant, NULL);
END $$
"""

# What 0014 created, restored on downgrade.
CLOSE_OWN_SALON_OLD = f"""
CREATE OR REPLACE FUNCTION salon.close_own_salon()
RETURNS {RETURNS}
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    me uuid := app.current_user_id();
    my_tenant uuid := app.current_tenant_id();
BEGIN{CHECK_OWNER}
    UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = my_tenant;
    UPDATE salon.memberships SET status = 'disabled', invited_email = NULL
    WHERE tenant_id = my_tenant AND user_id = me AND status = 'active';
    UPDATE salon.stylists s
    SET active = false, display_name = 'Former stylist', phone = '', specialty = '', bio = ''
    WHERE s.tenant_id = my_tenant AND EXISTS (
        SELECT 1 FROM salon.memberships m
        WHERE m.tenant_id = s.tenant_id AND m.id = s.membership_id AND m.user_id = me);
    RETURN QUERY SELECT * FROM salon.cancel_future_appointments(my_tenant, NULL);
END $$
"""

ANONYMISE_USING_NEW = (
    f"status <> 'anonymised' AND id = {ME} AND NOT identity.is_platform_admin(id)"
)
ANONYMISE_USING_OLD = "status <> 'anonymised'"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("ALTER TABLE salon.tenants ADD COLUMN closed_at timestamptz")
    _run(
        "ALTER TABLE salon.tenants ADD CONSTRAINT tenants_closed_stays_suspended"
        " CHECK (closed_at IS NULL OR subscription_status = 'suspended')"
    )
    _run(CLOSE_POLICY)
    _run(CLOSE_OWN_SALON_NEW)
    _run(f"ALTER POLICY users_salon_auth_anonymise ON identity.users USING ({ANONYMISE_USING_NEW})")


def downgrade() -> None:
    _run(f"ALTER POLICY users_salon_auth_anonymise ON identity.users USING ({ANONYMISE_USING_OLD})")
    _run(CLOSE_OWN_SALON_OLD)
    _run("DROP POLICY memberships_salon_owner_close ON salon.memberships")
    _run("ALTER TABLE salon.tenants DROP CONSTRAINT tenants_closed_stays_suspended")
    _run("ALTER TABLE salon.tenants DROP COLUMN closed_at")
