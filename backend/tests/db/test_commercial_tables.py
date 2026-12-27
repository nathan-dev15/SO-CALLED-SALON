"""Migrations 0029 to 0035: seeds, what Super Admin may write, and what the database refuses."""

import pytest
from psycopg.errors import CheckViolation, InsufficientPrivilege, UniqueViolation

from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon
from .test_salon_isolation import refused, run, values

STATUS_TABLES = ("reward_policies", "membership_plans", "offers")
SINGLE_ACTIVE = ("reward_policies", "membership_plans")
NEW_DRAFT = {
    "reward_policies": "INSERT INTO platform.reward_policies (joining_points, max_redemption,"
                       " point_value, validity_days, status) VALUES (1, 1, 1, 1, :status)",
    "membership_plans": "INSERT INTO platform.membership_plans (price, credit_value,"
                        " duration_months, status) VALUES (1, 1, 1, :status)",
    "offers": "INSERT INTO platform.offers (name, eligibility, benefit, status)"
              " VALUES ('X', 'Y', 'Z', :status)",
}


@pytest.fixture
def fresh(empty_db):
    """Its own database: other tests of the session must not have touched the seeds."""
    empty_db.upgrade()
    with empty_db.superuser() as connection:
        yield connection


def test_the_seeds(fresh):
    def rows(query):
        return [tuple(map(str, row)) for row in fresh.execute(query).fetchall()]

    assert rows("SELECT from_amount, fee FROM platform.fee_slabs ORDER BY from_amount") == [
        ("0.00", "30.00"), ("200.00", "40.00"), ("500.00", "50.00"),
    ]
    assert rows("SELECT launch_waiver FROM platform.fee_settings") == [("True",)]
    assert rows(
        "SELECT joining_points, max_redemption, point_value, validity_days, status"
        " FROM platform.reward_policies"
    ) == [("250", "10", "1.00", "90", "active")]
    assert rows(
        "SELECT price, credit_value, duration_months, status FROM platform.membership_plans"
    ) == [("399.00", "500.00", "12", "active")]
    assert rows(
        "SELECT name, eligibility, benefit, status FROM platform.offers ORDER BY name"
    ) == [
        ("Launch waiver", "All marketplace bookings", "100% fee waiver", "active"),
        ("Pongal offer", "Chennai", "\u20b910 off", "draft"),
        ("Welcome rewards", "Verified customers", "250 points", "active"),
    ]
    assert fresh.execute("SELECT kind, config FROM platform.campaign_drafts").fetchall() == [
        ("referral", {"referrer_points": 500, "friend_points": 500, "invite_limit": 50})
    ]
    for table in ("salon.service_offers", "salon.reviews"):
        assert rows(f"SELECT count(*) FROM {table}") == [("0",)]


# Fees


def test_the_zero_slab_is_neither_deleted_nor_moved(admin, su):
    zero = "from_amount = 0"
    assert run(admin, DbRole.PLATFORM, f"DELETE FROM platform.fee_slabs WHERE {zero}") == 0
    refused(admin, DbRole.PLATFORM,
            f"UPDATE platform.fee_slabs SET from_amount = 1 WHERE {zero}", error=CheckViolation)
    assert run(admin, DbRole.PLATFORM,
               f"UPDATE platform.fee_slabs SET fee = 30 WHERE {zero}") == 1
    assert run(admin, DbRole.PLATFORM,
               "INSERT INTO platform.fee_slabs (from_amount, fee) VALUES (900, 60)") == 1
    assert run(admin, DbRole.PLATFORM,
               "DELETE FROM platform.fee_slabs WHERE from_amount = 900") == 1


@pytest.mark.parametrize(
    "values_, error",
    [("-1, 1", CheckViolation), ("700, -1", CheckViolation), ("200, 1", UniqueViolation)],
)
def test_a_bad_slab_is_refused(admin, values_, error):
    refused(admin, DbRole.PLATFORM,
            f"INSERT INTO platform.fee_slabs (from_amount, fee) VALUES ({values_})", error=error)


def test_the_waiver_is_switched_but_its_row_is_fixed(admin):
    flip = "UPDATE platform.fee_settings SET launch_waiver = NOT launch_waiver"
    assert run(admin, DbRole.PLATFORM, flip) == 1
    assert run(admin, DbRole.PLATFORM, flip) == 1
    for statement in (
        "DELETE FROM platform.fee_settings",
        "INSERT INTO platform.fee_settings (id) VALUES ('platform')",
        "UPDATE platform.fee_settings SET id = 'x'",
    ):
        refused(admin, DbRole.PLATFORM, statement)


# Draft, active, retired


@pytest.mark.parametrize("table", SINGLE_ACTIVE)
def test_at_most_one_is_active(admin, table):
    refused(admin, DbRole.PLATFORM, NEW_DRAFT[table], status="active", error=UniqueViolation)


@pytest.mark.parametrize("table", STATUS_TABLES)
def test_only_a_draft_can_be_deleted(admin, table):
    assert run(admin, DbRole.PLATFORM, NEW_DRAFT[table], status="draft") == 1
    assert run(admin, DbRole.PLATFORM, f"DELETE FROM platform.{table} WHERE status <> 'draft'") == 0
    assert run(admin, DbRole.PLATFORM, f"DELETE FROM platform.{table} WHERE status = 'draft'") >= 1
    refused(admin, DbRole.PLATFORM, NEW_DRAFT[table], status="archived", error=CheckViolation)


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO platform.campaign_drafts (kind, name) VALUES ('other', 'X')",
        "INSERT INTO platform.campaign_drafts (kind, name, config)"
        " VALUES ('package', 'X', '[]')",
    ],
)
def test_a_bad_campaign_is_refused(admin, statement):
    refused(admin, DbRole.PLATFORM, statement, error=CheckViolation)


def test_salon_roles_never_read_the_platform_configuration(api):
    for table in (*STATUS_TABLES, "fee_slabs", "fee_settings", "campaign_drafts"):
        for role in (DbRole.PUBLIC, DbRole.CUSTOMER, DbRole.TENANT):
            refused(api, role, f"SELECT 1 FROM platform.{table}")


# Moderation


@pytest.fixture
def moderated(data):
    """Two salons, each with one service offer and one review."""
    salons = make_salon(data), make_salon(data)
    for salon in salons:
        data.connection.execute(
            "INSERT INTO salon.service_offers"
            " (tenant_id, name, services, offer_price, starts_on, ends_on)"
            " VALUES (%s, 'Combo', 'Haircut', 299, '2027-01-01', '2027-01-31')",
            (salon.tenant,),
        )
        data.connection.execute(
            "INSERT INTO salon.reviews (tenant_id, customer_user_id, rating, body)"
            " VALUES (%s, %s, 5, 'Good')",
            (salon.tenant, data.user()),
        )
    return salons


@pytest.mark.parametrize(
    "table, status, other",
    [("service_offers", "blocked", "name"), ("reviews", "hidden", "rating")],
)
def test_super_admin_changes_the_status_only(admin, moderated, table, status, other):
    a, b = moderated
    seen = values(admin, DbRole.PLATFORM, f"SELECT tenant_id FROM salon.{table}")
    assert {a.tenant, b.tenant} <= set(seen)
    change = f"UPDATE salon.{table} SET status = :s WHERE tenant_id = :t"
    assert run(admin, DbRole.PLATFORM, change, s=status, t=a.tenant) == 1
    refused(admin, DbRole.PLATFORM, change, s="gone", t=a.tenant, error=CheckViolation)
    refused(admin, DbRole.PLATFORM, f"UPDATE salon.{table} SET {other} = {other}")
    refused(admin, DbRole.PLATFORM, f"DELETE FROM salon.{table}")
    refused(admin, DbRole.PLATFORM, f"INSERT INTO salon.{table} SELECT * FROM salon.{table}")


@pytest.mark.parametrize("table", ["service_offers", "reviews"])
def test_a_salon_reads_its_own_rows_and_writes_none(api, moderated, table):
    a, b = moderated
    query = f"SELECT tenant_id FROM salon.{table}"
    assert values(api, DbRole.TENANT, query, a.owner_scope) == [a.tenant]
    assert values(api, DbRole.TENANT, query, b.owner_scope) == [b.tenant]
    assert values(api, DbRole.TENANT, query, Scope()) == []
    refused(api, DbRole.TENANT, f"UPDATE salon.{table} SET status = status", a.owner_scope,
            error=InsufficientPrivilege)
    for role in (DbRole.PUBLIC, DbRole.CUSTOMER, DbRole.STYLIST):
        refused(api, role, query, a.stylist_scope)


def test_the_tables_refuse_bad_values(su, data):
    salon = make_salon(data)
    for statement in (
        "INSERT INTO salon.reviews (tenant_id, customer_user_id, rating)"
        f" VALUES ('{salon.tenant}', '{salon.owner}', 6)",
        "INSERT INTO salon.service_offers"
        " (tenant_id, name, services, offer_price, starts_on, ends_on)"
        f" VALUES ('{salon.tenant}', 'X', 'Y', 1, '2027-02-01', '2027-01-01')",
    ):
        with pytest.raises(CheckViolation):
            su.execute(statement)
