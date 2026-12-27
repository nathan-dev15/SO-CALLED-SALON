"""Migration 0022: row security, grants and integrity of `marketing.offers`.

Both scopes are covered: a salon-funded offer that names its tenant, and a
platform-funded campaign with no tenant at all.
"""

import pytest
from psycopg.errors import CheckViolation, ForeignKeyViolation

from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon
from .test_salon_isolation import refused, run, values

TABLES = ("offers", "offer_services")

INSERT_OFFER = (
    "INSERT INTO marketing.offers (tenant_id, name, discount_type, amount_off, status,"
    " moderation, starts_on, ends_on) VALUES (%s, %s, 'amount', 10, %s, %s,"
    " (now() AT TIME ZONE 'Asia/Kolkata')::date + %s,"
    " (now() AT TIME ZONE 'Asia/Kolkata')::date + %s) RETURNING id"
)


def offer(
    data,
    tenant=None,
    *,
    name: str = "Pongal offer",
    status: str = "active",
    moderation: str = "approved",
    first: int = -1,
    last: int = 30,
):
    """One offer. `tenant=None` makes a platform-funded campaign."""
    return data.scalar(INSERT_OFFER, (tenant, name, status, moderation, first, last))


def eligible(data, tenant, offer_id, service_id) -> None:
    data.connection.execute(
        "INSERT INTO marketing.offer_services (tenant_id, offer_id, service_id)"
        " VALUES (%s, %s, %s)",
        (tenant, offer_id, service_id),
    )


@pytest.fixture
def world(data):
    """Two salons, each with one live offer on its own service, and one campaign."""
    a, b = make_salon(data), make_salon(data)
    offers = {}
    for salon in (a, b):
        offers[salon.tenant] = offer(data, salon.tenant)
        eligible(data, salon.tenant, offers[salon.tenant], salon.service)
    return a, b, offers, offer(data, None, name="Launch waiver")


def seen(database, role, scope: Scope, table: str = "offers") -> set:
    column = "id" if table == "offers" else "offer_id"
    return set(values(database, role, f"SELECT {column} FROM marketing.{table}", scope))


# Row security is on at all, with policies


@pytest.mark.parametrize("table", TABLES)
def test_forced_row_security_and_a_policy_per_table(su, table):
    enabled, forced, policies = su.execute(
        "SELECT c.relrowsecurity, c.relforcerowsecurity,"
        " (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid)"
        " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'marketing' AND c.relname = %s",
        (table,),
    ).fetchone()
    assert enabled and forced and policies > 0


# Tenant isolation: the point of the task


def test_a_salon_never_sees_another_salons_offer(api, world):
    a, b, offers, campaign = world
    for own, other in ((a, b), (b, a)):
        for role in (DbRole.TENANT, DbRole.STYLIST):
            scope = own.owner_scope if role is DbRole.TENANT else own.stylist_scope
            assert seen(api, role, scope) == {offers[own.tenant]}
            assert offers[other.tenant] not in seen(api, role, scope)
            # A platform campaign is not a salon's row either.
            assert campaign not in seen(api, role, scope)
            assert seen(api, role, scope, "offer_services") == {offers[own.tenant]}


@pytest.mark.parametrize("role", [DbRole.TENANT, DbRole.STYLIST])
def test_without_a_tenant_context_a_salon_sees_nothing(api, world, role):
    assert seen(api, role, Scope()) == set()


def test_a_salon_cannot_write_another_salons_offer(api, data, world):
    a, b, offers, _ = world
    rename = "UPDATE marketing.offers SET name = 'Taken' WHERE id = :id"
    assert run(api, DbRole.TENANT, rename, a.owner_scope, id=offers[b.tenant]) == 0
    assert run(api, DbRole.TENANT, rename, a.owner_scope, id=offers[a.tenant]) == 1
    assert data.scalar(
        "SELECT name FROM marketing.offers WHERE id = %s", (offers[b.tenant],)
    ) == "Pongal offer"
    refused(
        api, DbRole.TENANT,
        "INSERT INTO marketing.offers (tenant_id, name, discount_type, amount_off,"
        " starts_on, ends_on) VALUES (:t, 'X', 'amount', 5, '2027-01-01', '2027-01-31')",
        a.owner_scope, t=b.tenant,
    )


def test_an_offer_cannot_be_moved_to_another_salon_or_to_the_platform(api, world):
    a, b, _, _ = world
    for value in (f"'{b.tenant}'", "NULL"):
        refused(
            api, DbRole.TENANT, f"UPDATE marketing.offers SET tenant_id = {value}", a.owner_scope
        )


def test_a_salon_cannot_approve_or_unblock_its_own_offer(api, data, world):
    a, _, offers, _ = world
    refused(api, DbRole.TENANT, "UPDATE marketing.offers SET moderation = 'approved'",
            a.owner_scope)
    data.connection.execute(
        "UPDATE marketing.offers SET moderation = 'blocked' WHERE id = %s", (offers[a.tenant],)
    )
    # It may still pause or redraft a blocked offer; it just cannot lift the block.
    assert run(api, DbRole.TENANT, "UPDATE marketing.offers SET status = 'paused'",
               a.owner_scope) == 1
    assert data.scalar(
        "SELECT moderation FROM marketing.offers WHERE id = %s", (offers[a.tenant],)
    ) == "blocked"


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize(
    "role", [DbRole.PUBLIC, DbRole.CUSTOMER, DbRole.STYLIST, DbRole.TENANT, DbRole.PLATFORM]
)
def test_nobody_deletes_an_offer(api, admin, data, world, role, table):
    database = admin if role is DbRole.PLATFORM else api
    scope = world[0].owner_scope if role is DbRole.TENANT else Scope()
    statement = f"DELETE FROM marketing.{table}"
    if (role, table) == (DbRole.TENANT, "offer_services"):
        # The owner may replace its own service list, but not reach another tenant's.
        assert run(api, role, statement, scope) == 1
        return
    if (role, table) == (DbRole.PLATFORM, "offers"):
        # Migration 0032: Super Admin discards its own drafts only. The live offers and a
        # salon's draft stay.
        offer(data, None, name="Unused draft", status="draft")
        offer(data, world[0].tenant, name="Salon draft", status="draft")
        assert run(database, role, statement, scope) == 1
        return
    refused(database, role, statement, scope)


def test_an_eligible_service_cannot_point_at_another_salons_service(api, world):
    a, b, offers, _ = world
    add = ("INSERT INTO marketing.offer_services (tenant_id, offer_id, service_id)"
           " VALUES (:t, :o, :s)")
    refused(api, DbRole.TENANT, add, a.owner_scope, error=ForeignKeyViolation,
            t=a.tenant, o=offers[a.tenant], s=b.service)
    refused(api, DbRole.TENANT, add, a.owner_scope, error=ForeignKeyViolation,
            t=a.tenant, o=offers[b.tenant], s=a.service)


# What a marketplace visitor may read


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
def test_a_visitor_reads_live_offers_of_listed_salons_and_the_platform(api, world, role):
    a, b, offers, campaign = world
    visible = seen(api, role, Scope())
    assert {offers[a.tenant], offers[b.tenant], campaign} <= visible


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
@pytest.mark.parametrize(
    "hidden",
    [
        dict(status="draft"),
        dict(status="paused"),
        dict(moderation="blocked"),
        dict(first=-30, last=-1),  # ended yesterday
        dict(first=1, last=30),  # starts tomorrow
    ],
)
def test_a_visitor_reads_no_offer_that_is_not_live(api, data, world, role, hidden):
    salon = world[0]
    for tenant in (salon.tenant, None):  # a salon's offer and a platform campaign
        assert offer(data, tenant, **hidden) not in seen(api, role, Scope())


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
@pytest.mark.parametrize("state", [dict(approved=False), dict(status="suspended")])
def test_a_visitor_reads_no_offer_of_an_unlisted_salon(api, data, role, state):
    hidden = make_salon(data, **state)
    unlisted = offer(data, hidden.tenant)
    eligible(data, hidden.tenant, unlisted, hidden.service)
    assert unlisted not in seen(api, role, Scope())
    assert unlisted not in seen(api, role, Scope(), "offer_services")


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.CUSTOMER])
def test_a_visitor_writes_nothing_and_reads_no_redemption_limit(api, world, role):
    refused(api, role, "SELECT redemption_limit FROM marketing.offers")
    refused(api, role, "UPDATE marketing.offers SET name = 'x'")
    refused(api, role, "INSERT INTO marketing.offers (name, discount_type, amount_off,"
                       " starts_on, ends_on) VALUES ('X', 'amount', 5, '2027-01-01',"
                       " '2027-01-31')")
    refused(api, role, "INSERT INTO marketing.offer_services (tenant_id, offer_id,"
                       " service_id) VALUES (gen_random_uuid(), gen_random_uuid(),"
                       " gen_random_uuid())")


# Super Admin


def test_super_admin_reads_every_offer_and_creates_platform_ones_only(admin, world):
    a, b, offers, campaign = world
    assert {offers[a.tenant], offers[b.tenant], campaign} <= seen(admin, DbRole.PLATFORM, Scope())
    create = ("INSERT INTO marketing.offers (tenant_id, name, discount_type, amount_off,"
              " starts_on, ends_on) VALUES (:t, 'Welcome rewards', 'amount', 250,"
              " '2027-01-01', '2027-01-31')")
    assert run(admin, DbRole.PLATFORM, create, Scope(), t=None) == 1
    refused(admin, DbRole.PLATFORM, create, Scope(), t=a.tenant)


def test_super_admin_moderates_any_offer_but_never_reassigns_it(admin, data, world):
    a, _, offers, _ = world
    assert run(admin, DbRole.PLATFORM,
               "UPDATE marketing.offers SET moderation = 'blocked' WHERE id = :id",
               Scope(), id=offers[a.tenant]) == 1
    assert data.scalar(
        "SELECT moderation FROM marketing.offers WHERE id = %s", (offers[a.tenant],)
    ) == "blocked"
    for column in ("tenant_id = NULL", "stylist_id = NULL"):
        refused(admin, DbRole.PLATFORM, f"UPDATE marketing.offers SET {column}")
    refused(admin, DbRole.PLATFORM, "INSERT INTO marketing.offer_services (tenant_id,"
                                    " offer_id, service_id) VALUES (:t, :o, :s)",
            Scope(), t=a.tenant, o=offers[a.tenant], s=a.service)


def test_the_worker_and_rate_limit_roles_have_no_offer_access(api, worker, world):
    refused(worker, None, "SELECT 1 FROM marketing.offers", Scope(tenant_id=world[0].tenant))
    refused(api, DbRole.RATELIMIT, "SELECT 1 FROM marketing.offers")


# Integrity the policies cannot express


@pytest.mark.parametrize(
    "columns, values_",
    [
        # Two value columns at once, and none at all.
        ("discount_type, amount_off, percent_off", "'amount', 10, 20"),
        ("discount_type", "'amount'"),
        ("discount_type, percent_off", "'amount', 20"),
        ("discount_type, percent_off", "'percent', 120"),
        ("discount_type, amount_off", "'amount', 0"),
        ("discount_type, amount_off, status", "'amount', 10, 'archived'"),
        ("discount_type, amount_off, moderation", "'amount', 10, 'pending'"),
        ("discount_type, amount_off, redemption_limit", "'amount', 10, 0"),
        ("discount_type, amount_off, daily_from_minute, daily_to_minute",
         "'amount', 10, 600, 600"),
        ("discount_type, amount_off, daily_to_minute", "'amount', 10, 1441"),
    ],
)
def test_a_malformed_offer_is_refused(su, columns, values_):
    with pytest.raises(CheckViolation):
        su.execute(
            f"INSERT INTO marketing.offers (name, starts_on, ends_on, {columns})"
            f" VALUES ('X', '2027-01-01', '2027-01-31', {values_})"
        )


def test_the_validity_window_must_run_forwards(su):
    with pytest.raises(CheckViolation):
        su.execute(
            "INSERT INTO marketing.offers (name, discount_type, amount_off, starts_on, ends_on)"
            " VALUES ('X', 'amount', 10, '2027-01-31', '2027-01-01')"
        )


def test_a_platform_campaign_cannot_name_a_stylist(su, data):
    salon = make_salon(data)
    with pytest.raises(CheckViolation):
        su.execute(
            "INSERT INTO marketing.offers (stylist_id, name, discount_type, amount_off,"
            " starts_on, ends_on) VALUES (%s, 'X', 'amount', 10, '2027-01-01', '2027-01-31')",
            (salon.stylist,),
        )


def test_an_offer_cannot_name_another_salons_stylist(su, data):
    a, b = make_salon(data), make_salon(data)
    with pytest.raises(ForeignKeyViolation):
        su.execute(
            "INSERT INTO marketing.offers (tenant_id, stylist_id, name, discount_type,"
            " amount_off, starts_on, ends_on)"
            " VALUES (%s, %s, 'X', 'amount', 10, '2027-01-01', '2027-01-31')",
            (a.tenant, b.stylist),
        )


def test_an_owner_sets_its_own_happy_hour_and_redemption_limit(api, data, world):
    a, _, offers, _ = world
    assert run(
        api, DbRole.TENANT,
        "UPDATE marketing.offers SET daily_from_minute = 540, daily_to_minute = 1200,"
        " redemption_limit = 50, discount_type = 'percent', percent_off = 20,"
        " amount_off = NULL",
        a.owner_scope,
    ) == 1
    assert data.scalar(
        "SELECT percent_off FROM marketing.offers WHERE id = %s", (offers[a.tenant],)
    ) == 20


def test_updated_at_is_kept_current_by_the_trigger(api, data, world):
    a, _, offers, _ = world
    run(api, DbRole.TENANT, "UPDATE marketing.offers SET name = 'Renamed'", a.owner_scope)
    assert data.scalar(
        "SELECT updated_at > created_at FROM marketing.offers WHERE id = %s",
        (offers[a.tenant],),
    )


def test_a_stylist_writes_no_offer(api, world):
    salon = world[0]
    for statement in (
        "UPDATE marketing.offers SET status = 'active'",
        "INSERT INTO marketing.offers (tenant_id, name, discount_type, amount_off, starts_on,"
        " ends_on) VALUES (:t, 'X', 'amount', 5, '2027-01-01', '2027-01-31')",
        "DELETE FROM marketing.offer_services",
    ):
        refused(api, DbRole.STYLIST, statement, salon.stylist_scope, t=salon.tenant)
