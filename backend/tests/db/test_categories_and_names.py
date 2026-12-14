"""Migration 0006: the seeded categories and the name rules."""

from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation, UniqueViolation
from sqlalchemy import text

from app.db.roles import DbRole

from .salon_data import make_salon

SEEDED = {"Hair", "Skin", "Nails", "Spa", "Grooming"}


@pytest.fixture
def salon(data):
    return make_salon(data)


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER, DbRole.TENANT])
def test_the_five_categories_are_there_with_descriptions(api, salon, role):
    scope = {"scope": salon.owner_scope} if role is DbRole.TENANT else {}
    with api.transaction(role, **scope) as session:
        rows = session.execute(
            text("SELECT name, description, active FROM platform.categories")
        ).all()
    seeded = {name: (description, active) for name, description, active in rows
              if name in SEEDED}
    assert set(seeded) == SEEDED
    assert all(description and active for description, active in seeded.values())


def test_the_migration_left_no_owner_policy_behind(su):
    assert su.execute(
        "SELECT policyname FROM pg_policies WHERE tablename = 'categories'"
        " AND 'salon_owner' = ANY(roles)"
    ).fetchall() == []


# (table, column) with a row of the salon that may be renamed.
NAMED = {
    "salon.tenants": ("name", "tenant"),
    "salon.branches": ("name", "branch"),
    "salon.services": ("name", "service"),
    "salon.stylists": ("display_name", "stylist"),
    "platform.categories": ("name", "category"),
}


@pytest.mark.parametrize("table", NAMED)
def test_names_are_1_to_120_characters(su, salon, table):
    column, attribute = NAMED[table]
    rename = f"UPDATE {table} SET {column} = %s WHERE id = %s"
    row = getattr(salon, attribute)
    for bad in ("", "x" * 121):
        with pytest.raises(CheckViolation):
            su.execute(rename, (bad, row))
    for good in ("x", uuid4().hex + "y" * 88):  # 1 and 120
        assert su.execute(rename, (good, row)).rowcount == 1


BRANCH = "INSERT INTO salon.branches (tenant_id, name) VALUES (%s, %s)"
SERVICE = (
    "INSERT INTO salon.services (tenant_id, name, price, duration_minutes)"
    " VALUES (%s, %s, 1, 1)"
)


@pytest.mark.parametrize("statement, taken", [(BRANCH, "Main"), (SERVICE, "Haircut")])
def test_a_name_is_used_once_per_business(su, data, salon, statement, taken):
    with pytest.raises(UniqueViolation):
        su.execute(statement, (salon.tenant, taken.upper()))
    su.execute(statement, (data.tenant(), taken))  # another business may
    su.execute(statement, (salon.tenant, f"{taken} 2"))


def test_salons_may_share_a_name(su):
    for _ in range(2):
        su.execute("INSERT INTO salon.tenants (name) VALUES ('Same Name')")


def test_the_seed_survives_a_downgrade_and_fills_an_empty_description(empty_db):
    empty_db.upgrade("0005")
    with empty_db.superuser() as connection:
        connection.execute("INSERT INTO platform.categories (name) VALUES ('hair')")
    count = "SELECT count(*), count(*) FILTER (WHERE description <> '') FROM platform.categories"
    for _ in range(2):
        empty_db.upgrade("0006")
        with empty_db.superuser() as connection:
            assert connection.execute(count).fetchone() == (5, 5)
        empty_db.downgrade("0005")
