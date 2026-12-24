"""Migration 0014: an owner closes their own salon, a stylist leaves, and nobody else can."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.account import repository

from . import booking_data as b
from .salon_data import make_salon


def _count(data, query, *parameters):
    return data.scalar(query, parameters)


def _status(data, appointment_id):
    return data.scalar("SELECT status FROM booking.appointments WHERE id = %s", (appointment_id,))


def _claims(data, appointment_id):
    return _count(
        data, "SELECT count(*) FROM booking.stylist_claims WHERE appointment_id = %s",
        appointment_id,
    )


def test_an_owner_closing_the_salon_suspends_it_and_cancels_every_future_booking(api, data):
    salon, customer = make_salon(data), data.user()
    first = b.appointment(data, salon, customer, 0)
    second = b.appointment(data, salon, customer, 60, stylist=salon.colleague)
    held = b.hold(data, salon, customer, 120)
    with api.transaction(DbRole.TENANT, salon.owner_scope) as session:
        cancelled = repository.close_own_salon(session)
    assert {row.appointment_id for row in cancelled} == {first, second}
    assert {row.customer_id for row in cancelled} == {customer}
    assert [_status(data, a) for a in (first, second)] == ["cancelled", "cancelled"]
    assert [_claims(data, a) for a in (first, second)] == [0, 0]
    assert _count(data, "SELECT status FROM booking.holds WHERE id = %s", held) == "released"
    assert _count(
        data, "SELECT subscription_status FROM salon.tenants WHERE id = %s", salon.tenant
    ) == "suspended"
    assert _count(
        data, "SELECT status FROM salon.memberships WHERE id = %s", salon.owner_membership
    ) == "disabled"


def test_closing_leaves_the_other_salon_alone(api, data):
    salon, other, customer = make_salon(data), make_salon(data), data.user()
    theirs = b.appointment(data, other, customer, 0)
    with api.transaction(DbRole.TENANT, salon.owner_scope) as session:
        assert repository.close_own_salon(session) == []
    assert _status(data, theirs) == "confirmed"
    assert _count(
        data, "SELECT subscription_status FROM salon.tenants WHERE id = %s", other.tenant
    ) == "trial"


def test_past_and_already_cancelled_bookings_are_not_touched(api, data):
    salon, customer = make_salon(data), data.user()
    done = b.appointment(data, salon, customer, 0, status="completed")
    gone = b.appointment(data, salon, customer, 60, status="cancelled")
    with api.transaction(DbRole.TENANT, salon.owner_scope) as session:
        assert repository.close_own_salon(session) == []
    assert (_status(data, done), _status(data, gone)) == ("completed", "cancelled")


@pytest.mark.parametrize("who", ["stylist", "stranger", "other_salon_owner", "no_scope"])
def test_only_the_active_owner_of_that_salon_can_close_it(api, data, who):
    salon, other, customer = make_salon(data), make_salon(data), data.user()
    appointment = b.appointment(data, salon, customer, 0)
    scope = {
        "stylist": Scope(user_id=salon.stylist_user, tenant_id=salon.tenant,
                         stylist_id=salon.stylist),
        "stranger": Scope(user_id=data.user(), tenant_id=salon.tenant),
        # An owner naming someone else's salon is refused by the function, not just by RLS.
        "other_salon_owner": Scope(user_id=other.owner, tenant_id=salon.tenant),
        "no_scope": Scope(),
    }[who]
    role = DbRole.TENANT
    with pytest.raises(DBAPIError):
        with api.transaction(role, scope) as session:
            repository.close_own_salon(session)
    assert _status(data, appointment) == "confirmed"
    assert _count(
        data, "SELECT subscription_status FROM salon.tenants WHERE id = %s", salon.tenant
    ) == "trial"


def test_a_stylist_leaving_cancels_only_their_own_bookings(api, data):
    salon, customer, other = make_salon(data), data.user(), data.user()
    mine = b.appointment(data, salon, customer, 0)
    # Another customer: one customer cannot have two overlapping appointments.
    colleagues = b.appointment(data, salon, other, 0, stylist=salon.colleague)
    my_hold = b.hold(data, salon, customer, 120)
    with api.transaction(DbRole.STYLIST, salon.stylist_scope) as session:
        cancelled = repository.leave_as_stylist(session)
    assert [row.appointment_id for row in cancelled] == [mine]
    assert (_status(data, mine), _status(data, colleagues)) == ("cancelled", "confirmed")
    assert _claims(data, mine) == 0
    assert _claims(data, colleagues) == 1
    assert _count(data, "SELECT status FROM booking.holds WHERE id = %s", my_hold) == "released"
    assert _count(
        data, "SELECT subscription_status FROM salon.tenants WHERE id = %s", salon.tenant
    ) == "trial"
    assert _count(
        data, "SELECT display_name FROM salon.stylists WHERE id = %s", salon.stylist
    ) == "Former stylist"
    assert _count(
        data, "SELECT status FROM salon.memberships WHERE id = %s", salon.stylist_membership
    ) == "disabled"


@pytest.mark.parametrize("who", ["owner", "colleague_as_me", "stranger"])
def test_a_stylist_cannot_end_someone_elses_record(api, data, who):
    salon, customer = make_salon(data), data.user()
    appointment = b.appointment(data, salon, customer, 0)
    scope = {
        "owner": Scope(user_id=salon.owner, tenant_id=salon.tenant, stylist_id=salon.stylist),
        # My user id with my colleague's stylist id.
        "colleague_as_me": Scope(user_id=salon.stylist_user, tenant_id=salon.tenant,
                                 stylist_id=salon.colleague),
        "stranger": Scope(user_id=data.user(), tenant_id=salon.tenant, stylist_id=salon.stylist),
    }[who]
    with pytest.raises(DBAPIError):
        with api.transaction(DbRole.STYLIST, scope) as session:
            repository.leave_as_stylist(session)
    assert _status(data, appointment) == "confirmed"


def test_the_functions_are_not_callable_by_the_other_roles(api, data):
    salon = make_salon(data)
    for role, call in (
        (DbRole.CUSTOMER, repository.close_own_salon),
        (DbRole.STYLIST, repository.close_own_salon),
        (DbRole.TENANT, repository.leave_as_stylist),
        (DbRole.CUSTOMER, repository.leave_as_stylist),
    ):
        with pytest.raises(DBAPIError):
            with api.transaction(role, salon.owner_scope) as session:
                call(session)


def test_the_internal_helper_is_not_callable_at_all(api, data):
    salon = make_salon(data)
    with pytest.raises(DBAPIError):
        with api.transaction(DbRole.TENANT, salon.owner_scope) as session:
            session.execute(
                text("SELECT * FROM salon.cancel_future_appointments(:t, NULL)"),
                {"t": salon.tenant},
            )
