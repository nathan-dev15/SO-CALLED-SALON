"""Migration 0009 and `app.db.days_off`: a stylist's single day off (D-018 rule 6)."""

from datetime import date
from uuid import uuid4

import pytest
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from app.db.days_off import appointments_on_day, days_off, is_day_off
from app.db.roles import DbRole
from app.db.session import Scope

from . import booking_data as b
from .salon_data import make_salon
from .test_salon_isolation import refused, run, values

DAY = date(2027, 3, 3)


@pytest.fixture
def salon(data):
    return make_salon(data)


def add(data, salon, stylist=None, on_date=DAY) -> None:
    data.connection.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date, reason)"
        " VALUES (%s, %s, %s, 'Leave')", (salon.tenant, stylist or salon.stylist, on_date),
    )


def test_one_day_off_per_stylist_and_date(data, salon):
    add(data, salon)
    with pytest.raises(UniqueViolation):
        add(data, salon)
    add(data, salon, salon.colleague)  # another stylist, the same date
    add(data, salon, on_date=date(2027, 3, 4))


def test_a_day_off_cannot_point_at_another_tenants_stylist(data, salon):
    other = make_salon(data)
    with pytest.raises(ForeignKeyViolation):
        add(data, salon, other.stylist)


def test_the_filter_returns_only_days_off_in_range_for_the_given_stylists(api, data, salon):
    add(data, salon)
    add(data, salon, salon.colleague, date(2027, 3, 10))
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=data.user(), tenant_id=salon.tenant)) as s:
        both = [salon.stylist, salon.colleague]
        assert days_off(s, both, date(2027, 3, 1), date(2027, 3, 31)) == {
            (salon.stylist, DAY), (salon.colleague, date(2027, 3, 10))
        }
        assert days_off(s, [salon.stylist], date(2027, 3, 4), date(2027, 3, 31)) == set()
        assert days_off(s, [salon.stylist], DAY, DAY) == {(salon.stylist, DAY)}  # inclusive
        assert is_day_off(s, salon.stylist, DAY)
        assert not is_day_off(s, salon.colleague, DAY)
        assert days_off(s, [], DAY, DAY) == set()


def test_a_customer_does_not_see_days_off_of_a_suspended_salon_or_inactive_stylist(
    api, data, salon
):
    add(data, salon)
    scope = Scope(user_id=data.user(), tenant_id=salon.tenant)
    count = "SELECT count(*) FROM salon.stylist_days_off WHERE tenant_id = :t"
    assert values(api, DbRole.CUSTOMER, count, scope, t=salon.tenant) == [1]
    data.connection.execute("UPDATE salon.stylists SET active = false WHERE id = %s",
                            (salon.stylist,))
    assert values(api, DbRole.CUSTOMER, count, scope, t=salon.tenant) == [0]
    data.connection.execute("UPDATE salon.stylists SET active = true WHERE id = %s",
                            (salon.stylist,))
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = %s", (salon.tenant,)
    )
    assert values(api, DbRole.CUSTOMER, count, scope, t=salon.tenant) == [0]


def test_the_public_has_no_access(api, salon):
    refused(api, DbRole.PUBLIC, "SELECT 1 FROM salon.stylist_days_off")
    refused(api, DbRole.CUSTOMER, "DELETE FROM salon.stylist_days_off",
            Scope(user_id=uuid4(), tenant_id=salon.tenant))


def test_an_owner_manages_days_off_in_their_own_salon_only(api, data, salon):
    other = make_salon(data)
    insert = (
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
        " VALUES (:t, :s, :d)"
    )
    assert run(api, DbRole.TENANT, insert, salon.owner_scope, t=salon.tenant, s=salon.colleague,
               d=DAY) == 1
    refused(api, DbRole.TENANT, insert, salon.owner_scope, t=other.tenant, s=other.stylist, d=DAY)
    add(data, other)
    sees = "SELECT tenant_id FROM salon.stylist_days_off"
    assert set(values(api, DbRole.TENANT, sees, salon.owner_scope)) == {salon.tenant}
    assert run(api, DbRole.TENANT, "UPDATE salon.stylist_days_off SET reason = 'x'",
               salon.owner_scope) == 1
    assert run(api, DbRole.TENANT, "DELETE FROM salon.stylist_days_off", salon.owner_scope) == 1
    assert data.scalar("SELECT count(*) FROM salon.stylist_days_off WHERE tenant_id = %s",
                       (other.tenant,)) == 1


def test_a_stylist_manages_only_their_own_days_off(api, data, salon):
    add(data, salon, salon.colleague)
    scope = salon.stylist_scope
    insert = (
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
        " VALUES (:t, :s, :d)"
    )
    assert run(api, DbRole.STYLIST, insert, scope, t=salon.tenant, s=salon.stylist, d=DAY) == 1
    refused(api, DbRole.STYLIST, insert, scope, t=salon.tenant, s=salon.colleague,
            d=date(2027, 4, 1))
    # the colleague's row is invisible and cannot be changed or deleted
    assert values(api, DbRole.STYLIST, "SELECT stylist_id FROM salon.stylist_days_off", scope) == [
        salon.stylist
    ]
    assert run(api, DbRole.STYLIST, "DELETE FROM salon.stylist_days_off WHERE stylist_id = :c",
               scope, c=salon.colleague) == 0
    assert run(api, DbRole.STYLIST, "DELETE FROM salon.stylist_days_off", scope) == 1
    refused(api, DbRole.STYLIST, "UPDATE salon.stylist_days_off SET stylist_id = :c", scope,
            c=salon.colleague)


def test_appointments_on_a_day_use_the_branch_date(api, data, salon):
    customer = data.user()
    # 2027-03-01 10:00 UTC is 15:30 in India: the same date; 20:00 UTC is 01:30 the next day
    b.appointment(data, salon, customer, 0, 30)
    b.appointment(data, salon, customer, 600, 30)
    with api.transaction(DbRole.TENANT, salon.owner_scope) as s:
        assert appointments_on_day(s, salon.stylist, date(2027, 3, 1)) == 1
        assert appointments_on_day(s, salon.stylist, date(2027, 3, 2)) == 1
        assert appointments_on_day(s, salon.stylist, date(2027, 3, 3)) == 0
