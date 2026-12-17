"""Booking access: own history at any salon, staff reads of customers, platform admin guard.

1. A customer keeps reading the salon, branch, stylist and services of their own appointments
   after the salon is suspended, a branch closed or a stylist deactivated (S6, S7).
2. Row security no longer means "bookable". The 0003 and 0004 customer policies asked "is the
   tenant row visible to me?", so widening the tenants policy for history would have widened
   every one of them. They are rewritten to test approval and suspension explicitly, and the
   customer insert policies of holds, claims and appointments (and moving an appointment)
   test the same, so a suspended salon cannot be booked even by a customer with history
   (S2, S3, S5). Cancelling stays possible.
3. An owner reads the customers of the salon's appointments in `identity.users`, a stylist
   those of their own. D-020: name and email only. Policies cannot limit columns, so the table
   grant of 0002 to both roles is replaced by a grant on `id`, `name` and `email`; phone and
   every other column stay out of reach of both roles.
4. A platform admin cannot be the customer of a hold or appointment, nor get one (DI-13).

Revision ID: 0008
Revises: 0007
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def _load(name: str):
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _bookable(table: str) -> str:
    return f"salon.is_bookable_tenant({table}.tenant_id)"


# Customers have no column grant on approval and suspension, so a policy cannot test them. The
# function runs as salon_owner (bound by forced row security, hence its own SELECT policy),
# answers a boolean only and is callable by customers alone.
IS_BOOKABLE = """
CREATE FUNCTION salon.is_bookable_tenant(tenant uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT EXISTS (SELECT 1 FROM salon.tenants t WHERE t.id = tenant
        AND t.approved_at IS NOT NULL AND t.subscription_status <> 'suspended')
$$
"""


def _active_stylist(table: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM salon.stylists s WHERE s.tenant_id = {table}.tenant_id"
        f" AND s.id = {table}.stylist_id AND s.active)"
    )


def _active_branch(table: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM salon.branches b WHERE b.tenant_id = {table}.tenant_id"
        f" AND b.id = {table}.branch_id AND b.active)"
    )


# What a customer may book: the 0003 and 0004 rules, spelled out. (table, USING)
BOOKABLE_READS = {
    "branches": f"active AND {_bookable('branches')}",
    "services": f"active AND category_id IS NOT NULL AND {_bookable('services')}",
    "stylists": f"active AND {_bookable('stylists')}",
    "stylist_branches": (
        f"{_active_stylist('stylist_branches')} AND {_active_branch('stylist_branches')}"
        f" AND {_bookable('stylist_branches')}"
    ),
    "working_hours": _bookable("working_hours"),
    "stylist_hours": f"{_active_stylist('stylist_hours')} AND {_bookable('stylist_hours')}",
    "closures": _bookable("closures"),
}

# Own history: rows tied to one of the caller's appointments (their own, by row security).
HISTORY = (
    ("tenants", "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.tenant_id = tenants.id)"),
    (
        "branches",
        "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.tenant_id = branches.tenant_id"
        " AND a.branch_id = branches.id)",
    ),
    (
        "stylists",
        "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.tenant_id = stylists.tenant_id"
        " AND a.stylist_id = stylists.id)",
    ),
    (
        "services",
        "EXISTS (SELECT 1 FROM booking.appointment_items i WHERE"
        " i.tenant_id = services.tenant_id AND i.service_id = services.id)",
    ),
)

# New customer insert and update checks: bookable, tested explicitly.
NEW_CUSTOMER_POLICIES = (
    ("holds", "INSERT", "holds_salon_customer_insert", None,
     "customer_id = app.current_user_id() AND tenant_id = app.current_tenant_id()"
     f" AND status = 'active' AND {_bookable('holds')}"),
    ("appointments", "INSERT", "appointments_salon_customer_insert", None,
     "customer_id = app.current_user_id() AND tenant_id = app.current_tenant_id()"
     f" AND status = 'confirmed' AND {_bookable('appointments')}"),
    # Cancelling is always allowed; moving or changing a booking needs a bookable salon.
    ("appointments", "UPDATE", "appointments_salon_customer_update",
     "customer_id = app.current_user_id()",
     "customer_id = app.current_user_id() AND tenant_id = app.current_tenant_id()"
     f" AND (status = 'cancelled' OR (status = 'confirmed' AND {_bookable('appointments')}))"),
)
CUSTOMERS_OF_STAFF = (
    ("salon_tenant", "users_salon_tenant_select_customers",
     "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.customer_id = users.id"
     " AND a.tenant_id = app.current_tenant_id())"),
    ("salon_stylist", "users_salon_stylist_select_customers",
     "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.customer_id = users.id"
     " AND a.tenant_id = app.current_tenant_id()"
     " AND a.stylist_id = app.current_stylist_id())"),
)

# DI-13, both directions, as for memberships (0003).
NO_ADMIN_CUSTOMER = """
CREATE FUNCTION booking.reject_platform_admin_customer() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('platform_admin:' || NEW.customer_id::text, 0));
    IF identity.is_platform_admin(NEW.customer_id) THEN
        RAISE EXCEPTION 'a platform admin account cannot hold or book appointments'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END $$
"""

NO_MEMBER_ADMIN = """
CREATE OR REPLACE FUNCTION identity.reject_member_as_platform_admin() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('platform_admin:' || NEW.user_id::text, 0));
    IF EXISTS (SELECT 1 FROM salon.memberships m WHERE m.user_id = NEW.user_id) THEN
        RAISE EXCEPTION 'an account with a membership cannot be a platform admin'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM booking.holds h WHERE h.customer_id = NEW.user_id)
        OR EXISTS (SELECT 1 FROM booking.appointments a WHERE a.customer_id = NEW.user_id) THEN
        RAISE EXCEPTION 'an account with bookings cannot be a platform admin'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END $$
"""
NO_MEMBER_ADMIN_0003 = NO_MEMBER_ADMIN.replace(
    """    IF EXISTS (SELECT 1 FROM booking.holds h WHERE h.customer_id = NEW.user_id)
        OR EXISTS (SELECT 1 FROM booking.appointments a WHERE a.customer_id = NEW.user_id) THEN
        RAISE EXCEPTION 'an account with bookings cannot be a platform admin'
            USING ERRCODE = 'restrict_violation';
    END IF;
""",
    "",
)

CLAIM_INSERT = "stylist_claims_salon_customer_insert"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _policy(table: str, role: str, name: str, command: str, using, check) -> None:
    statement = f"CREATE POLICY {name} ON {table} FOR {command} TO {role}"
    if using:
        statement += f" USING ({using})"
    if check:
        statement += f" WITH CHECK ({check})"
    _run(statement)


def upgrade() -> None:
    _run(IS_BOOKABLE)
    _run("REVOKE ALL ON FUNCTION salon.is_bookable_tenant(uuid) FROM PUBLIC")
    _run("GRANT EXECUTE ON FUNCTION salon.is_bookable_tenant(uuid) TO salon_customer")
    _run("CREATE POLICY tenants_salon_owner_select ON salon.tenants FOR SELECT TO salon_owner"
         " USING (true)")
    _run("CREATE POLICY holds_salon_owner_select ON booking.holds FOR SELECT TO salon_owner"
         " USING (true)")
    # 1 and 2: explicit "bookable", then history on top
    for table, using in BOOKABLE_READS.items():
        _run(f"DROP POLICY {table}_salon_customer_select ON salon.{table}")
        _policy(f"salon.{table}", "salon_customer", f"{table}_salon_customer_select",
                "SELECT", using, None)
    for table, using in HISTORY:
        _policy(f"salon.{table}", "salon_customer", f"{table}_salon_customer_select_history",
                "SELECT", using, None)
    for table, command, name, using, check in NEW_CUSTOMER_POLICIES:
        _run(f"DROP POLICY {name} ON booking.{table}")
        _policy(f"booking.{table}", "salon_customer", name, command, using, check)
    # A claim is only created for a salon that can be booked.
    _run(f"DROP POLICY {CLAIM_INSERT} ON booking.stylist_claims")
    claim_owner = _load("0007_booking.py").CLAIM_OWNER
    _policy("booking.stylist_claims", "salon_customer", CLAIM_INSERT, "INSERT", None,
            f"tenant_id = app.current_tenant_id() AND ({claim_owner})"
            f" AND {_bookable('stylist_claims')}")
    # 3
    for role, name, using in CUSTOMERS_OF_STAFF:
        _policy("identity.users", role, name, "SELECT", using, None)
    for role in ("salon_tenant", "salon_stylist"):
        _run(f"REVOKE SELECT ON identity.users FROM {role}")
        _run(f"GRANT SELECT (id, name, email) ON identity.users TO {role}")
    # 4
    _run(NO_ADMIN_CUSTOMER)
    for table in ("holds", "appointments"):
        _run(
            f"CREATE TRIGGER no_platform_admin BEFORE INSERT OR UPDATE OF customer_id"
            f" ON booking.{table} FOR EACH ROW"
            " EXECUTE FUNCTION booking.reject_platform_admin_customer()"
        )
    _run(NO_MEMBER_ADMIN)


def downgrade() -> None:
    for role in ("salon_tenant", "salon_stylist"):
        _run(f"REVOKE SELECT (id, name, email) ON identity.users FROM {role}")
        _run(f"GRANT SELECT ON identity.users TO {role}")
    _run(NO_MEMBER_ADMIN_0003)
    for table in ("holds", "appointments"):
        _run(f"DROP TRIGGER no_platform_admin ON booking.{table}")
    _run("DROP FUNCTION booking.reject_platform_admin_customer()")
    for _role, name, _using in CUSTOMERS_OF_STAFF:
        _run(f"DROP POLICY {name} ON identity.users")
    m7 = _load("0007_booking.py")
    _run(f"DROP POLICY {CLAIM_INSERT} ON booking.stylist_claims")
    _policy("booking.stylist_claims", "salon_customer", CLAIM_INSERT, "INSERT", None,
            f"tenant_id = app.current_tenant_id() AND ({m7.CLAIM_OWNER})")
    for table, command, name, _using, _check in NEW_CUSTOMER_POLICIES:
        _run(f"DROP POLICY {name} ON booking.{table}")
        for t, role, cmd, using, check in m7.POLICIES:
            if (t, role, cmd) == (table, "salon_customer", command):
                _policy(f"booking.{table}", role, name, cmd, using, check)
    for table, _ in reversed(HISTORY):
        _run(f"DROP POLICY {table}_salon_customer_select_history ON salon.{table}")
    m3, m4 = _load("0003_catalogue_tenants_memberships.py"), _load(
        "0004_services_stylists_schedules.py"
    )
    for table in BOOKABLE_READS:
        _run(f"DROP POLICY {table}_salon_customer_select ON salon.{table}")
        original = m3.PUBLISHED if table == "branches" else m4.PUBLISHED[table]
        if table == "branches":
            original = f"active AND {original}"
        _policy(f"salon.{table}", "salon_customer", f"{table}_salon_customer_select",
                "SELECT", original, None)
    _run("DROP POLICY holds_salon_owner_select ON booking.holds")
    _run("DROP FUNCTION salon.is_bookable_tenant(uuid)")
    _run("DROP POLICY tenants_salon_owner_select ON salon.tenants")
