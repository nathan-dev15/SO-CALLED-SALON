"""Migration 0040: the GST code seeds, what the Super Admin may write, and what the DB refuses."""

import pytest
from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation

from app.db.roles import DbRole

from .test_salon_isolation import refused, run


@pytest.fixture
def fresh(empty_db):
    """Its own database: other tests of the session must not have touched the seeds."""
    empty_db.upgrade()
    with empty_db.superuser() as connection:
        yield connection


def test_the_seeds(fresh):
    rows = [
        tuple(map(str, row))
        for row in fresh.execute(
            "SELECT code, rate, itc_allowed, used_for FROM platform.gst_codes ORDER BY code"
        ).fetchall()
    ]
    assert rows == [
        ("998314", "18.00", "True", "platform_fee"),
        ("998315", "18.00", "True", "platform_fee"),
        ("999721", "5.00", "False", "salon_service"),
        ("999722", "5.00", "False", "salon_service"),
        ("999723", "5.00", "False", "salon_service"),
        ("999729", "5.00", "False", "salon_service"),
    ]


def test_a_duplicate_code_is_refused(fresh):
    with pytest.raises(UniqueViolation):
        fresh.execute(
            "INSERT INTO platform.gst_codes (code, name, rate, itc_allowed, used_for)"
            " VALUES ('999721', 'Dup', 5, false, 'salon_service')"
        )


@pytest.mark.parametrize(
    "code, rate, used_for",
    [
        ("12345", "5", "salon_service"),  # five digits
        ("1234567", "5", "salon_service"),  # seven digits
        ("99972a", "5", "salon_service"),  # a non-digit
        ("555555", "-1", "salon_service"),  # rate below 0
        ("555555", "101", "salon_service"),  # rate above 100
        ("555555", "5", "other"),  # used_for not one of the two values
    ],
)
def test_a_bad_code_is_refused(fresh, code, rate, used_for):
    with pytest.raises(CheckViolation):
        fresh.execute(
            "INSERT INTO platform.gst_codes (code, name, rate, itc_allowed, used_for)"
            f" VALUES ('{code}', 'X', {rate}, false, '{used_for}')"
        )


def test_a_code_a_category_points_at_cannot_be_deleted(fresh):
    fresh.execute(
        "INSERT INTO platform.gst_codes (code, name, rate, itc_allowed, used_for)"
        " VALUES ('555555', 'Linked', 5, false, 'salon_service')"
    )
    fresh.execute(
        "INSERT INTO platform.categories (name, gst_code_id)"
        " VALUES ('FK Cat', (SELECT id FROM platform.gst_codes WHERE code = '555555'))"
    )
    with pytest.raises(ForeignKeyViolation):
        fresh.execute("DELETE FROM platform.gst_codes WHERE code = '555555'")


def test_salon_platform_writes_and_salon_roles_cannot_read(admin, api):
    insert = (
        "INSERT INTO platform.gst_codes (code, name, rate, itc_allowed, used_for)"
        " VALUES ('555556', 'CRUD', 12, false, 'salon_service')"
    )
    assert run(admin, DbRole.PLATFORM, insert) == 1
    update = "UPDATE platform.gst_codes SET rate = 13 WHERE code = '555556'"
    assert run(admin, DbRole.PLATFORM, update) == 1
    delete = "DELETE FROM platform.gst_codes WHERE code = '555556'"
    assert run(admin, DbRole.PLATFORM, delete) == 1
    for role in (DbRole.PUBLIC, DbRole.CUSTOMER, DbRole.TENANT):
        refused(api, role, "SELECT 1 FROM platform.gst_codes")
