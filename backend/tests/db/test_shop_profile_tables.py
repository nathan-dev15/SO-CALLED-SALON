"""Migration 0041: images, chairs and category of a salon, and exactly who may touch them."""

from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation, ForeignKeyViolation

from app.db.roles import DbRole

from .salon_data import make_salon
from .test_migrations import ALL_ROLES
from .test_salon_isolation import refused, run, values

TENANT_COLUMNS = ("logo_upload_id", "banner_upload_id", "chairs", "category_id")
BRANCH_COLUMNS = {"state": "Tamil Nadu", "postal_code": "600001"}


@pytest.fixture
def salons(data, su):
    pair = make_salon(data), make_salon(data)
    yield pair
    # Other tests count the salons of each category in the same database.
    su.execute(
        "UPDATE salon.tenants SET category_id = NULL WHERE id = ANY(%s)",
        ([salon.tenant for salon in pair],),
    )


@pytest.fixture
def retired(su):
    category = su.execute(
        "INSERT INTO platform.tenant_categories (name, position, active)"
        " VALUES (%s, 9999, false) RETURNING id",
        (f"Retired {uuid4().hex}",),
    ).fetchone()[0]
    yield category
    su.execute("DELETE FROM platform.tenant_categories WHERE id = %s", (category,))


def _new_value(data, column):
    if column == "chairs":
        return 12
    if column == "category_id":
        return data.scalar("SELECT id FROM platform.tenant_categories WHERE name = 'Nail Studio'")
    return uuid4()


# The columns


def test_a_salon_starts_with_no_images_and_no_stated_chairs(data, salons):
    row = data.connection.execute(
        "SELECT logo_upload_id, banner_upload_id, chairs FROM salon.tenants WHERE id = %s",
        (salons[0].tenant,),
    ).fetchone()
    assert row == (None, None, 0)


@pytest.mark.parametrize("chairs", [0, 200])
def test_chairs_within_the_limits_are_accepted(api, data, salons, chairs):
    a, _ = salons
    data.connection.execute("UPDATE salon.tenants SET chairs = 7 WHERE id = %s", (a.tenant,))
    assert run(api, DbRole.TENANT, "UPDATE salon.tenants SET chairs = :chairs", a.owner_scope,
               chairs=chairs) == 1
    assert data.scalar("SELECT chairs FROM salon.tenants WHERE id = %s", (a.tenant,)) == chairs


@pytest.mark.parametrize("chairs", [-1, 201])
def test_chairs_outside_the_limits_are_refused(api, salons, chairs):
    refused(api, DbRole.TENANT, "UPDATE salon.tenants SET chairs = :chairs",
            salons[0].owner_scope, error=CheckViolation, chairs=chairs)


# The owner


@pytest.mark.parametrize("column", TENANT_COLUMNS)
def test_an_owner_changes_only_their_own_salon(api, data, salons, column):
    a, b = salons
    value = _new_value(data, column)
    stored = f"SELECT {column} FROM salon.tenants WHERE id = %s"
    before = data.scalar(stored, (b.tenant,))
    statement = f"UPDATE salon.tenants SET {column} = :value WHERE id = :id"
    assert run(api, DbRole.TENANT, statement, a.owner_scope, value=value, id=b.tenant) == 0
    assert run(api, DbRole.TENANT, statement, a.owner_scope, value=value, id=a.tenant) == 1
    assert data.scalar(stored, (a.tenant,)) == value
    assert data.scalar(stored, (b.tenant,)) == before != value


@pytest.mark.parametrize("column", BRANCH_COLUMNS)
def test_an_owner_changes_only_their_own_primary_branch(api, data, salons, column):
    a, b = salons
    value = BRANCH_COLUMNS[column]
    stored = f"SELECT {column} FROM salon.branches WHERE id = %s"
    statement = f"UPDATE salon.branches SET {column} = :value WHERE is_primary AND id = :id"
    assert run(api, DbRole.TENANT, statement, a.owner_scope, value=value, id=b.branch) == 0
    assert run(api, DbRole.TENANT, statement, a.owner_scope, value=value, id=a.branch) == 1
    assert data.scalar(stored, (a.branch,)) == value
    assert data.scalar(stored, (b.branch,)) == ""


@pytest.mark.parametrize("column", ["logo_upload_id", "banner_upload_id"])
def test_an_owner_removes_an_image(api, data, salons, column):
    a, _ = salons
    data.connection.execute(
        f"UPDATE salon.tenants SET {column} = gen_random_uuid() WHERE id = %s", (a.tenant,)
    )
    assert run(api, DbRole.TENANT, f"UPDATE salon.tenants SET {column} = NULL",
               a.owner_scope) == 1
    assert data.scalar(f"SELECT {column} FROM salon.tenants WHERE id = %s", (a.tenant,)) is None


def test_an_owner_cannot_choose_a_category_that_does_not_exist(api, salons):
    refused(api, DbRole.TENANT, "UPDATE salon.tenants SET category_id = gen_random_uuid()",
            salons[0].owner_scope, error=ForeignKeyViolation)


@pytest.mark.parametrize(
    "change",
    [
        "approved_at = now()",
        "rejected_at = now()",
        "closed_at = now()",
        "plan_id = NULL",
        "subscription_status = 'active'",
    ],
)
def test_the_protected_columns_stay_protected(api, salons, change):
    a, _ = salons
    refused(api, DbRole.TENANT, f"UPDATE salon.tenants SET {change}", a.owner_scope)
    # Nor together with a column the owner may change.
    refused(api, DbRole.TENANT, f"UPDATE salon.tenants SET chairs = 1, {change}", a.owner_scope)


def test_an_owner_reads_the_categories_also_a_retired_one(api, salons, retired):
    rows = values(api, DbRole.TENANT,
                  "SELECT id FROM platform.tenant_categories WHERE name <> '' AND position >= 0"
                  " AND active IS NOT NULL", salons[0].owner_scope)
    assert len(rows) >= 17
    assert retired in rows


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO platform.tenant_categories (name) VALUES ('Mine')",
        "UPDATE platform.tenant_categories SET name = 'Mine'",
        "UPDATE platform.tenant_categories SET active = true",
        "DELETE FROM platform.tenant_categories",
        "SELECT created_at FROM platform.tenant_categories",
        "SELECT image_upload_id FROM platform.tenant_categories",
    ],
)
def test_an_owner_does_nothing_else_with_the_categories(api, salons, statement):
    refused(api, DbRole.TENANT, statement, salons[0].owner_scope)


# The public


def test_the_public_reads_the_images_of_listed_salons_only(api, data, su):
    listed, hidden = make_salon(data), make_salon(data, approved=False)
    logo, banner = uuid4(), uuid4()
    su.execute(
        "UPDATE salon.tenants SET logo_upload_id = %s, banner_upload_id = %s WHERE id = ANY(%s)",
        (logo, banner, [listed.tenant, hidden.tenant]),
    )
    for column, value in (("logo_upload_id", logo), ("banner_upload_id", banner)):
        query = f"SELECT id FROM salon.tenants WHERE {column} = :value"
        assert values(api, DbRole.PUBLIC, query, value=value) == [listed.tenant]


@pytest.mark.parametrize("column", ["chairs", "category_id"])
def test_the_public_does_not_read_chairs_or_category(api, column):
    refused(api, DbRole.PUBLIC, f"SELECT {column} FROM salon.tenants")


@pytest.mark.parametrize("column", TENANT_COLUMNS)
@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.STYLIST, DbRole.CUSTOMER])
def test_the_other_roles_change_nothing(api, salons, role, column):
    refused(api, role, f"UPDATE salon.tenants SET {column} = NULL", salons[0].stylist_scope)


# Who holds what, column by column. SELECT of salon_stylist and salon_platform, and INSERT of
# salon_platform, come from their older grants on the whole table.

READERS = {"tenant", "stylist", "platform"}
COLUMN_PRIVILEGES = [
    ("salon.tenants", "logo_upload_id", READERS | {"public"}, {"platform"}, {"tenant"}),
    ("salon.tenants", "banner_upload_id", READERS | {"public"}, {"platform"}, {"tenant"}),
    ("salon.tenants", "chairs", READERS, {"platform"}, {"tenant"}),
    ("salon.tenants", "category_id", READERS, {"platform"}, {"tenant", "platform"}),
    *(
        ("salon.branches", column, READERS | {"public", "customer"}, {"tenant", "platform"},
         {"tenant", "platform"})
        for column in BRANCH_COLUMNS
    ),
    *(
        ("platform.tenant_categories", column, {"public", "tenant", "platform"}, {"platform"},
         {"platform"})
        for column in ("id", "name", "active", "position")
    ),
    ("platform.tenant_categories", "image_upload_id", {"public", "platform"}, {"platform"},
     {"platform"}),
    ("platform.tenant_categories", "created_at", {"platform"}, {"platform"}, {"platform"}),
]


@pytest.mark.parametrize("table, column, select, insert, update", COLUMN_PRIVILEGES)
def test_no_other_role_gained_anything(su, table, column, select, insert, update):
    for privilege, expected in (("SELECT", select), ("INSERT", insert), ("UPDATE", update)):
        holders = {
            role
            for role in ALL_ROLES
            if su.execute(
                "SELECT has_column_privilege(%s, %s, %s, %s)",
                (f"salon_{role}", table, column, privilege),
            ).fetchone()[0]
        }
        assert holders == expected, privilege


# The migration itself


def _access(connection) -> tuple:
    """Every column, table grant, column grant and policy of the three tables."""
    tables = ["salon.tenants", "salon.branches", "platform.tenant_categories"]
    columns = connection.execute(
        "SELECT a.attrelid::regclass::text, a.attname, a.attacl::text, c.relacl::text"
        " FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid"
        " WHERE a.attrelid = ANY(%s::regclass[]) AND a.attnum > 0 AND NOT a.attisdropped"
        " ORDER BY 1, 2",
        (tables,),
    ).fetchall()
    policies = connection.execute(
        "SELECT schemaname, tablename, policyname, roles::text, cmd, qual, with_check"
        " FROM pg_policies WHERE schemaname || '.' || tablename = ANY(%s) ORDER BY 1, 2, 3",
        (tables,),
    ).fetchall()
    return columns, policies


def test_the_downgrade_gives_back_exactly_what_was_there(empty_db):
    empty_db.upgrade("0040")
    with empty_db.superuser() as connection:
        before = _access(connection)
    empty_db.upgrade("0041")
    with empty_db.superuser() as connection:
        assert _access(connection) != before
    empty_db.downgrade("0040")
    with empty_db.superuser() as connection:
        assert _access(connection) == before
    empty_db.upgrade("0041")
