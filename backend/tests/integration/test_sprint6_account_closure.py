"""Sprint 6 account deletion for salon owners and stylists, against a real database.

The customer route is covered in `test_booking_cancel_reschedule.py`. These cover the staff
routes: who may call them, the password, what is closed or cancelled, what is left alone in
another salon, and the person's own bookings elsewhere (L-7).
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import PASSWORD, People, bearer, caller_headers, log_in, token_for
from .test_dashboards_and_status import _add_credentials

OWNER_URL = "/api/v1/partner/account"
STYLIST_URL = "/api/v1/stylist/account"
CUSTOMER_URL = "/api/v1/account"
CONFIRM = {"confirm": True, "password": PASSWORD}


@pytest.fixture
def salon(su):
    found = make_salon(Data(su))
    for user in (found.owner, found.stylist_user, found.colleague_user):
        _add_credentials(su, user)
    return found


@pytest.fixture
def other_salon(su):
    found = make_salon(Data(su))
    for user in (found.owner, found.stylist_user):
        _add_credentials(su, user)
    return found


def _email(user: UUID) -> str:
    return f"{user.hex}@example.test"


def _tokens(client, user, role):
    return token_for(client, _email(user), role)


def _delete(client, settings, url, token=None, body=CONFIRM):
    headers = caller_headers(settings) | (bearer(token) if token else {})
    return client.request("DELETE", url, json=body, headers=headers)


def _book(su, salon, customer: UUID, stylist: UUID, *, hours: float = 48, status="confirmed"):
    """A confirmed appointment `hours` from now. The claim and the item go with it."""
    start = datetime.now(UTC) + timedelta(hours=hours)
    end = start + timedelta(minutes=30)
    appointment = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments (id, tenant_id, customer_id, branch_id, stylist_id,"
            " starts_at, ends_at, total, status) VALUES (%s, %s, %s, %s, %s, %s, %s, 300, %s)",
            (appointment, salon.tenant, customer, salon.branch, stylist, start, end, status),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            " appointment_id) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, stylist, start, end, appointment, appointment),
        )
        su.execute(
            "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
            " service_name, price, duration_minutes) VALUES (%s, %s, %s, 'Haircut', 300, 30)",
            (salon.tenant, appointment, salon.service),
        )
    return appointment


def _status(su, appointment):
    return su.execute(
        "SELECT status FROM booking.appointments WHERE id = %s", (appointment,)
    ).fetchone()[0]


def _user_status(su, user):
    return su.execute("SELECT status FROM identity.users WHERE id = %s", (user,)).fetchone()[0]


# -- access ---------------------------------------------------------------------------------


@pytest.mark.parametrize("url", [OWNER_URL, STYLIST_URL, CUSTOMER_URL])
def test_deleting_an_account_needs_a_session(client, settings, url):
    assert _delete(client, settings, url).status_code == 401


@pytest.mark.parametrize(
    ("url", "role"),
    [
        (OWNER_URL, Role.STYLIST),
        (OWNER_URL, Role.CUSTOMER),
        (STYLIST_URL, Role.TENANT_ADMIN),
        (STYLIST_URL, Role.CUSTOMER),
        (CUSTOMER_URL, Role.TENANT_ADMIN),
        (CUSTOMER_URL, Role.STYLIST),
    ],
)
def test_each_deletion_route_is_for_its_own_role_only(client, settings, su, salon, url, role):
    user = {Role.TENANT_ADMIN: salon.owner, Role.STYLIST: salon.stylist_user}.get(role)
    if user is None:
        user = People(su).add(name="Customer").id
    token = _tokens(client, user, role)
    assert _delete(client, settings, url, token).status_code == 403
    assert _user_status(su, user) == "active"


@pytest.mark.parametrize(
    "body",
    [
        {"confirm": True},  # no password
        {"confirm": True, "password": ""},
        {"confirm": False, "password": PASSWORD},
        {"password": PASSWORD},
        {},
    ],
)
def test_the_confirmation_and_password_are_both_required(client, settings, su, salon, body):
    token = _tokens(client, salon.owner, Role.TENANT_ADMIN)
    assert _delete(client, settings, OWNER_URL, token, body).status_code == 422
    assert _user_status(su, salon.owner) == "active"


def test_a_wrong_password_deletes_nothing(client, settings, su, salon):
    token = _tokens(client, salon.owner, Role.TENANT_ADMIN)
    body = {"confirm": True, "password": "not the password at all"}
    assert _delete(client, settings, OWNER_URL, token, body).status_code == 403
    assert su.execute(
        "SELECT closed_at IS NULL FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ).fetchone() == (True,)
    assert _user_status(su, salon.owner) == "active"


def test_guessing_the_password_is_limited(client, settings, su, salon, frozen_rate_limit_clock):
    token = _tokens(client, salon.owner, Role.TENANT_ADMIN)
    wrong = {"confirm": True, "password": "not the password at all"}
    codes = [_delete(client, settings, OWNER_URL, token, wrong).status_code for _ in range(6)]
    assert codes == [403, 403, 403, 403, 403, 429]
    # even the right password is refused until the window ends
    assert _delete(client, settings, OWNER_URL, token).status_code == 429
    assert _user_status(su, salon.owner) == "active"


# -- an owner closes the salon --------------------------------------------------------------


def test_an_owner_closing_the_salon_closes_it_for_everyone(client, settings, su, salon):
    customer = People(su).add(name="Customer").id
    booked = _book(su, salon, customer, salon.stylist)
    owner_token = _tokens(client, salon.owner, Role.TENANT_ADMIN)
    stylist_token = _tokens(client, salon.stylist_user, Role.STYLIST)

    assert _delete(client, settings, OWNER_URL, owner_token).status_code == 204

    tenant = su.execute(
        "SELECT closed_at IS NOT NULL, subscription_status FROM salon.tenants WHERE id = %s",
        (salon.tenant,),
    ).fetchone()
    assert tenant == (True, "suspended")
    assert su.execute(
        "SELECT count(*) FROM salon.memberships WHERE tenant_id = %s AND status <> 'disabled'",
        (salon.tenant,),
    ).fetchone() == (0,)
    assert _status(su, booked) == "cancelled"
    assert _user_status(su, salon.owner) == "anonymised"
    # The customer is told; nobody who worked there can use a session any more.
    assert su.execute(
        "SELECT count(*) FROM messaging.email_outbox"
        " WHERE tenant_id = %s AND kind = 'booking_cancelled' AND user_id = %s",
        (salon.tenant, customer),
    ).fetchone() == (1,)
    for token in (owner_token, stylist_token):
        r = client.get("/api/v1/session", headers=caller_headers(settings) | bearer(token))
        assert r.status_code == 401
    assert log_in(client, _email(salon.owner), Role.TENANT_ADMIN).status_code == 401
    assert su.execute(
        "SELECT count(*) FROM audit.events WHERE entity_id = %s AND action = 'tenant.closed'",
        (salon.tenant,),
    ).fetchone() == (1,)


def test_closing_one_salon_leaves_another_untouched(client, settings, su, salon, other_salon):
    customer = People(su).add(name="Customer").id
    elsewhere = _book(su, other_salon, customer, other_salon.stylist)
    other_token = _tokens(client, other_salon.owner, Role.TENANT_ADMIN)

    owner_token = _tokens(client, salon.owner, Role.TENANT_ADMIN)
    assert _delete(client, settings, OWNER_URL, owner_token).status_code == 204

    assert _status(su, elsewhere) == "confirmed"
    assert su.execute(
        "SELECT closed_at IS NULL, subscription_status FROM salon.tenants WHERE id = %s",
        (other_salon.tenant,),
    ).fetchone() == (True, "trial")
    assert _user_status(su, other_salon.owner) == "active"
    assert client.get(
        "/api/v1/partner/dashboard", headers=bearer(other_token)
    ).status_code == 200


def test_the_database_refuses_to_reopen_a_closed_salon(su, salon):
    """The database itself refuses a closed salon that is not suspended (migration 0015)."""
    su.execute(
        "UPDATE salon.tenants SET subscription_status = 'suspended', closed_at = now()"
        " WHERE id = %s",
        (salon.tenant,),
    )
    with pytest.raises(Exception) as caught:
        su.execute(
            "UPDATE salon.tenants SET subscription_status = 'active' WHERE id = %s",
            (salon.tenant,),
        )
    assert "tenants_closed_stays_suspended" in str(caught.value)


# -- a stylist leaves -----------------------------------------------------------------------


def test_a_stylist_leaving_cancels_only_their_own_bookings(client, settings, su, salon):
    customer = People(su).add(name="Customer").id
    own = _book(su, salon, customer, salon.stylist)
    colleagues = _book(su, salon, customer, salon.colleague, hours=72)
    token = _tokens(client, salon.stylist_user, Role.STYLIST)

    assert _delete(client, settings, STYLIST_URL, token).status_code == 204

    assert _status(su, own) == "cancelled"
    assert _status(su, colleagues) == "confirmed"
    assert _user_status(su, salon.stylist_user) == "anonymised"
    assert su.execute(
        "SELECT status FROM salon.memberships WHERE id = %s", (salon.stylist_membership,)
    ).fetchone() == ("disabled",)
    # The salon stays open and its owner keeps working.
    assert su.execute(
        "SELECT closed_at IS NULL FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ).fetchone() == (True,)
    owner_token = _tokens(client, salon.owner, Role.TENANT_ADMIN)
    assert client.get("/api/v1/partner/dashboard", headers=bearer(owner_token)).status_code == 200
    assert su.execute(
        "SELECT count(*) FROM messaging.email_outbox WHERE kind = 'booking_cancelled'"
        " AND user_id = %s",
        (customer,),
    ).fetchone() == (1,)


def test_a_stylist_leaving_one_salon_does_not_touch_another(
    client, settings, su, salon, other_salon
):
    customer = People(su).add(name="Customer").id
    elsewhere = _book(su, other_salon, customer, other_salon.stylist)
    token = _tokens(client, salon.stylist_user, Role.STYLIST)
    assert _delete(client, settings, STYLIST_URL, token).status_code == 204
    assert _status(su, elsewhere) == "confirmed"
    assert _user_status(su, other_salon.stylist_user) == "active"


# -- staff who also booked as a customer (L-7) ----------------------------------------------


@pytest.mark.parametrize(
    ("url", "role", "who"),
    [
        (STYLIST_URL, Role.STYLIST, "stylist_user"),
        (OWNER_URL, Role.TENANT_ADMIN, "owner"),
    ],
)
def test_staff_own_future_bookings_elsewhere_are_cancelled_too(
    client, settings, su, salon, other_salon, url, role, who
):
    person = getattr(salon, who)
    theirs = _book(su, other_salon, person, other_salon.stylist)  # they are the customer
    earlier = _book(su, other_salon, person, other_salon.stylist, hours=-24)
    token = _tokens(client, person, role)

    assert _delete(client, settings, url, token).status_code == 204

    assert _status(su, theirs) == "cancelled"
    assert _status(su, earlier) == "confirmed"  # the past stays as it was
    assert su.execute(
        "SELECT changes FROM audit.events WHERE entity_id = %s"
        " AND action = 'account.own_bookings_cancelled'",
        (person,),
    ).fetchone() == ({"cancelled_bookings": 1, "released_holds": 0},)


# -- a customer who works at a salon --------------------------------------------------------


def test_someone_who_runs_a_salon_cannot_delete_the_customer_account_first(
    client, settings, su, salon
):
    token = _tokens(client, salon.owner, Role.CUSTOMER)
    assert _delete(client, settings, CUSTOMER_URL, token).status_code == 409
    assert _user_status(su, salon.owner) == "active"
    assert su.execute(
        "SELECT closed_at IS NULL FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ).fetchone() == (True,)
