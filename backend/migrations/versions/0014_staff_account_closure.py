"""Let an owner close their salon and a stylist leave it (DATABASE_DESIGN rule 14, Q3).

No API role may cancel appointments, suspend a salon or deactivate a stylist for good reason:
those are the owner's and the platform's decisions, not the person's on the way out. Closing
an account is the one case where the person's own session has to do all of it at once, so it
is done by two reviewed functions, as `accept_invitation` and `is_bookable_tenant` are:

* `salon.close_own_salon()`: the active owner of the session's salon. The salon is suspended
  (hidden, not bookable), the owner's memberships and stylist record end, every future
  appointment is cancelled and every hold released.
* `salon.leave_as_stylist()`: the session's stylist. Their record and membership end, their
  future appointments are cancelled and their holds released.

Both take no argument: the person, salon and stylist come from the session's own context
(`app.current_*`), which only the server sets. Each returns the appointments it cancelled so
that the caller can email their customers. `salon.cancel_future_appointments` is their shared
step and is granted to nobody.

The functions run as salon_owner, which forced row security binds too. The policies below
let it do exactly this: only in the session's salon, only the caller's own memberships and
stylist records, and only the one change each statement needs.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

ME = "app.current_user_id()"
MY_TENANT = "app.current_tenant_id()"
MY_STYLIST_RECORD = (
    "EXISTS (SELECT 1 FROM salon.memberships m WHERE m.tenant_id = stylists.tenant_id"
    f" AND m.id = stylists.membership_id AND m.user_id = {ME})"
)

# (name, table, command, USING, WITH CHECK)
OWNER_POLICIES = (
    ("tenants_salon_owner_update", "salon.tenants", "UPDATE",
     f"id = {MY_TENANT}", f"id = {MY_TENANT} AND subscription_status = 'suspended'"),
    ("memberships_salon_owner_leave", "salon.memberships", "UPDATE",
     f"tenant_id = {MY_TENANT} AND user_id = {ME} AND status = 'active'",
     f"tenant_id = {MY_TENANT} AND user_id = {ME} AND status = 'disabled'"),
    ("stylists_salon_owner_select", "salon.stylists", "SELECT", f"tenant_id = {MY_TENANT}", None),
    ("stylists_salon_owner_update", "salon.stylists", "UPDATE",
     f"tenant_id = {MY_TENANT} AND {MY_STYLIST_RECORD}",
     f"tenant_id = {MY_TENANT} AND NOT active"),
    ("appointments_salon_owner_update", "booking.appointments", "UPDATE",
     f"tenant_id = {MY_TENANT} AND status = 'confirmed'",
     f"tenant_id = {MY_TENANT} AND status = 'cancelled'"),
    ("holds_salon_owner_update", "booking.holds", "UPDATE",
     f"tenant_id = {MY_TENANT} AND status = 'active'",
     f"tenant_id = {MY_TENANT} AND status = 'released'"),
    ("stylist_claims_salon_owner_delete", "booking.stylist_claims", "DELETE",
     f"tenant_id = {MY_TENANT}", None),
)

RETURNS = """TABLE (
    out_appointment_id uuid, out_customer_id uuid, out_starts_at timestamptz,
    out_ends_at timestamptz, out_total numeric)"""

# Whole salon when `target_stylist` is null, otherwise that stylist's bookings and holds.
# A cancelled appointment owns no claim (DI-4), so the claims go in the same statement.
CANCEL_FUTURE = f"""
CREATE FUNCTION salon.cancel_future_appointments(target_tenant uuid, target_stylist uuid)
RETURNS {RETURNS}
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    WITH released AS (
        UPDATE booking.holds h SET status = 'released'
        WHERE h.tenant_id = target_tenant AND h.status = 'active'
            AND (target_stylist IS NULL OR h.stylist_id = target_stylist)
        RETURNING h.id
    )
    DELETE FROM booking.stylist_claims c USING released r
    WHERE c.tenant_id = target_tenant AND c.hold_id = r.id;

    RETURN QUERY
    WITH cancelled AS (
        UPDATE booking.appointments a SET status = 'cancelled', cancelled_at = clock_timestamp()
        WHERE a.tenant_id = target_tenant AND a.status = 'confirmed'
            AND a.starts_at > clock_timestamp()
            AND (target_stylist IS NULL OR a.stylist_id = target_stylist)
        RETURNING a.id, a.customer_id, a.starts_at, a.ends_at, a.total
    ), freed AS (
        DELETE FROM booking.stylist_claims c USING cancelled x
        WHERE c.tenant_id = target_tenant AND c.appointment_id = x.id
    )
    SELECT x.id, x.customer_id, x.starts_at, x.ends_at, x.total FROM cancelled x;
END $$
"""

CLOSE_OWN_SALON = f"""
CREATE FUNCTION salon.close_own_salon()
RETURNS {RETURNS}
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    me uuid := app.current_user_id();
    my_tenant uuid := app.current_tenant_id();
BEGIN
    IF me IS NULL OR my_tenant IS NULL OR NOT EXISTS (
        SELECT 1 FROM salon.memberships m
        WHERE m.tenant_id = my_tenant AND m.user_id = me AND m.role = 'owner'
            AND m.status = 'active'
    ) THEN
        RAISE EXCEPTION 'only the active owner can close the salon'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = my_tenant;
    -- Memberships first, so that the stylist trigger below finds nothing left to disable.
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

LEAVE_AS_STYLIST = f"""
CREATE FUNCTION salon.leave_as_stylist()
RETURNS {RETURNS}
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    me uuid := app.current_user_id();
    my_tenant uuid := app.current_tenant_id();
    my_stylist uuid := app.current_stylist_id();
BEGIN
    IF me IS NULL OR my_tenant IS NULL OR my_stylist IS NULL OR NOT EXISTS (
        SELECT 1 FROM salon.stylists s
        JOIN salon.memberships m ON m.tenant_id = s.tenant_id AND m.id = s.membership_id
        WHERE s.tenant_id = my_tenant AND s.id = my_stylist AND m.user_id = me
            AND m.role = 'stylist' AND m.status = 'active'
    ) THEN
        RAISE EXCEPTION 'only an active stylist can leave'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    UPDATE salon.memberships m SET status = 'disabled', invited_email = NULL
    FROM salon.stylists s
    WHERE s.tenant_id = my_tenant AND s.id = my_stylist
        AND m.tenant_id = s.tenant_id AND m.id = s.membership_id AND m.user_id = me;
    UPDATE salon.stylists
    SET active = false, display_name = 'Former stylist', phone = '', specialty = '', bio = ''
    WHERE tenant_id = my_tenant AND id = my_stylist;
    RETURN QUERY SELECT * FROM salon.cancel_future_appointments(my_tenant, my_stylist);
END $$
"""

GRANTS = (
    "GRANT EXECUTE ON FUNCTION salon.close_own_salon() TO salon_tenant",
    "GRANT EXECUTE ON FUNCTION salon.leave_as_stylist() TO salon_stylist",
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _policy(name, table, command, using, check) -> str:
    statement = f"CREATE POLICY {name} ON {table} FOR {command} TO salon_owner"
    if using:
        statement += f" USING ({using})"
    if check:
        statement += f" WITH CHECK ({check})"
    return statement


def upgrade() -> None:
    for name, table, command, using, check in OWNER_POLICIES:
        _run(_policy(name, table, command, using, check))
    _run(CANCEL_FUTURE)
    _run(CLOSE_OWN_SALON)
    _run(LEAVE_AS_STYLIST)
    for grant in GRANTS:
        _run(grant)


def downgrade() -> None:
    _run("DROP FUNCTION salon.leave_as_stylist()")
    _run("DROP FUNCTION salon.close_own_salon()")
    _run("DROP FUNCTION salon.cancel_future_appointments(uuid, uuid)")
    for name, table, *_ in reversed(OWNER_POLICIES):
        _run(f"DROP POLICY {name} ON {table}")
