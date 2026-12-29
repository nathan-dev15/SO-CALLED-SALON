"""Migration 0038 on a real database: the seeded list, the count and who may touch it."""

from uuid import uuid4

import pytest
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from app.db.roles import DbRole
from app.modules.tenant_categories import repository

from .test_salon_isolation import refused

_ALL = repository.CategoryFilters()


def _list(admin, **options):
    values = {"limit": 50, "offset": 0, "filters": _ALL, "sort": "order", "desc": False}
    with admin.transaction(DbRole.PLATFORM) as session:
        return [
            (item.name, item.position, tenants)
            for item, tenants in repository.categories(session, **values | options)
        ]


def test_the_seeded_list_in_order(admin):
    found = _list(admin)
    assert len(found) == 16
    assert found[0] == ("Unisex Salon", 10, 0)
    assert found[2][0] == "Men's Salon / Barber Shop"
    assert found[-1] == ("Beauty Academy", 160, 0)


def test_tenants_are_counted_and_a_used_category_cannot_be_removed(admin, data, su):
    tenant = data.tenant()
    (spa,) = su.execute(
        "SELECT id FROM platform.tenant_categories WHERE name = 'Spa'"
    ).fetchone()
    su.execute("UPDATE salon.tenants SET category_id = %s WHERE id = %s", (spa, tenant))
    assert ("Spa", 40, 1) in _list(admin)
    assert _list(admin, sort="tenants", desc=True)[0][0] == "Spa"
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.tenants_in(session, spa) == 1
    with pytest.raises(ForeignKeyViolation):
        su.execute("DELETE FROM platform.tenant_categories WHERE id = %s", (spa,))


def test_a_name_is_unique_whatever_its_capitals(admin, su):
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.name_taken(session, "SPA")
        assert repository.next_position(session) == 170
    with pytest.raises(UniqueViolation):
        su.execute(
            "INSERT INTO platform.tenant_categories (id, name) VALUES (%s, 'spa')", (uuid4(),)
        )


def test_stylists_and_customers_do_not_reach_it(api):
    # The owner reads it since 0041: test_shop_profile_tables.py.
    for role in (DbRole.STYLIST, DbRole.CUSTOMER):
        refused(api, role, "SELECT name FROM platform.tenant_categories")


def test_the_public_sees_only_active_ones_with_a_picture(api, su):
    su.execute(
        "UPDATE platform.tenant_categories SET image_upload_id = gen_random_uuid()"
        " WHERE name IN ('Spa', 'Unisex Salon', 'Nail Studio')"
    )
    su.execute("UPDATE platform.tenant_categories SET active = false WHERE name = 'Spa'")
    with api.transaction(DbRole.PUBLIC) as session:
        assert [c.name for c in repository.with_images(session)] == [
            "Unisex Salon", "Nail Studio",
        ]
    refused(api, DbRole.PUBLIC, "UPDATE platform.tenant_categories SET name = 'x'")
    refused(api, DbRole.PUBLIC, "SELECT created_at FROM platform.tenant_categories")

