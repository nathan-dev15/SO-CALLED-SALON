"""Migration 0046: a stylist's own price, duration and buffer for a service, the daily limit, and
the buffer kept free after a booking."""

from datetime import timedelta
from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation, ExclusionViolation, ForeignKeyViolation, UniqueViolation
from sqlalchemy import text

from app.db.roles import DbRole
from app.db.session import Scope, api_database

from .booking_data import appointment, at, hold
from .conftest import Data
from .salon_data import make_salon
from .test_salon_isolation import refused, run, values

TERMS = "salon.stylist_service_terms"
LIMITS = "salon.stylist_daily_limits"
TABLES = (TERMS, LIMITS)
VALUE = {TERMS: ("buffer_minutes", 10), LIMITS: ("daily_limit", 3)}
CLAIM_END = "SELECT upper(during) FROM booking.stylist_claims WHERE booking_key = %s"


@pytest.fixture
def salon(data):
    return make_salon(data)


@pytest.fixture
def other(data):
    return make_salon(data)


def customer_scope(data, salon) -> Scope:
    return Scope(user_id=data.user(), tenant_id=salon.tenant)


def row(table: str, salon, stylist=None) -> dict:
    key = {"tenant_id": salon.tenant, "stylist_id": stylist or salon.stylist}
    if table == TERMS:
        return key | {"service_id": salon.service, "price": 450, "duration_minutes": 45,
                      "buffer_minutes": 10}
    return key | {"daily_limit": 3}


def insert(table: str, values_: dict) -> str:
    names = ", ".join(values_)
    return f"INSERT INTO {table} ({names}) VALUES ({', '.join(f':{n}' for n in values_)})"


def add(data, table: str, salon, stylist=None, **change) -> None:
    values_ = row(table, salon, stylist) | change
    marks = ", ".join(f"%({name})s" for name in values_)
    data.connection.execute(
        f"INSERT INTO {table} ({', '.join(values_)}) VALUES ({marks})", values_
    )


# Constraints


@pytest.mark.parametrize(
    "column, value",
    [("price", -1), ("duration_minutes", 0), ("duration_minutes", 1441),
     ("buffer_minutes", -1), ("buffer_minutes", 121)],
)
def test_terms_out_of_range_are_refused(data, salon, column, value):
    with pytest.raises(CheckViolation):
        add(data, TERMS, salon, **{column: value})


@pytest.mark.parametrize("value", [0, 101, -1])
def test_a_daily_limit_is_one_to_a_hundred(data, salon, value):
    with pytest.raises(CheckViolation):
        add(data, LIMITS, salon, daily_limit=value)


def test_price_and_duration_may_follow_the_service(data, salon):
    data.connection.execute(
        "INSERT INTO salon.stylist_service_terms (tenant_id, stylist_id, service_id)"
        " VALUES (%s, %s, %s)",
        (salon.tenant, salon.stylist, salon.service),
    )
    stored = data.connection.execute(
        "SELECT price, duration_minutes, buffer_minutes FROM salon.stylist_service_terms"
        " WHERE stylist_id = %s",
        (salon.stylist,),
    ).fetchone()
    assert stored == (None, None, 0)


@pytest.mark.parametrize("table", TABLES)
def test_one_row_per_key_and_the_ends_of_the_ranges(data, salon, table):
    top = {TERMS: {"price": 0, "duration_minutes": 1440, "buffer_minutes": 120},
           LIMITS: {"daily_limit": 100}}[table]
    add(data, table, salon, **top)
    with pytest.raises(UniqueViolation):
        add(data, table, salon)
    add(data, table, salon, salon.colleague)


@pytest.mark.parametrize("table", TABLES)
def test_a_row_cannot_point_at_another_salon(data, salon, other, table):
    with pytest.raises(ForeignKeyViolation):
        add(data, table, salon, other.stylist)
    if table == TERMS:
        with pytest.raises(ForeignKeyViolation):
            add(data, table, salon, service_id=other.service)


# Isolation


@pytest.mark.parametrize("table", TABLES)
def test_an_owner_writes_their_own_salon(api, salon, table):
    column, value = VALUE[table]
    values_ = row(table, salon)
    assert run(api, DbRole.TENANT, insert(table, values_), salon.owner_scope, **values_) == 1
    update = f"UPDATE {table} SET {column} = :value WHERE stylist_id = :s"
    changed = run(api, DbRole.TENANT, update, salon.owner_scope, value=value + 1, s=salon.stylist)
    assert changed == 1
    delete = f"DELETE FROM {table} WHERE stylist_id = :s"
    assert run(api, DbRole.TENANT, delete, salon.owner_scope, s=salon.stylist) == 1


@pytest.mark.parametrize("table", TABLES)
def test_an_owner_cannot_touch_another_salon(api, data, salon, other, table):
    add(data, table, other)
    column, value = VALUE[table]
    scope = salon.owner_scope
    assert values(api, DbRole.TENANT, f"SELECT stylist_id FROM {table}", scope) == []
    update = f"UPDATE {table} SET {column} = :value WHERE tenant_id = :t"
    assert run(api, DbRole.TENANT, update, scope, value=value, t=other.tenant) == 0
    delete = f"DELETE FROM {table} WHERE tenant_id = :t"
    assert run(api, DbRole.TENANT, delete, scope, t=other.tenant) == 0
    values_ = row(table, other, other.colleague)
    refused(api, DbRole.TENANT, insert(table, values_), scope, **values_)


@pytest.mark.parametrize("table", TABLES)
def test_an_owner_cannot_move_a_row_to_another_key(api, data, salon, table):
    add(data, table, salon)
    refused(api, DbRole.TENANT, f"UPDATE {table} SET stylist_id = :s", salon.owner_scope,
            s=salon.colleague)


@pytest.mark.parametrize("table", TABLES)
def test_who_reads_and_nobody_else_writes(api, data, salon, other, table):
    for owner_of in (salon, other):
        add(data, table, owner_of)
        add(data, table, owner_of, owner_of.colleague)
    read = f"SELECT stylist_id FROM {table} WHERE tenant_id = :t"
    customer = customer_scope(data, salon)
    seen = values(api, DbRole.CUSTOMER, read, customer, t=salon.tenant)
    assert set(seen) == {salon.stylist, salon.colleague}
    own = values(api, DbRole.STYLIST, f"SELECT stylist_id FROM {table}", salon.stylist_scope)
    assert own == [salon.stylist]
    column, value = VALUE[table]
    for role, scope in ((DbRole.CUSTOMER, customer), (DbRole.STYLIST, salon.stylist_scope)):
        values_ = row(table, salon)
        refused(api, role, insert(table, values_), scope, **values_)
        refused(api, role, f"UPDATE {table} SET {column} = :value", scope, value=value)
        refused(api, role, f"DELETE FROM {table}", scope)


@pytest.mark.parametrize("table", TABLES)
def test_an_unlisted_salon_and_an_inactive_stylist_are_hidden_from_customers(
    api, data, salon, table
):
    hidden = make_salon(data, approved=False)
    add(data, table, hidden)
    add(data, table, salon)
    data.connection.execute(
        "UPDATE salon.stylists SET active = false WHERE id = %s", (salon.stylist,)
    )
    for target in (hidden, salon):
        scope = customer_scope(data, target)
        assert values(api, DbRole.CUSTOMER, f"SELECT stylist_id FROM {table}"
                      " WHERE tenant_id = :t", scope, t=target.tenant) == []


def test_the_public_reads_prices_and_exclusions_of_listed_salons_only(api, data, salon):
    hidden = make_salon(data, approved=False)
    suspended = make_salon(data, status="suspended")
    for each in (salon, hidden, suspended):
        add(data, TERMS, each)
        data.connection.execute(
            "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
            " VALUES (%s, %s, %s)",
            (each.tenant, each.colleague, each.service),
        )
    for table, stylist in (("salon.stylist_service_terms", salon.stylist),
                           ("salon.stylist_service_exclusions", salon.colleague)):
        query = f"SELECT stylist_id FROM {table} WHERE tenant_id = ANY(:t)"
        tenants = [salon.tenant, hidden.tenant, suspended.tenant]
        assert values(api, DbRole.PUBLIC, query, t=tenants) == [stylist]
    query = "SELECT price FROM salon.stylist_service_terms WHERE tenant_id = :t"
    assert values(api, DbRole.PUBLIC, query, t=salon.tenant) == [450]


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT duration_minutes FROM salon.stylist_service_terms",
        "SELECT buffer_minutes FROM salon.stylist_service_terms",
        "SELECT daily_limit FROM salon.stylist_daily_limits",
        "DELETE FROM salon.stylist_service_terms",
    ],
)
def test_the_public_reads_nothing_else(api, statement):
    refused(api, DbRole.PUBLIC, statement)


# The buffer on bookings


def test_a_booking_starts_with_no_buffer(data, salon):
    booked = appointment(data, salon, data.user())
    held = hold(data, salon, data.user(), start=60)
    assert data.scalar("SELECT buffer_minutes FROM booking.appointments WHERE id = %s",
                       (booked,)) == 0
    assert data.scalar("SELECT buffer_minutes FROM booking.holds WHERE id = %s", (held,)) == 0


@pytest.mark.parametrize("table", ["appointments", "holds"])
@pytest.mark.parametrize("minutes", [-1, 121])
def test_a_buffer_out_of_range_is_refused(data, salon, table, minutes):
    if table == "holds":
        hold(data, salon, data.user(), claim=False)
    else:
        appointment(data, salon, data.user(), status="cancelled")
    with pytest.raises(CheckViolation):
        data.connection.execute(f"UPDATE booking.{table} SET buffer_minutes = %s", (minutes,))


def buffered(data, salon, start: int, buffer: int, claimed: int, stylist=None):
    """An appointment of 30 minutes with `buffer`, and a claim that keeps `claimed` after it."""
    appointment_id, stylist = uuid4(), stylist or salon.stylist
    with data.connection.transaction():
        data.connection.execute(
            "INSERT INTO booking.appointments (id, tenant_id, customer_id, branch_id,"
            " stylist_id, starts_at, ends_at, total, buffer_minutes)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, %s)",
            (appointment_id, salon.tenant, data.user(), salon.branch, stylist, at(start),
             at(start + 30), buffer),
        )
        data.connection.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            " appointment_id) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, stylist, at(start), at(start + 30 + claimed), appointment_id,
             appointment_id),
        )
    return appointment_id


@pytest.mark.parametrize("claimed", [0, 10, 20])
def test_the_claim_of_an_appointment_covers_exactly_its_buffer(data, salon, claimed):
    with pytest.raises(CheckViolation, match="matching stylist claim"):
        buffered(data, salon, 0, 15, claimed)


@pytest.mark.parametrize("start", [30, 44, -31, -44])
def test_nothing_is_booked_inside_a_buffer(data, salon, start):
    """In both directions: after the booking, and a buffer of its own running into it."""
    buffered(data, salon, 0, 15, 15)
    with pytest.raises(ExclusionViolation):
        buffered(data, salon, start, 15, 15)


def test_the_next_booking_starts_when_the_buffer_ends(data, salon):
    buffered(data, salon, 0, 15, 15)
    buffered(data, salon, 45, 15, 15)
    buffered(data, salon, -45, 15, 15)
    buffered(data, salon, 30, 0, 0, stylist=salon.colleague)


def test_a_customer_stores_and_moves_the_buffer(api, data, salon):
    customer = data.user()
    booked = appointment(data, salon, customer)
    scope = Scope(user_id=customer, tenant_id=salon.tenant)
    with api.transaction(DbRole.CUSTOMER, scope) as session:
        session.execute(text("DELETE FROM booking.stylist_claims WHERE appointment_id = :a"),
                        {"a": booked})
        session.execute(text("UPDATE booking.appointments SET buffer_minutes = 20 WHERE id = :a"),
                        {"a": booked})
        session.execute(
            text(
                "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
                " appointment_id) VALUES (:t, :s, tstzrange(:from, :to, '[)'), :a, :a)"
            ),
            {"t": salon.tenant, "s": salon.stylist, "from": at(0), "to": at(50), "a": booked},
        )
    assert data.scalar(CLAIM_END, (booked,)) == at(50)


def test_owners_do_not_change_a_buffer(api, data, salon):
    appointment(data, salon, data.user())
    refused(api, DbRole.TENANT, "UPDATE booking.appointments SET buffer_minutes = 5",
            salon.owner_scope)


# Old data


def test_bookings_made_before_0046_stay_valid_and_can_still_be_changed(empty_db):
    empty_db.upgrade("0045")
    with empty_db.superuser() as connection:
        data = Data(connection)
        salon = make_salon(data)
        owner_scope = salon.owner_scope
        people = {name: data.user() for name in ("cancel", "complete", "move", "gone", "held")}
        booked = {
            "cancel": appointment(data, salon, people["cancel"], 0),
            "complete": appointment(data, salon, people["complete"], 30),
            "move": appointment(data, salon, people["move"], 60),
            "gone": appointment(data, salon, people["gone"], 90, status="cancelled"),
        }
        held = hold(data, salon, people["held"], 120, expires="1 hour")
        claims = "SELECT booking_key, during::text FROM booking.stylist_claims ORDER BY 1"
        before = connection.execute(claims).fetchall()

        empty_db.upgrade()

        assert connection.execute(claims).fetchall() == before
        assert len(before) == 4
        assert data.scalar("SELECT count(*) FROM booking.appointments"
                           " WHERE buffer_minutes = 0") == 4
        assert data.scalar("SELECT buffer_minutes FROM booking.holds WHERE id = %s", (held,)) == 0
        # The deferred check runs again on any update, so this re-checks every old row.
        connection.execute("UPDATE booking.appointments SET total = total")
        connection.execute("UPDATE booking.stylist_claims SET booking_key = booking_key")

        database = api_database(empty_db.url("DATABASE_URL"))
        try:
            _cancel(database, salon, people["cancel"], booked["cancel"])
            assert run(database, DbRole.TENANT, "UPDATE booking.appointments"
                       " SET status = 'completed' WHERE id = :a", owner_scope,
                       a=booked["complete"]) == 1
            _move(database, salon, people["move"], booked["move"], at(300))
        finally:
            database.dispose()

        status = "SELECT status FROM booking.appointments WHERE id = %s"
        assert data.scalar(status, (booked["cancel"],)) == "cancelled"
        assert data.scalar(status, (booked["complete"],)) == "completed"
        assert data.scalar(status, (booked["gone"],)) == "cancelled"
        assert data.scalar(CLAIM_END, (booked["move"],)) == at(330)
        assert data.scalar(CLAIM_END, (held,)) == at(150)


def _cancel(database, salon, customer, appointment_id) -> None:
    scope = Scope(user_id=customer, tenant_id=salon.tenant)
    with database.transaction(DbRole.CUSTOMER, scope) as session:
        session.execute(
            text("UPDATE booking.appointments SET status = 'cancelled', cancelled_at = now()"
                 " WHERE id = :a"),
            {"a": appointment_id},
        )
        session.execute(text("DELETE FROM booking.stylist_claims WHERE appointment_id = :a"),
                        {"a": appointment_id})


def _move(database, salon, customer, appointment_id, start) -> None:
    scope = Scope(user_id=customer, tenant_id=salon.tenant)
    parameters = {"a": appointment_id, "t": salon.tenant, "s": salon.stylist, "from": start,
                  "to": start + timedelta(minutes=30)}
    with database.transaction(DbRole.CUSTOMER, scope) as session:
        session.execute(text("DELETE FROM booking.stylist_claims WHERE appointment_id = :a"),
                        parameters)
        session.execute(
            text("UPDATE booking.appointments SET starts_at = :from, ends_at = :to"
                 " WHERE id = :a"),
            parameters,
        )
        session.execute(
            text("INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during,"
                 " booking_key, appointment_id)"
                 " VALUES (:t, :s, tstzrange(:from, :to, '[)'), :a, :a)"),
            parameters,
        )
