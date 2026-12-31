"""Migrations 0042 and 0043: date hours, time blocks, booking rules, services a stylist does not
perform, and the salon's switch for stylist editing."""

from datetime import date
from uuid import uuid4

import pytest
from psycopg.errors import (
    CheckViolation,
    ExclusionViolation,
    ForeignKeyViolation,
    StringDataRightTruncation,
    UniqueViolation,
)
from sqlalchemy.exc import IntegrityError

from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon
from .test_salon_isolation import refused, run, values

DAY = date(2027, 3, 3)

DATED = ("stylist_date_hours", "stylist_time_blocks")
TABLES = (*DATED, "stylist_booking_rules", "stylist_service_exclusions")


@pytest.fixture
def salon(data):
    return make_salon(data)


@pytest.fixture
def other(data):
    return make_salon(data)


def customer_scope(data, salon) -> Scope:
    return Scope(user_id=data.user(), tenant_id=salon.tenant)


def insert(table: str, salon, stylist=None, **change) -> tuple[str, dict]:
    """A valid insert of one row for `salon`'s stylist, with `change` over its values."""
    row = {"tenant_id": salon.tenant, "stylist_id": stylist or salon.stylist}
    if table in DATED:
        row |= {"on_date": DAY, "start_minute": 600, "end_minute": 660}
    if table == "stylist_time_blocks":
        row |= {"group_id": uuid4(), "reason": "Private"}
    if table == "stylist_service_exclusions":
        row |= {"service_id": salon.service}
    row |= change
    names = ", ".join(row)
    marks = ", ".join(f":{name}" for name in row)
    return f"INSERT INTO salon.{table} ({names}) VALUES ({marks})", row


def add(data, table: str, salon, stylist=None, **change) -> None:
    statement, row = insert(table, salon, stylist, **change)
    for name in row:
        statement = statement.replace(f":{name},", f"%({name})s,").replace(
            f":{name})", f"%({name})s)"
        )
    data.connection.execute(statement, row)


def count(data, table: str, salon) -> int:
    return data.scalar(f"SELECT count(*) FROM salon.{table} WHERE tenant_id = %s", (salon.tenant,))


# Constraints


@pytest.mark.parametrize("table", DATED)
@pytest.mark.parametrize("start, end", [(-1, 60), (60, 60), (90, 60), (1380, 1441)])
def test_minutes_must_be_a_range_within_the_day(data, salon, table, start, end):
    with pytest.raises(CheckViolation):
        add(data, table, salon, start_minute=start, end_minute=end)


@pytest.mark.parametrize("table", DATED)
def test_ranges_do_not_overlap_for_a_stylist_and_date(data, salon, table):
    add(data, table, salon)
    with pytest.raises(ExclusionViolation):
        add(data, table, salon, start_minute=659, end_minute=700)
    add(data, table, salon, start_minute=660, end_minute=700)  # touching is not overlapping
    add(data, table, salon, on_date=date(2027, 3, 4))
    add(data, table, salon, salon.colleague)
    add(data, table, salon, start_minute=0, end_minute=600)


def test_a_block_and_date_hours_may_cover_the_same_time(data, salon):
    add(data, "stylist_date_hours", salon)
    add(data, "stylist_time_blocks", salon)


def test_a_block_needs_a_group_and_a_short_reason(data, salon):
    with pytest.raises(StringDataRightTruncation):
        add(data, "stylist_time_blocks", salon, reason="x" * 81)
    add(data, "stylist_time_blocks", salon, reason="x" * 80)
    data.connection.execute(
        "INSERT INTO salon.stylist_time_blocks (tenant_id, stylist_id, on_date, start_minute,"
        " end_minute, group_id) VALUES (%s, %s, %s, 0, 30, gen_random_uuid())",
        (salon.tenant, salon.stylist, DAY),
    )
    assert data.scalar(
        "SELECT reason FROM salon.stylist_time_blocks WHERE tenant_id = %s AND start_minute = 0",
        (salon.tenant,),
    ) == ""


def test_booking_rules_default_to_todays_behaviour(data, salon):
    add(data, "stylist_booking_rules", salon)
    row = data.connection.execute(
        "SELECT slot_interval_minutes, advance_notice_minutes, accepts_bookings"
        " FROM salon.stylist_booking_rules WHERE stylist_id = %s",
        (salon.stylist,),
    ).fetchone()
    assert row == (15, 60, True)
    with pytest.raises(UniqueViolation):
        add(data, "stylist_booking_rules", salon)


@pytest.mark.parametrize(
    "column, allowed, refused_value",
    [
        ("slot_interval_minutes", (5, 10, 15, 20, 30, 60), 45),
        ("advance_notice_minutes", (0, 5, 10, 15, 30, 60, 120), 90),
    ],
)
def test_booking_rules_take_only_the_offered_values(data, salon, column, allowed, refused_value):
    add(data, "stylist_booking_rules", salon)
    update = f"UPDATE salon.stylist_booking_rules SET {column} = %s WHERE stylist_id = %s"
    for value in allowed:
        data.connection.execute(update, (value, salon.stylist))
    with pytest.raises(CheckViolation):
        data.connection.execute(update, (refused_value, salon.stylist))


def test_an_exclusion_is_listed_once(data, salon):
    add(data, "stylist_service_exclusions", salon)
    with pytest.raises(UniqueViolation):
        add(data, "stylist_service_exclusions", salon)


@pytest.mark.parametrize("table", TABLES)
def test_a_row_cannot_point_at_another_tenants_stylist(data, salon, other, table):
    with pytest.raises(ForeignKeyViolation):
        add(data, table, salon, other.stylist)


def test_an_exclusion_cannot_point_at_another_tenants_service(data, salon, other):
    with pytest.raises(ForeignKeyViolation):
        add(data, "stylist_service_exclusions", salon, service_id=other.service)


# The owner


@pytest.mark.parametrize("table", TABLES)
def test_an_owner_writes_and_reads_their_own_salon_only(api, data, salon, other, table):
    statement, row = insert(table, salon)
    assert run(api, DbRole.TENANT, statement, salon.owner_scope, **row) == 1
    statement, row = insert(table, other)
    refused(api, DbRole.TENANT, statement, salon.owner_scope, **row)
    add(data, table, other)
    seen = f"SELECT tenant_id FROM salon.{table}"
    assert values(api, DbRole.TENANT, seen, salon.owner_scope) == [salon.tenant]
    delete = f"DELETE FROM salon.{table}"
    if table == "stylist_booking_rules":  # changed in place, never removed
        refused(api, DbRole.TENANT, delete, salon.owner_scope)
    else:
        assert run(api, DbRole.TENANT, delete, salon.owner_scope) == 1
    assert count(data, table, other) == 1


@pytest.mark.parametrize(
    "table, change",
    [
        ("stylist_date_hours", "start_minute = 540, end_minute = 720"),
        ("stylist_time_blocks", "start_minute = 540, end_minute = 720, reason = 'Changed'"),
        (
            "stylist_booking_rules",
            "slot_interval_minutes = 30, advance_notice_minutes = 0, accepts_bookings = false",
        ),
    ],
)
def test_an_owner_updates_their_own_rows_only(api, data, salon, other, table, change):
    add(data, table, salon)
    add(data, table, other)
    assert run(api, DbRole.TENANT, f"UPDATE salon.{table} SET {change}", salon.owner_scope) == 1


@pytest.mark.parametrize(
    "table, column",
    [
        ("stylist_date_hours", "on_date"),
        ("stylist_date_hours", "stylist_id"),
        ("stylist_time_blocks", "group_id"),
        ("stylist_time_blocks", "tenant_id"),
        ("stylist_booking_rules", "stylist_id"),
        ("stylist_service_exclusions", "service_id"),
    ],
)
def test_an_owner_cannot_move_a_row(api, salon, table, column):
    refused(api, DbRole.TENANT, f"UPDATE salon.{table} SET {column} = {column}",
            salon.owner_scope)


def test_an_owner_saves_booking_rules_with_an_upsert(api, data, salon):
    statement = (
        "INSERT INTO salon.stylist_booking_rules (tenant_id, stylist_id, slot_interval_minutes)"
        " VALUES (:t, :s, :i) ON CONFLICT (tenant_id, stylist_id)"
        " DO UPDATE SET slot_interval_minutes = excluded.slot_interval_minutes"
    )
    for interval in (30, 20):
        run(api, DbRole.TENANT, statement, salon.owner_scope, t=salon.tenant, s=salon.stylist,
            i=interval)
    assert data.scalar(
        "SELECT slot_interval_minutes FROM salon.stylist_booking_rules WHERE stylist_id = %s",
        (salon.stylist,),
    ) == 20


# The stylist


@pytest.mark.parametrize("table", TABLES)
def test_a_stylist_reads_their_own_rows_and_writes_nothing(api, data, salon, table):
    add(data, table, salon)
    add(data, table, salon, salon.colleague)
    scope = salon.stylist_scope
    assert values(api, DbRole.STYLIST, f"SELECT stylist_id FROM salon.{table}", scope) == [
        salon.stylist
    ]
    statement, row = insert(table, salon)
    refused(api, DbRole.STYLIST, statement, scope, **row)
    refused(api, DbRole.STYLIST, f"DELETE FROM salon.{table}", scope)
    refused(api, DbRole.STYLIST, f"UPDATE salon.{table} SET tenant_id = tenant_id", scope)


# The customer


@pytest.mark.parametrize("table", TABLES)
def test_a_customer_reads_rows_of_bookable_stylists_only(api, data, salon, table):
    add(data, table, salon)
    scope = customer_scope(data, salon)
    query = f"SELECT count(*) FROM salon.{table} WHERE tenant_id = :t"
    seen = lambda: values(api, DbRole.CUSTOMER, query, scope, t=salon.tenant)  # noqa: E731
    active = "UPDATE salon.stylists SET active = %s WHERE id = %s"
    assert seen() == [1]
    data.connection.execute(active, (False, salon.stylist))
    assert seen() == [0]
    data.connection.execute(active, (True, salon.stylist))
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = %s", (salon.tenant,)
    )
    assert seen() == [0]


@pytest.mark.parametrize("table", TABLES)
def test_a_customer_and_the_public_change_nothing(api, data, salon, table):
    scope = customer_scope(data, salon)
    statement, row = insert(table, salon)
    refused(api, DbRole.CUSTOMER, statement, scope, **row)
    refused(api, DbRole.CUSTOMER, f"DELETE FROM salon.{table}", scope)
    # Since 0046 the public price reads who performs what, and no other column.
    private = "created_at" if table == "stylist_service_exclusions" else "1"
    refused(api, DbRole.PUBLIC, f"SELECT {private} FROM salon.{table}")


@pytest.mark.parametrize("table", ["stylist_time_blocks", "stylist_days_off"])
def test_a_customer_cannot_read_a_block_or_leave_reason(api, data, salon, table):
    if table == "stylist_time_blocks":
        add(data, table, salon)
    else:
        data.connection.execute(
            "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date, reason)"
            " VALUES (%s, %s, %s, 'Surgery')",
            (salon.tenant, salon.stylist, DAY),
        )
    scope = customer_scope(data, salon)
    refused(api, DbRole.CUSTOMER, f"SELECT reason FROM salon.{table}", scope)
    refused(api, DbRole.CUSTOMER, f"SELECT * FROM salon.{table}", scope)
    refused(api, DbRole.CUSTOMER, f"SELECT 1 FROM salon.{table} WHERE reason <> ''", scope)
    columns = "id, tenant_id, stylist_id, on_date"
    if table == "stylist_time_blocks":
        columns += ", start_minute, end_minute"
    assert run(api, DbRole.CUSTOMER,
               f"SELECT {columns} FROM salon.{table} WHERE tenant_id = :t", scope,
               t=salon.tenant) == 1
    # The owner and the stylist still read it.
    for role, reader in ((DbRole.TENANT, salon.owner_scope), (DbRole.STYLIST, salon.stylist_scope)):
        assert len(values(api, role, f"SELECT reason FROM salon.{table}", reader)) == 1


# The switch for stylist editing

HOURS_INSERT = (
    "INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday, start_minute, end_minute)"
    " VALUES (:t, :s, 2, 600, 660)"
)
LEAVE_INSERT = (
    "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date) VALUES (:t, :s, :d)"
)


def switch(data, salon, on: bool) -> None:
    data.connection.execute(
        "UPDATE salon.tenants SET stylists_can_edit = %s WHERE id = %s", (on, salon.tenant)
    )


def test_a_salon_lets_stylists_edit_by_default(data, salon):
    assert data.scalar(
        "SELECT stylists_can_edit FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ) is True


def test_only_the_owner_turns_the_switch_and_only_in_their_salon(api, data, salon, other):
    statement = "UPDATE salon.tenants SET stylists_can_edit = false WHERE id = :t"
    assert run(api, DbRole.TENANT, statement, salon.owner_scope, t=other.tenant) == 0
    assert run(api, DbRole.TENANT, statement, salon.owner_scope, t=salon.tenant) == 1
    refused(api, DbRole.STYLIST, statement, salon.stylist_scope, t=salon.tenant)
    refused(api, DbRole.CUSTOMER, statement, customer_scope(data, salon), t=salon.tenant)


def test_with_the_switch_off_a_stylist_writes_no_hours_and_no_leave(api, data, salon):
    scope = salon.stylist_scope
    own = {"t": salon.tenant, "s": salon.stylist}
    run(api, DbRole.STYLIST, LEAVE_INSERT, scope, d=DAY, **own)
    switch(data, salon, False)
    refused(api, DbRole.STYLIST, HOURS_INSERT, scope, **own)
    refused(api, DbRole.STYLIST, LEAVE_INSERT, scope, d=date(2027, 4, 1), **own)
    # A refused update or delete matches no row and raises nothing.
    for statement in (
        "UPDATE salon.stylist_hours SET end_minute = 960",
        "DELETE FROM salon.stylist_hours",
        "UPDATE salon.stylist_days_off SET reason = 'x'",
        "DELETE FROM salon.stylist_days_off",
    ):
        assert run(api, DbRole.STYLIST, statement, scope) == 0
    # Reading is unchanged.
    assert len(values(api, DbRole.STYLIST, "SELECT id FROM salon.stylist_hours", scope)) == 1
    assert len(values(api, DbRole.STYLIST, "SELECT id FROM salon.stylist_days_off", scope)) == 1
    switch(data, salon, True)
    assert run(api, DbRole.STYLIST, HOURS_INSERT, scope, **own) == 1
    assert run(api, DbRole.STYLIST, "UPDATE salon.stylist_days_off SET reason = 'x'", scope) == 1
    assert run(api, DbRole.STYLIST, "DELETE FROM salon.stylist_days_off", scope) == 1
    assert run(api, DbRole.STYLIST, "DELETE FROM salon.stylist_hours", scope) == 2


def test_the_switch_does_not_limit_the_owner_or_another_salon(api, data, salon, other):
    switch(data, salon, False)
    own = {"t": salon.tenant, "s": salon.stylist}
    assert run(api, DbRole.TENANT, HOURS_INSERT, salon.owner_scope, **own) == 1
    assert run(api, DbRole.TENANT, LEAVE_INSERT, salon.owner_scope, d=DAY, **own) == 1
    assert run(api, DbRole.TENANT, "UPDATE salon.stylist_days_off SET reason = 'x'",
               salon.owner_scope) == 1
    assert run(api, DbRole.TENANT, "DELETE FROM salon.stylist_days_off", salon.owner_scope) == 1
    assert run(api, DbRole.STYLIST, HOURS_INSERT, other.stylist_scope, t=other.tenant,
               s=other.stylist) == 1


# The names the API turns into 409 (rule 6)


@pytest.mark.parametrize(
    "table, constraint",
    [
        ("stylist_date_hours", "stylist_date_hours_no_overlap_excl"),
        ("stylist_time_blocks", "stylist_time_blocks_no_overlap_excl"),
        ("stylist_booking_rules", "stylist_booking_rules_pkey"),
        ("stylist_service_exclusions", "stylist_service_exclusions_pkey"),
    ],
)
def test_a_duplicate_names_its_constraint(api, salon, table, constraint):
    statement, row = insert(table, salon)
    run(api, DbRole.TENANT, statement, salon.owner_scope, **row)
    with pytest.raises(IntegrityError) as caught:
        run(api, DbRole.TENANT, statement, salon.owner_scope, **row)
    assert caught.value.orig.diag.constraint_name == constraint


@pytest.mark.parametrize("reason", [" Lunch", "Lunch ", "\tLunch", "Lunch\n", "   "])
def test_a_block_reason_is_stored_trimmed(data, salon, reason):
    with pytest.raises(CheckViolation) as caught:
        add(data, "stylist_time_blocks", salon, reason=reason)
    assert caught.value.diag.constraint_name == "stylist_time_blocks_reason_trimmed"


# Another salon's rows look like no rows (rule 13)


@pytest.mark.parametrize("table", TABLES)
def test_an_owner_who_names_another_salons_rows_finds_nothing(api, data, salon, other, table):
    add(data, table, other)
    where = f"FROM salon.{table} WHERE stylist_id = :s"
    scope = salon.owner_scope
    assert values(api, DbRole.TENANT, f"SELECT stylist_id {where}", scope, s=other.stylist) == []
    if table != "stylist_booking_rules":
        assert run(api, DbRole.TENANT, f"DELETE {where}", scope, s=other.stylist) == 0
    change = {
        "stylist_date_hours": "end_minute = 700",
        "stylist_time_blocks": "end_minute = 700",
        "stylist_booking_rules": "accepts_bookings = false",
    }.get(table)
    if change:
        assert run(api, DbRole.TENANT, f"UPDATE salon.{table} SET {change} WHERE stylist_id = :s",
                   scope, s=other.stylist) == 0
    assert count(data, table, other) == 1


# What a customer's confirm rechecks


def test_a_customer_reads_everything_confirm_rechecks(api, data, salon):
    for table in TABLES:
        add(data, table, salon)
    data.connection.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date) VALUES (%s, %s, %s)",
        (salon.tenant, salon.stylist, DAY),
    )
    scope = customer_scope(data, salon)
    for query in (
        "SELECT on_date, start_minute, end_minute FROM salon.stylist_date_hours",
        "SELECT on_date, start_minute, end_minute FROM salon.stylist_time_blocks",
        "SELECT slot_interval_minutes, advance_notice_minutes, accepts_bookings"
        " FROM salon.stylist_booking_rules",
        "SELECT service_id FROM salon.stylist_service_exclusions",
        "SELECT on_date FROM salon.stylist_days_off",
    ):
        assert run(api, DbRole.CUSTOMER, f"{query} WHERE stylist_id = :s", scope,
                   s=salon.stylist) == 1, query
    for query in (
        "SELECT on_date FROM salon.closures WHERE tenant_id = :t",
        "SELECT weekday FROM salon.stylist_hours WHERE tenant_id = :t",
        "SELECT weekday FROM salon.working_hours WHERE tenant_id = :t",
    ):
        assert run(api, DbRole.CUSTOMER, query, scope, t=salon.tenant) >= 1, query
