"""Integration tests for T4 (hold, confirm, release) against a real Postgres role.

T4's own "425 unit tests pass" claim never ran against a real `salon_customer` role: every
existing booking test for these three routes is either mocked (unit) or exercises cancel/
reschedule/appointment-list (`test_booking_cancel_reschedule.py`), never a plain hold. A real
`salon_customer` connection enforces column-level GRANTs that a mock cannot catch -- which is
exactly how the `updated_at` grant mismatch in `repository.py` (release_active_hold,
confirm_hold, release_hold all set it explicitly; the grant in migrations/versions/0007_booking.py
only allows `status, confirm_request_id, appointment_id`) went unnoticed: it 500s every single
hold request with `psycopg.errors.InsufficientPrivilege`.
"""

from uuid import uuid4

import pytest

from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import caller_headers, token_for


@pytest.fixture
def salon(su):
    return make_salon(Data(su))


@pytest.fixture
def customer(su, people):
    return people.add()


@pytest.fixture
def tok(client, settings, customer):
    return token_for(client, customer.email, Role.CUSTOMER, headers=caller_headers(settings))


def _availability_body(salon, *, stylist_id=None):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(stylist_id) if stylist_id else None,
        "date": "2027-01-04",  # a Monday; matches make_salon's weekday=1 hours
    }


def _first_slot_id(client, tok, salon):
    response = client.post(
        "/api/v1/booking/availability", json=_availability_body(salon), headers=bearer(tok)
    )
    assert response.status_code == 200, response.text
    slots = response.json()
    assert slots, "fixture's working/stylist hours should offer at least one slot"
    return slots[0]["id"]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_a_plain_hold_does_not_500(client, salon, tok):
    """The actual bug: `release_active_hold` runs on every hold call and used to 500."""
    slot_id = _first_slot_id(client, tok, salon)
    body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    response = client.post("/api/v1/booking/holds", json=body, headers=bearer(tok))
    assert response.status_code == 200, response.text
    hold = response.json()
    assert {"id", "expires_at", "total", "currency"} <= set(hold)


def test_hold_then_confirm_does_not_500(client, salon, tok):
    slot_id = _first_slot_id(client, tok, salon)
    hold_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    hold = client.post("/api/v1/booking/holds", json=hold_body, headers=bearer(tok)).json()

    response = client.post(
        "/api/v1/booking/confirm",
        json={"hold_id": hold["id"], "request_id": str(uuid4())},
        headers=bearer(tok),
    )
    assert response.status_code == 200, response.text
    appointment = response.json()
    assert appointment["status"] == "confirmed"


def test_hold_then_release_does_not_500(client, salon, tok):
    slot_id = _first_slot_id(client, tok, salon)
    hold_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    hold = client.post("/api/v1/booking/holds", json=hold_body, headers=bearer(tok)).json()

    response = client.post(
        "/api/v1/booking/release", json={"hold_id": hold["id"]}, headers=bearer(tok)
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"released": True}


def _day_bounds():
    """UTC bounds of 2027-01-04, matching `_availability_body`'s fixed test date."""
    from datetime import UTC, datetime, timedelta

    day_start = datetime(2027, 1, 4, tzinfo=UTC)
    return day_start, day_start + timedelta(days=1)


def test_release_deletes_the_claim_so_get_busy_for_stylist_frees_it_immediately(
    client, app, salon, tok, customer
):
    """Bug fix: release_hold() used to only flip the hold's status column. The matching row
    in booking.stylist_claims was left behind with its original (120s) expires_at, so
    get_busy_for_stylist() -- which only looks at expires_at, never the hold's own status --
    kept reporting the slot busy until that original TTL elapsed on its own, even though the
    hold was already released. Drives the real hold/release routes and the real
    get_busy_for_stylist() against a real salon_customer connection; nothing mocked.

    Calls the repository function directly (rather than through `/booking/availability`,
    covered separately by
    test_availability_shows_another_customers_held_slot_as_busy_and_frees_it_on_release)
    so this test keeps verifying the exact mechanism release_hold() changes, independent of
    availability()'s own tenant-scope fix.
    """
    from app.db.roles import DbRole
    from app.db.session import Scope
    from app.modules.booking import repository as repo

    slot_id = _first_slot_id(client, tok, salon)
    hold_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(salon.stylist),
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    hold = client.post("/api/v1/booking/holds", json=hold_body, headers=bearer(tok)).json()

    db = app.state.services.api
    scope = Scope(user_id=customer.id, tenant_id=salon.tenant)
    day_start, day_end = _day_bounds()

    with db.transaction(DbRole.CUSTOMER, scope) as session:
        busy_before = repo.get_busy_for_stylist(
            session, salon.tenant, salon.stylist, day_start, day_end
        )
    assert any(b.is_hold for b in busy_before), "the active hold's claim must show as busy"

    release = client.post(
        "/api/v1/booking/release", json={"hold_id": hold["id"]}, headers=bearer(tok)
    )
    assert release.status_code == 200, release.text
    assert release.json() == {"released": True}

    with db.transaction(DbRole.CUSTOMER, scope) as session:
        busy_after = repo.get_busy_for_stylist(
            session, salon.tenant, salon.stylist, day_start, day_end
        )
    assert busy_after == [], (
        "the slot must free immediately on release, not wait out the hold's original TTL"
    )


def test_availability_shows_another_customers_held_slot_as_busy_and_frees_it_on_release(
    client, settings, salon, tok, people
):
    """Bug fix: service.availability() never called set_scope(), so its transaction's
    tenant_id stayed NULL throughout. The stylist_claims SELECT policy is
    "tenant_id = app.current_tenant_id()", which is NULL = NULL (no match) with no scope
    set, so get_busy_for_stylist() silently returned no claims at all -- for any caller --
    and every slot showed as free regardless of real holds or appointments. This is the
    black-box, cross-customer test that would have caught it: customer A holds a slot;
    customer B's availability() call for the same stylist/day must not show it; once A
    releases it, B must see it free again immediately (covering both bugs fixed on this
    branch and its parent at once).
    """
    slot_id = _first_slot_id(client, tok, salon)
    hold_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(salon.stylist),
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    hold = client.post("/api/v1/booking/holds", json=hold_body, headers=bearer(tok)).json()

    competitor = people.add()
    competitor_tok = token_for(
        client, competitor.email, Role.CUSTOMER, headers=caller_headers(settings)
    )
    availability_body = _availability_body(salon, stylist_id=salon.stylist)

    busy = client.post(
        "/api/v1/booking/availability", json=availability_body, headers=bearer(competitor_tok)
    )
    assert busy.status_code == 200, busy.text
    assert slot_id not in {s["id"] for s in busy.json()}, (
        "another customer's active hold must show as busy, not free"
    )

    release = client.post(
        "/api/v1/booking/release", json={"hold_id": hold["id"]}, headers=bearer(tok)
    )
    assert release.status_code == 200, release.text
    assert release.json() == {"released": True}

    free = client.post(
        "/api/v1/booking/availability", json=availability_body, headers=bearer(competitor_tok)
    )
    assert free.status_code == 200, free.text
    assert slot_id in {s["id"] for s in free.json()}, (
        "the slot must free immediately once the other customer releases it"
    )


def test_a_second_hold_deletes_the_firsts_claim_immediately(client, su, salon, tok):
    """Same bug as release_hold(), in release_active_hold() -- called on every new hold to
    replace the customer's previous one. The old claim must go with it immediately, not
    just the old hold's status.
    """
    slot_id = _first_slot_id(client, tok, salon)
    first_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(salon.stylist),
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    first = client.post("/api/v1/booking/holds", json=first_body, headers=bearer(tok))
    assert first.status_code == 200, first.text
    first_hold_id = first.json()["id"]

    # Same customer holds a different stylist for the same slot -- release_active_hold()
    # replaces the first hold (still on salon.stylist) with this one.
    second_body = {**first_body, "stylist_id": str(salon.colleague), "request_id": str(uuid4())}
    second = client.post("/api/v1/booking/holds", json=second_body, headers=bearer(tok))
    assert second.status_code == 200, second.text

    claim = su.execute(
        "SELECT 1 FROM booking.stylist_claims WHERE hold_id = %s", (first_hold_id,)
    ).fetchone()
    assert claim is None, "the first hold's claim must be deleted immediately when it's replaced"


def test_a_second_hold_releases_the_first_without_500(client, salon, tok):
    """`release_active_hold` is the exact call site that used to 500 on every hold."""
    slot_id = _first_slot_id(client, tok, salon)
    first_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(salon.stylist),
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    first = client.post("/api/v1/booking/holds", json=first_body, headers=bearer(tok))
    assert first.status_code == 200, first.text

    second_body = {**first_body, "stylist_id": str(salon.colleague), "request_id": str(uuid4())}
    second = client.post("/api/v1/booking/holds", json=second_body, headers=bearer(tok))
    assert second.status_code == 200, second.text

