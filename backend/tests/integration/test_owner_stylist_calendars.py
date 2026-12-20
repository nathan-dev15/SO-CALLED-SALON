"""Integration tests for S5-T1: owner and stylist appointment lists and calendar views.

Runs against a real Postgres instance with the real salon_tenant and salon_stylist roles
so column-level grants and RLS policies are exercised.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import People, bearer, caller_headers, token_for

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _bff(settings):
    return caller_headers(settings)


def _appt(su, salon, customer_id, offset_hours: float = 2.0, status: str = "confirmed"):
    """Insert one appointment + stylist claim + one appointment item."""
    start = datetime.now(UTC) + timedelta(hours=offset_hours)
    end = start + timedelta(minutes=30)
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id,"
            " starts_at, ends_at, total, status, cancelled_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, %s,"
            " CASE WHEN %s = 'cancelled' THEN now() END)",
            (appt_id, salon.tenant, customer_id, salon.branch, salon.stylist,
             start, end, status, status),
        )
        if status != "cancelled":
            su.execute(
                "INSERT INTO booking.stylist_claims"
                " (tenant_id, stylist_id, during, booking_key, appointment_id)"
                " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
                (salon.tenant, salon.stylist, start, end, appt_id, appt_id),
            )
    su.execute(
        "INSERT INTO booking.appointment_items"
        " (tenant_id, appointment_id, service_id, service_name, price, duration_minutes)"
        " VALUES (%s, %s, %s, 'Haircut', 300, 30)",
        (salon.tenant, appt_id, salon.service),
    )
    return appt_id


# ---------------------------------------------------------------------------
# Fixtures: salon A (the one under test) and salon B (for isolation checks)
# ---------------------------------------------------------------------------


@pytest.fixture
def salon_a(su):
    return make_salon(Data(su))


@pytest.fixture
def salon_b(su):
    return make_salon(Data(su))


@pytest.fixture
def customer(su):
    return People(su).add(name="Alice Smith")


@pytest.fixture
def owner_tok(client, settings, salon_a, su):
    """Sign-in token for salon A's owner (TENANT_ADMIN)."""
    email = f"{salon_a.owner.hex}@example.test"
    from app.core.security import hash_password
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)"
        " ON CONFLICT DO NOTHING",
        (salon_a.owner, hash_password("password123")),
    )
    su.execute(
        "UPDATE identity.users SET email_verified_at = now() WHERE id = %s",
        (salon_a.owner,),
    )
    return token_for(client, email, Role.TENANT_ADMIN, headers=_bff(settings))


@pytest.fixture
def stylist_tok(client, settings, salon_a, su):
    """Sign-in token for salon A's stylist."""
    email = f"{salon_a.stylist_user.hex}@example.test"
    from app.core.security import hash_password
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)"
        " ON CONFLICT DO NOTHING",
        (salon_a.stylist_user, hash_password("password123")),
    )
    su.execute(
        "UPDATE identity.users SET email_verified_at = now() WHERE id = %s",
        (salon_a.stylist_user,),
    )
    return token_for(client, email, Role.STYLIST, headers=_bff(settings))


# ---------------------------------------------------------------------------
# 401 / 403 guards
# ---------------------------------------------------------------------------


def test_owner_appointments_401(client, settings):
    r = client.get("/api/v1/partner/appointments", headers=_bff(settings))
    assert r.status_code == 401


def test_owner_appointments_403_customer(client, settings, customer):
    tok = token_for(client, customer.email, Role.CUSTOMER, headers=_bff(settings))
    r = client.get("/api/v1/partner/appointments",
                   headers={**_bff(settings), **bearer(tok)})
    assert r.status_code == 403


def test_owner_calendar_401(client, settings):
    r = client.get("/api/v1/partner/calendar", headers=_bff(settings))
    assert r.status_code == 401


def test_stylist_appointments_401(client, settings):
    r = client.get("/api/v1/stylist/appointments", headers=_bff(settings))
    assert r.status_code == 401


def test_stylist_appointments_403_owner(client, settings, owner_tok, salon_a):
    r = client.get("/api/v1/stylist/appointments",
                   headers={**_bff(settings), **bearer(owner_tok)})
    assert r.status_code == 403


def test_stylist_calendar_401(client, settings):
    r = client.get("/api/v1/stylist/calendar", headers=_bff(settings))
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Owner â€” appointment list (happy path)
# ---------------------------------------------------------------------------


def test_owner_appointments_empty(client, settings, salon_a, owner_tok):
    r = client.get("/api/v1/partner/appointments",
                   headers={**_bff(settings), **bearer(owner_tok)})
    assert r.status_code == 200
    assert r.json() == []


def test_owner_appointments_shows_booking(client, su, settings, salon_a, customer, owner_tok):
    _appt(su, salon_a, customer.id)
    r = client.get("/api/v1/partner/appointments",
                   headers={**_bff(settings), **bearer(owner_tok)})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["status"] == "confirmed"
    assert row["services"] == ["Haircut"]
    assert "customer_name" in row
    assert "customer_email" in row
    assert "stylist_name" in row
    assert row["currency"] == "INR"


# ---------------------------------------------------------------------------
# Owner â€” calendar
# ---------------------------------------------------------------------------


def test_owner_calendar_returns_events(client, su, settings, salon_a, customer, owner_tok):
    _appt(su, salon_a, customer.id)
    r = client.get("/api/v1/partner/calendar",
                   headers={**_bff(settings), **bearer(owner_tok)})
    assert r.status_code == 200
    events = r.json()
    assert len(events) == 1
    ev = events[0]
    assert "title" in ev
    assert "starts_at" in ev
    assert "ends_at" in ev
    assert "stylist_name" in ev
    assert "Haircut" in ev["title"]


# ---------------------------------------------------------------------------
# Owner â€” stylist-calendar filter
# ---------------------------------------------------------------------------


def test_owner_stylist_calendar_unfiltered(client, su, settings, salon_a, customer, owner_tok):
    _appt(su, salon_a, customer.id)
    r = client.get("/api/v1/partner/stylist-calendar",
                   headers={**_bff(settings), **bearer(owner_tok)})
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_owner_stylist_calendar_filtered_match(
    client, su, settings, salon_a, customer, owner_tok
):
    _appt(su, salon_a, customer.id)
    r = client.get(
        f"/api/v1/partner/stylist-calendar?stylist_id={salon_a.stylist}",
        headers={**_bff(settings), **bearer(owner_tok)},
    )
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_owner_stylist_calendar_filtered_no_match(
    client, su, settings, salon_a, customer, owner_tok
):
    _appt(su, salon_a, customer.id)
    r = client.get(
        f"/api/v1/partner/stylist-calendar?stylist_id={uuid4()}",
        headers={**_bff(settings), **bearer(owner_tok)},
    )
    assert r.status_code == 200
    assert r.json() == []


# ---------------------------------------------------------------------------
# Tenant isolation â€” owner A cannot see salon B's appointments
# ---------------------------------------------------------------------------


def test_owner_cannot_see_other_tenant_appointments(
    client, su, settings, salon_a, salon_b, customer, owner_tok
):
    _appt(su, salon_b, customer.id)  # appointment belongs to salon B
    r = client.get("/api/v1/partner/appointments",
                   headers={**_bff(settings), **bearer(owner_tok)})
    assert r.status_code == 200
    assert r.json() == []  # salon A's owner sees nothing from salon B


# ---------------------------------------------------------------------------
# Stylist â€” appointment list (happy path)
# ---------------------------------------------------------------------------


def test_stylist_appointments_empty(client, settings, salon_a, stylist_tok):
    r = client.get("/api/v1/stylist/appointments",
                   headers={**_bff(settings), **bearer(stylist_tok)})
    assert r.status_code == 200
    assert r.json() == []


def test_stylist_appointments_shows_own(client, su, settings, salon_a, customer, stylist_tok):
    _appt(su, salon_a, customer.id)
    r = client.get("/api/v1/stylist/appointments",
                   headers={**_bff(settings), **bearer(stylist_tok)})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["status"] == "confirmed"
    assert row["services"] == ["Haircut"]
    # D-020: first name only, no email
    assert "customer_first_name" in row
    assert "customer_email" not in row
    assert row["customer_first_name"] == "Alice"  # first word of "Alice Smith"


# ---------------------------------------------------------------------------
# Stylist â€” calendar
# ---------------------------------------------------------------------------


def test_stylist_calendar_returns_events(client, su, settings, salon_a, customer, stylist_tok):
    _appt(su, salon_a, customer.id)
    r = client.get("/api/v1/stylist/calendar",
                   headers={**_bff(settings), **bearer(stylist_tok)})
    assert r.status_code == 200
    events = r.json()
    assert len(events) == 1
    ev = events[0]
    assert "title" in ev
    assert "starts_at" in ev
    assert "Haircut" in ev["title"]

