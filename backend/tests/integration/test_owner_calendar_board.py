"""`GET /api/v1/partner/calendar-board` against a real Postgres with the real database roles.

Contract: docs/superpowers/specs/2026-12-30-owner-calendar-design.md.
"""

from datetime import datetime

import pytest

from app.core.permissions import Role
from tests.db.booking_data import BASE, appointment
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import PASSWORD_HASH, People, bearer, caller_headers, token_for

URL = "/api/v1/partner/calendar-board"
# BASE is Monday 1 March 2027, 10:00 UTC (15:30 in India).
MARCH = {"from": "2027-03-01", "to": "2027-03-31"}
DAY = 24 * 60


@pytest.fixture
def data(su) -> Data:
    return Data(su)


@pytest.fixture
def salon(data):
    return make_salon(data)


@pytest.fixture
def other_salon(data):
    return make_salon(data)


@pytest.fixture
def customer(su):
    return People(su).add(name="Alice Smith")


def _sign_in(client, settings, su, user_id, role) -> dict[str, str]:
    """Headers of a signed-in member of a salon made by `make_salon`."""
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)",
        (user_id, PASSWORD_HASH),
    )
    su.execute("UPDATE identity.users SET email_verified_at = now() WHERE id = %s", (user_id,))
    bff = caller_headers(settings)
    token = token_for(client, f"{user_id.hex}@example.test", role, headers=bff)
    return {**bff, **bearer(token)}


@pytest.fixture
def owner(client, settings, su, salon):
    return _sign_in(client, settings, su, salon.owner, Role.TENANT_ADMIN)


def _book(data, salon, customer_id, start=0, *, services=("Haircut",), **options):
    appointment_id = appointment(data, salon, customer_id, start, **options)
    for name in services:
        service_id = data.scalar(
            "SELECT id FROM salon.services WHERE tenant_id = %s AND name = %s",
            (salon.tenant, name),
        ) or data.scalar(
            "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
            " VALUES (%s, %s, %s, 300, 30) RETURNING id",
            (salon.tenant, salon.category, name),
        )
        data.connection.execute(
            "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
            " service_name, price, duration_minutes) VALUES (%s, %s, %s, %s, 300, 30)",
            (salon.tenant, appointment_id, service_id, name),
        )
    return appointment_id


def _branch(data, salon, name, *, primary=False, active=True):
    return data.scalar(
        "INSERT INTO salon.branches (tenant_id, name, city, is_primary, active)"
        " VALUES (%s, %s, 'Chennai', %s, %s) RETURNING id",
        (salon.tenant, name, primary, active),
    )


def _serves(data, salon, stylist, branch):
    data.connection.execute(
        "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
        " VALUES (%s, %s, %s)",
        (salon.tenant, stylist, branch),
    )


def _day_off(data, salon, stylist, on_date):
    data.connection.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date) VALUES (%s, %s, %s)",
        (salon.tenant, stylist, on_date),
    )


def _closure(data, salon, on_date, name):
    data.connection.execute(
        "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, %s)",
        (salon.tenant, on_date, name),
    )


def _get(client, headers, params=MARCH):
    return client.get(URL, params=params, headers=headers)


def _board(client, headers, params=MARCH) -> dict:
    response = _get(client, headers, params)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_board_of_a_salon(client, data, salon, owner, customer):
    data.connection.execute(
        "UPDATE salon.stylists SET display_name = 'Ravi', specialty = 'Colour' WHERE id = %s",
        (salon.stylist,),
    )
    booking = _book(data, salon, customer.id, services=("Haircut", "Shave"))

    board = _board(client, owner)

    assert set(board) == {
        "salon_name", "branches", "stylists", "bookings", "leave", "closures", "working_hours",
        "later",
    }
    assert board["salon_name"] == f"Salon {salon.tenant.hex[:8]}"
    assert board["branches"] == [{"id": str(salon.branch), "name": "Main"}]
    stylists = {s["id"]: s for s in board["stylists"]}
    assert set(stylists) == {str(salon.stylist), str(salon.colleague)}
    assert stylists[str(salon.stylist)] == {
        "id": str(salon.stylist),
        "name": "Ravi",
        "specialty": "Colour",
        "branch_ids": [str(salon.branch)],
    }

    (row,) = board["bookings"]
    starts_at, ends_at = row.pop("starts_at"), row.pop("ends_at")
    assert datetime.fromisoformat(starts_at) == BASE  # an aware value equals only with an offset
    assert (datetime.fromisoformat(ends_at) - BASE).total_seconds() == 1800
    assert row.pop("services") in (["Haircut", "Shave"], ["Shave", "Haircut"])
    assert row == {
        "id": str(booking),
        "stylist_id": str(salon.stylist),
        "branch_id": str(salon.branch),
        "customer_name": "Alice Smith",
        "total": "300.00",
        "status": "confirmed",
    }


def test_requires_sign_in(client, settings):
    assert _get(client, caller_headers(settings)).status_code == 401


def test_customer_is_refused(client, settings, customer):
    bff = caller_headers(settings)
    token = token_for(client, customer.email, Role.CUSTOMER, headers=bff)
    assert _get(client, {**bff, **bearer(token)}).status_code == 403


def test_stylist_is_refused(client, settings, su, salon):
    stylist = _sign_in(client, settings, su, salon.stylist_user, Role.STYLIST)
    assert _get(client, stylist).status_code == 403


def test_another_salons_rows_are_absent(client, data, salon, other_salon, owner, customer):
    mine = _book(data, salon, customer.id)
    _book(data, other_salon, customer.id, DAY)
    _closure(data, other_salon, "2027-03-10", "Their holiday")
    _day_off(data, other_salon, other_salon.stylist, "2027-03-11")
    data.connection.execute(
        "INSERT INTO salon.working_hours (tenant_id, weekday, start_minute, end_minute)"
        " VALUES (%s, 2, 60, 120)",
        (other_salon.tenant,),
    )

    board = _board(client, owner)

    assert board["salon_name"] == f"Salon {salon.tenant.hex[:8]}"
    assert [b["id"] for b in board["bookings"]] == [str(mine)]
    assert [b["id"] for b in board["branches"]] == [str(salon.branch)]
    assert {s["id"] for s in board["stylists"]} == {str(salon.stylist), str(salon.colleague)}
    assert board["closures"] == []
    assert board["leave"] == []
    assert board["working_hours"] == [{"weekday": 1, "start_minute": 540, "end_minute": 1080}]


def test_cancelled_is_left_out(client, data, salon, owner, customer):
    _book(data, salon, customer.id, 0, status="cancelled")
    done = _book(data, salon, customer.id, DAY, status="completed")
    missed = _book(data, salon, customer.id, 2 * DAY, status="no_show")

    bookings = _board(client, owner)["bookings"]

    assert [(b["id"], b["status"]) for b in bookings] == [
        (str(done), "completed"),
        (str(missed), "no_show"),
    ]


def test_later_names_the_first_booking_after_the_range(client, data, salon, owner, customer):
    _book(data, salon, customer.id, 0)  # 1 March, in range
    _book(data, salon, customer.id, 90 * DAY)  # 30 May
    _book(data, salon, customer.id, 40 * DAY)  # 10 April, the first after March
    _book(data, salon, customer.id, 35 * DAY, status="cancelled")
    _book(data, salon, customer.id, 50 * DAY, stylist=salon.colleague)  # 20 April

    later = _board(client, owner)["later"]

    assert later == [
        {"stylist_id": str(salon.stylist), "branch_id": str(salon.branch), "date": "2027-04-10"},
        {"stylist_id": str(salon.colleague), "branch_id": str(salon.branch), "date": "2027-04-20"},
    ]


def test_dates_are_india_dates_and_both_ends_count(client, data, salon, owner, customer):
    # Midnight in India is 18:30 UTC of the day before: BASE (10:00 UTC) plus 510 minutes.
    midnight_2nd = 8 * 60 + 30
    midnight_4th = midnight_2nd + 2 * DAY
    _book(data, salon, customer.id, midnight_2nd - 30)  # 1 March, 23:30
    first = _book(data, salon, customer.id, midnight_2nd)  # 2 March, 00:00
    last = _book(data, salon, customer.id, midnight_4th - 30)  # 3 March, 23:30
    _book(data, salon, customer.id, midnight_4th)  # 4 March, 00:00

    bookings = _board(client, owner, {"from": "2027-03-02", "to": "2027-03-03"})["bookings"]

    assert [b["id"] for b in bookings] == [str(first), str(last)]


def test_stylist_with_several_branches_and_booking_branch(client, data, salon, owner, customer):
    annexe = _branch(data, salon, "Annexe")
    closed = _branch(data, salon, "Closed", active=False)
    _serves(data, salon, salon.stylist, annexe)
    _serves(data, salon, salon.stylist, closed)
    at_main = _book(data, salon, customer.id, 0)
    at_annexe = _book(data, salon, customer.id, DAY, branch=annexe)
    at_closed = _book(data, salon, customer.id, 2 * DAY, branch=closed)

    board = _board(client, owner)

    # Active branches only, the primary first although "Annexe" sorts before "Main".
    assert board["branches"] == [
        {"id": str(salon.branch), "name": "Main"},
        {"id": str(annexe), "name": "Annexe"},
    ]
    stylist = next(s for s in board["stylists"] if s["id"] == str(salon.stylist))
    assert stylist["branch_ids"] == [str(salon.branch), str(annexe)]
    assert {b["id"]: b["branch_id"] for b in board["bookings"]} == {
        str(at_main): str(salon.branch),
        str(at_annexe): str(annexe),
        str(at_closed): str(closed),
    }


def test_inactive_stylist_appears_only_with_a_booking_in_range(
    client, data, salon, owner, customer
):
    _book(data, salon, customer.id)
    _day_off(data, salon, salon.stylist, "2027-03-05")
    data.connection.execute(
        "UPDATE salon.stylists SET active = false WHERE id = %s", (salon.stylist,)
    )

    march = _board(client, owner)
    april = _board(client, owner, {"from": "2027-04-01", "to": "2027-04-30"})

    assert {s["id"] for s in march["stylists"]} == {str(salon.stylist), str(salon.colleague)}
    assert march["leave"] == [{"stylist_id": str(salon.stylist), "date": "2027-03-05"}]
    assert [s["id"] for s in april["stylists"]] == [str(salon.colleague)]


def test_closures_leave_and_working_hours(client, data, salon, owner):
    for on_date in ("2027-02-28", "2027-03-01", "2027-03-31", "2027-04-01"):
        _closure(data, salon, on_date, f"Closed {on_date}")
        _day_off(data, salon, salon.colleague, on_date)
    for weekday, start, end in ((2, 840, 1200), (2, 540, 780)):
        data.connection.execute(
            "INSERT INTO salon.working_hours (tenant_id, weekday, start_minute, end_minute)"
            " VALUES (%s, %s, %s, %s)",
            (salon.tenant, weekday, start, end),
        )

    board = _board(client, owner)

    assert board["closures"] == [
        {"date": "2027-03-01", "name": "Closed 2027-03-01"},
        {"date": "2027-03-31", "name": "Closed 2027-03-31"},
    ]
    assert board["leave"] == [
        {"stylist_id": str(salon.colleague), "date": "2027-03-01"},
        {"stylist_id": str(salon.colleague), "date": "2027-03-31"},
    ]
    assert board["working_hours"] == [
        {"weekday": 1, "start_minute": 540, "end_minute": 1080},
        {"weekday": 2, "start_minute": 540, "end_minute": 780},
        {"weekday": 2, "start_minute": 840, "end_minute": 1200},
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2027-03-01", "to": "2027-03-01"},  # one day
        {"from": "2027-03-01", "to": "2027-05-01"},  # 62 days
        {"from": "9999-12-31", "to": "9999-12-31"},  # no day after it in Python
        {"from": "0001-01-01", "to": "0001-01-01"},
    ],
)
def test_accepted_ranges(client, owner, params):
    assert _get(client, owner, params).status_code == 200


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"from": "2027-03-01"},
        {"to": "2027-03-01"},
        {"from": "2027-03-02", "to": "2027-03-01"},
        {"from": "2027-03-01", "to": "2027-05-02"},  # 63 days
        {"from": "2027-02-30", "to": "2027-03-01"},
        {"from": "tomorrow", "to": "2027-03-01"},
        {"from": "20270301", "to": "2027-03-01"},
        {"from": "2027-03-01", "to": "2027-03-01T00:00:00"},
        {"from": "0", "to": "0"},
    ],
)
def test_rejected_ranges(client, owner, params):
    assert _get(client, owner, params).status_code == 422
