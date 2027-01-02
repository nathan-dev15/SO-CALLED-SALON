"""Isolation on the tables of migrations 0003 and 0004: IS-2 to IS-5, IS-7 and IS-9."""

from uuid import uuid4

import pytest
from psycopg.errors import ForeignKeyViolation, InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon

# Every tenant table with the column that names the tenant.
TENANT_TABLES = {
    "tenants": "id",
    "memberships": "tenant_id",
    "branches": "tenant_id",
    "services": "tenant_id",
    "stylists": "tenant_id",
    "stylist_branches": "tenant_id",
    "working_hours": "tenant_id",
    "stylist_hours": "tenant_id",
    "closures": "tenant_id",
}
CATALOGUE = [t for t in TENANT_TABLES if t != "memberships"]
SCHEDULES = ["working_hours", "stylist_hours", "closures"]
# (role, table) for what the public and customers may read.
VISITOR_READS = [
    (role, table)
    for role in (DbRole.PUBLIC, DbRole.CUSTOMER)
    for table in CATALOGUE
    if not (role is DbRole.PUBLIC and table in SCHEDULES)
]

# A change the owner is allowed to make to their own rows.
OWNER_UPDATES = {
    "tenants": "name = 'Taken'",
    "memberships": "status = 'disabled'",
    "branches": "name = 'Taken'",
    "services": "name = 'Taken'",
    "stylists": "display_name = 'Taken'",
    "working_hours": "end_minute = 1000",
    "stylist_hours": "end_minute = 800",
    "closures": "name = 'Taken'",
}
OWNER_DELETES = ["stylist_branches", "working_hours", "stylist_hours", "closures"]


@pytest.fixture
def salons(data):
    return make_salon(data), make_salon(data)


def run(database, role, statement: str, scope: Scope = Scope(), **parameters):
    with database.transaction(role, scope) as session:
        return session.execute(text(statement), parameters).rowcount


def values(database, role, statement: str, scope: Scope = Scope(), **parameters) -> list:
    with database.transaction(role, scope) as session:
        return session.execute(text(statement), parameters).scalars().all()


def refused(database, role, statement: str, scope: Scope = Scope(), error=InsufficientPrivilege,
            **parameters) -> None:
    with pytest.raises(DBAPIError) as caught:
        run(database, role, statement, scope, **parameters)
    assert isinstance(caught.value.orig, error), caught.value.orig


def tenants_seen(database, role, table: str, scope: Scope) -> set:
    column = TENANT_TABLES[table]
    return set(values(database, role, f"SELECT {column} FROM salon.{table}", scope))


def insert_statements(salon) -> dict[str, str]:
    """One insert per table that puts a row into `salon`'s tenant."""
    t = f"'{salon.tenant}'"
    return {
        "memberships": "INSERT INTO salon.memberships (tenant_id, user_id, role, status)"
        f" VALUES ({t}, '{salon.owner}', 'stylist', 'invited')",
        "branches": f"INSERT INTO salon.branches (tenant_id, name) VALUES ({t}, 'X')",
        "services": "INSERT INTO salon.services (tenant_id, name, price, duration_minutes)"
        f" VALUES ({t}, 'X', 1, 1)",
        "stylists": "INSERT INTO salon.stylists (tenant_id, membership_id, display_name)"
        f" VALUES ({t}, '{salon.owner_membership}', 'X')",
        "stylist_branches": "INSERT INTO salon.stylist_branches (tenant_id, stylist_id,"
        f" branch_id) VALUES ({t}, '{salon.stylist}', '{salon.branch}')",
        "working_hours": "INSERT INTO salon.working_hours (tenant_id, weekday, start_minute,"
        f" end_minute) VALUES ({t}, 2, 1, 2)",
        "stylist_hours": "INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday,"
        f" start_minute, end_minute) VALUES ({t}, '{salon.stylist}', 2, 1, 2)",
        "closures": "INSERT INTO salon.closures (tenant_id, on_date, name)"
        f" VALUES ({t}, '2027-02-02', 'X')",
    }


# IS-2


@pytest.mark.parametrize("role", [DbRole.TENANT, DbRole.STYLIST])
@pytest.mark.parametrize("table", TENANT_TABLES)
def test_staff_read_only_their_own_tenant(api, salons, role, table):
    a, b = salons
    if role is DbRole.STYLIST and table == "memberships":
        refused(api, role, "SELECT 1 FROM salon.memberships", a.stylist_scope)
        return
    for own, _other in ((a, b), (b, a)):
        scope = own.owner_scope if role is DbRole.TENANT else own.stylist_scope
        assert tenants_seen(api, role, table, scope) == {own.tenant}


@pytest.mark.parametrize("table", OWNER_UPDATES)
def test_an_owner_cannot_update_the_other_tenant(api, data, salons, table):
    a, b = salons
    column = TENANT_TABLES[table]
    statement = f"UPDATE salon.{table} SET {OWNER_UPDATES[table]} WHERE {column} = :tenant"
    assert run(api, DbRole.TENANT, statement, a.owner_scope, tenant=b.tenant) == 0
    assert run(api, DbRole.TENANT, statement, a.owner_scope, tenant=a.tenant) > 0
    untouched = data.scalar(
        f"SELECT count(*) FROM salon.{table} WHERE {column} = %s AND updated_at <> created_at",
        (b.tenant,),
    )
    assert untouched == 0


@pytest.mark.parametrize("table", OWNER_DELETES)
def test_an_owner_cannot_delete_from_the_other_tenant(api, data, salons, table):
    a, b = salons
    count = f"SELECT count(*) FROM salon.{table} WHERE tenant_id = %s"
    before = data.scalar(count, (b.tenant,))
    statement = f"DELETE FROM salon.{table} WHERE tenant_id = :tenant"
    assert run(api, DbRole.TENANT, statement, a.owner_scope, tenant=b.tenant) == 0
    assert data.scalar(count, (b.tenant,)) == before > 0
    assert run(api, DbRole.TENANT, statement, a.owner_scope, tenant=a.tenant) > 0


@pytest.mark.parametrize("table", [t for t in TENANT_TABLES if t != "tenants"])
def test_an_owner_cannot_insert_into_the_other_tenant(api, salons, table):
    a, b = salons
    refused(api, DbRole.TENANT, insert_statements(b)[table], a.owner_scope)


def test_no_role_of_the_public_login_creates_a_tenant(api, salons):
    for role in (DbRole.PUBLIC, DbRole.AUTH, DbRole.TENANT, DbRole.STYLIST, DbRole.CUSTOMER):
        refused(api, role, "INSERT INTO salon.tenants (name) VALUES ('X')", salons[0].owner_scope)


@pytest.mark.parametrize("table", OWNER_UPDATES)
def test_a_row_cannot_be_moved_to_the_other_tenant(api, salons, table):
    a, b = salons
    column = TENANT_TABLES[table]
    refused(
        api, DbRole.TENANT, f"UPDATE salon.{table} SET {column} = :tenant", a.owner_scope,
        tenant=b.tenant,
    )


# IS-3


@pytest.mark.parametrize("role", [DbRole.TENANT, DbRole.STYLIST])
@pytest.mark.parametrize("table", CATALOGUE)
def test_without_context_nothing_is_visible(api, salons, role, table):
    a, _ = salons
    assert tenants_seen(api, role, table, a.stylist_scope)  # pooled connection had a context
    assert tenants_seen(api, role, table, Scope()) == set()
    with api.transaction(role) as session:
        session.execute(text("SELECT set_config('app.tenant_id', '', true)"))
        assert session.execute(text(f"SELECT count(*) FROM salon.{table}")).scalar_one() == 0


# IS-4


def test_a_child_row_cannot_point_at_another_tenants_parent(api, data, salons):
    a, b = salons
    t = a.tenant
    # A stylist has one branch, so free one before pointing it elsewhere.
    data.connection.execute(
        "DELETE FROM salon.stylist_branches WHERE stylist_id = %s", (a.colleague,)
    )
    for statement in (
        "INSERT INTO salon.stylists (tenant_id, membership_id, display_name)"
        f" VALUES ('{t}', '{b.owner_membership}', 'X')",
        "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
        f" VALUES ('{t}', '{a.colleague}', '{b.branch}')",
        "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
        f" VALUES ('{t}', '{b.stylist}', '{a.branch}')",
        # Same day and time as the other tenant's row: no overlap is reported either.
        "INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday, start_minute,"
        f" end_minute) VALUES ('{t}', '{b.stylist}', 1, 600, 900)",
    ):
        refused(api, DbRole.TENANT, statement, a.owner_scope, error=ForeignKeyViolation)


# IS-5


def test_a_stylist_sees_only_their_own_record_and_hours(api, salons):
    a, _ = salons
    scope = a.stylist_scope
    assert values(api, DbRole.STYLIST, "SELECT id FROM salon.stylists", scope) == [a.stylist]
    assert values(api, DbRole.STYLIST, "SELECT id FROM salon.stylist_hours", scope) == [
        a.stylist_hours
    ]
    assert values(api, DbRole.STYLIST, "SELECT stylist_id FROM salon.stylist_branches", scope) == [
        a.stylist
    ]
    assert values(api, DbRole.STYLIST, "SELECT id FROM identity.users", scope) == [a.stylist_user]


def test_a_stylist_changes_only_their_own_profile_and_hours(api, data, salons):
    a, _ = salons
    scope, role = a.stylist_scope, DbRole.STYLIST
    assert run(api, role, "UPDATE salon.stylists SET display_name = 'Me', phone = '2'", scope) == 1
    assert run(api, role, "UPDATE salon.stylist_hours SET end_minute = 800", scope) == 1
    assert run(api, role, "DELETE FROM salon.stylist_hours WHERE id = :id", scope,
               id=a.colleague_hours) == 0
    own = ("INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday, start_minute,"
           " end_minute) VALUES (:tenant, :stylist, 3, 1, 2)")
    assert run(api, role, own, scope, tenant=a.tenant, stylist=a.stylist) == 1
    refused(api, role, own, scope, tenant=a.tenant, stylist=a.colleague)
    for column in ("specialty = 'x'", "bio = 'x'", "active = false"):
        refused(api, role, f"UPDATE salon.stylists SET {column}", scope)
    assert data.scalar("SELECT display_name FROM salon.stylists WHERE id = %s",
                       (a.colleague,)) == "Test Stylist"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE salon.services SET price = 0",
        "UPDATE salon.branches SET name = 'x'",
        "DELETE FROM salon.working_hours",
        "DELETE FROM salon.closures",
        "UPDATE salon.tenants SET name = 'x'",
        "UPDATE salon.memberships SET status = 'disabled'",
    ],
)
def test_a_stylist_writes_no_catalogue(api, salons, statement):
    refused(api, DbRole.STYLIST, statement, salons[0].stylist_scope)


# Owner limits: IS-9 and T11


@pytest.mark.parametrize(
    "change", ["approved_at = now()", "plan_id = NULL", "subscription_status = 'active'"]
)
def test_an_owner_cannot_change_approval_or_subscription(api, salons, change):
    a, _ = salons
    refused(api, DbRole.TENANT, f"UPDATE salon.tenants SET {change}", a.owner_scope)


def test_an_owner_adds_and_changes_stylists_only(api, data, salons):
    a, _ = salons
    person = data.user()
    add = ("INSERT INTO salon.memberships (tenant_id, user_id, role, status)"
           " VALUES (:tenant, :user, :as_role, :status)")
    for role, status in (("owner", "invited"), ("stylist", "active"), ("owner", "disabled")):
        refused(api, DbRole.TENANT, add, a.owner_scope, tenant=a.tenant, user=person,
                as_role=role, status=status)
    assert run(api, DbRole.TENANT, add, a.owner_scope, tenant=a.tenant, user=person,
               as_role="stylist", status="invited") == 1
    disable = "UPDATE salon.memberships SET status = 'disabled' WHERE id = :id"
    assert run(api, DbRole.TENANT, disable, a.owner_scope, id=a.owner_membership) == 0
    assert run(api, DbRole.TENANT, disable, a.owner_scope, id=a.stylist_membership) == 1
    for column in ("role = 'owner'", "user_id = gen_random_uuid()"):
        refused(api, DbRole.TENANT, f"UPDATE salon.memberships SET {column}", a.owner_scope)


def test_an_owner_sees_the_accounts_of_their_own_members_only(api, salons):
    a, b = salons
    for own, other in ((a, b), (b, a)):
        seen = set(values(api, DbRole.TENANT, "SELECT id FROM identity.users", own.owner_scope))
        assert seen == {own.owner, own.stylist_user, own.colleague_user}
        assert not seen & {other.owner, other.stylist_user}


def test_an_owner_reads_only_their_own_plan_and_cannot_write_the_lists(api, salons):
    a, _ = salons
    assert values(api, DbRole.TENANT, "SELECT id FROM platform.plans", a.owner_scope) == [a.plan]
    assert values(api, DbRole.TENANT, "SELECT id FROM platform.plans", Scope()) == []
    for table in ("platform.plans", "platform.categories"):
        refused(api, DbRole.TENANT, f"UPDATE {table} SET name = 'x'", a.owner_scope)


# IS-7 and the customer's view


@pytest.mark.parametrize("state", [dict(approved=False), dict(status="suspended")])
@pytest.mark.parametrize("role, table", VISITOR_READS)
def test_unlisted_salons_are_invisible(api, data, role, state, table):
    listed, hidden = make_salon(data), make_salon(data, **state)
    seen = tenants_seen(api, role, table, Scope())
    assert listed.tenant in seen
    assert hidden.tenant not in seen


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
def test_inactive_and_uncategorised_rows_are_invisible(api, data, su, role):
    salon = make_salon(data)
    su.execute("UPDATE salon.services SET category_id = NULL WHERE id = %s", (salon.service,))
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.colleague,))
    assert salon.service not in values(api, role, "SELECT id FROM salon.services")
    assert salon.colleague not in values(api, role, "SELECT id FROM salon.stylists")
    if role is DbRole.CUSTOMER:
        hours = values(api, role, "SELECT id FROM salon.stylist_hours")
        assert salon.stylist_hours in hours and salon.colleague_hours not in hours
    linked = values(api, role, "SELECT stylist_id FROM salon.stylist_branches")
    assert salon.stylist in linked and salon.colleague not in linked

    su.execute(
        "UPDATE salon.services SET category_id = %s, active = false WHERE id = %s",
        (salon.category, salon.service),
    )
    su.execute("UPDATE salon.branches SET active = false WHERE id = %s", (salon.branch,))
    su.execute("UPDATE platform.categories SET active = false WHERE id = %s", (salon.category,))
    assert salon.service not in values(api, role, "SELECT id FROM salon.services")
    assert salon.branch not in values(api, role, "SELECT id FROM salon.branches")
    assert salon.category not in values(api, role, "SELECT id FROM platform.categories")
    linked = values(api, role, "SELECT stylist_id FROM salon.stylist_branches")
    assert salon.stylist not in linked


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
def test_private_columns_and_tables_are_refused(api, salons, role):
    for query in (
        "SELECT approved_at FROM salon.tenants",
        "SELECT plan_id FROM salon.tenants",
        "SELECT subscription_status FROM salon.tenants",
        "SELECT phone FROM salon.stylists",
        "SELECT membership_id FROM salon.stylists",
        "SELECT 1 FROM salon.memberships",
        "SELECT 1 FROM platform.plans",
    ):
        refused(api, role, query)


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
@pytest.mark.parametrize("table", CATALOGUE)
def test_public_and_customers_write_nothing(api, salons, role, table):
    column = TENANT_TABLES[table]
    refused(api, role, f"UPDATE salon.{table} SET {column} = {column}")
    refused(api, role, f"DELETE FROM salon.{table}")


@pytest.mark.parametrize("table", SCHEDULES)
def test_the_public_role_reads_no_schedules(api, salons, table):
    refused(api, DbRole.PUBLIC, f"SELECT 1 FROM salon.{table}")


# The other roles


def test_the_platform_role_reads_across_tenants_and_writes_only_onboarding(admin, salons):
    a, b = salons
    for table in TENANT_TABLES:
        assert {a.tenant, b.tenant} <= tenants_seen(admin, DbRole.PLATFORM, table, Scope())
    with admin.transaction(DbRole.PLATFORM) as session:
        tenant = uuid4()
        session.execute(
            text("INSERT INTO salon.tenants (id, name) VALUES (:t, 'New')"), {"t": tenant}
        )
        session.execute(
            text("INSERT INTO salon.branches (tenant_id, name, is_primary)"
                 " VALUES (:t, 'First', true)"),
            {"t": tenant},
        )
        session.execute(text("UPDATE salon.tenants SET approved_at = now() WHERE id = :t"),
                        {"t": tenant})
    for statement in (
        "UPDATE salon.services SET price = 0",
        "UPDATE salon.stylists SET active = false",
        "UPDATE salon.memberships SET role = 'owner'",
        "DELETE FROM salon.branches",
        "DELETE FROM salon.tenants",
    ):
        refused(admin, DbRole.PLATFORM, statement)
    # Only unaccepted owner invitations are within its reach, and these salons have none.
    assert run(
        admin, DbRole.PLATFORM,
        "UPDATE salon.memberships SET status = 'disabled' WHERE tenant_id IN (:a, :b)",
        a=a.tenant, b=b.tenant,
    ) == 0


def test_the_worker_reads_the_context_salon_only(worker, salons):
    a, b = salons
    scope = Scope(tenant_id=a.tenant)
    assert values(worker, None, "SELECT id FROM salon.tenants", scope) == [a.tenant]
    assert values(worker, None, "SELECT id FROM salon.branches", scope) == [a.branch]
    assert values(worker, None, "SELECT id FROM salon.tenants") == []
    for query in ("SELECT 1 FROM salon.memberships", "SELECT approved_at FROM salon.tenants"):
        refused(worker, None, query, scope)


def test_the_rate_limit_role_has_no_salon_access(api):
    refused(api, DbRole.RATELIMIT, "SELECT 1 FROM salon.tenants")
