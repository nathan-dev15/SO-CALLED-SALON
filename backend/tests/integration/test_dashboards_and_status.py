"""Integration tests for S5-T2: dashboards, appointment status update, customer list.

Covers:
  - 401 / 403 guards for all five new routes
  - Owner dashboard: zeroes when empty, then correct metric counts
  - Appointment status update: future â†’ 409, wrong state â†’ 409, past confirmed â†’ 200
  - Owner customer list: empty, then populated, tenant isolation
  - Stylist dashboard: today and next-7-days counts
  - Admin dashboard: salon_stats, total_customers, bookings_last_30_days
  - Tenant isolation: owner cannot update another salon's appointment
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pyotp
import pytest

from app import cli
from app.core.permissions import Role
from app.core.secretbox import SecretBox
from app.db.session import Database
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import (
    PASSWORD_HASH,
    People,
    bearer,
    caller_headers,
    token_for,
)

_ADMIN_PASSWORD = "super_secret_pass_99"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _add_credentials(su, user_id: UUID) -> None:
    """Give a bare data.user() row a password and verified email so it can sign in."""
    su.execute(
        "UPDATE identity.users SET email_verified_at = now() WHERE id = %s",
        (user_id,),
    )
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)"
        " ON CONFLICT (user_id) DO NOTHING",
        (user_id, PASSWORD_HASH),
    )


@pytest.fixture
def salon(su):
    s = make_salon(Data(su))
    _add_credentials(su, s.owner)
    _add_credentials(su, s.stylist_user)
    return s


@pytest.fixture
def salon2(su):
    s = make_salon(Data(su))
    _add_credentials(su, s.owner)
    return s


@pytest.fixture
def customer(su):
    return People(su).add(name="Alice Smith")


@pytest.fixture
def owner_tok(client, salon):
    email = f"{salon.owner.hex}@example.test"
    return token_for(client, email, Role.TENANT_ADMIN)


@pytest.fixture
def stylist_tok(client, salon):
    email = f"{salon.stylist_user.hex}@example.test"
    return token_for(client, email, Role.STYLIST)


def _appt_at(
    su,
    salon,
    customer_id: UUID,
    offset_hours: float,
    *,
    status: str = "confirmed",
    with_item: bool = True,
) -> UUID:
    """Insert an appointment at now + offset_hours; return its id."""
    start = datetime.now(UTC) + timedelta(hours=offset_hours)
    end = start + timedelta(minutes=30)
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id,"
            "  starts_at, ends_at, total, status, cancelled_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, %s,"
            "  CASE WHEN %s = 'cancelled' THEN now() END)",
            (
                appt_id,
                salon.tenant,
                customer_id,
                salon.branch,
                salon.stylist,
                start,
                end,
                status,
                status,
            ),
        )
        if status != "cancelled":
            su.execute(
                "INSERT INTO booking.stylist_claims"
                " (tenant_id, stylist_id, during, booking_key, appointment_id)"
                " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
                (salon.tenant, salon.stylist, start, end, appt_id, appt_id),
            )
        if with_item:
            su.execute(
                "INSERT INTO booking.appointment_items"
                " (tenant_id, appointment_id, service_id, service_name, price, duration_minutes)"
                " VALUES (%s, %s, %s, 'Haircut', 300, 30)",
                (salon.tenant, appt_id, salon.service),
            )
    return appt_id


# ---------------------------------------------------------------------------
# 401 / 403 guards
# ---------------------------------------------------------------------------


def test_owner_dashboard_401(client):
    assert client.get("/api/v1/partner/dashboard").status_code == 401


def test_owner_dashboard_403_stylist(client, stylist_tok):
    assert client.get("/api/v1/partner/dashboard", headers=bearer(stylist_tok)).status_code == 403


def test_status_update_401(client):
    assert (
        client.patch(
            f"/api/v1/partner/appointments/{uuid4()}/status",
            json={"status": "completed"},
        ).status_code
        == 401
    )


def test_status_update_403_stylist(client, stylist_tok):
    r = client.patch(
        f"/api/v1/partner/appointments/{uuid4()}/status",
        json={"status": "completed"},
        headers=bearer(stylist_tok),
    )
    assert r.status_code == 403


def test_owner_customers_401(client):
    assert client.get("/api/v1/partner/customers").status_code == 401


def test_owner_customers_403_stylist(client, stylist_tok):
    assert client.get("/api/v1/partner/customers", headers=bearer(stylist_tok)).status_code == 403


def test_stylist_dashboard_401(client):
    assert client.get("/api/v1/stylist/dashboard").status_code == 401


def test_stylist_dashboard_403_owner(client, owner_tok):
    assert (
        client.get("/api/v1/stylist/dashboard", headers=bearer(owner_tok)).status_code == 403
    )


def test_admin_dashboard_401(client):
    assert client.get("/api/v1/admin/dashboard").status_code == 401


def test_admin_dashboard_403_owner(client, owner_tok):
    assert client.get("/api/v1/admin/dashboard", headers=bearer(owner_tok)).status_code == 403


# ---------------------------------------------------------------------------
# Owner dashboard â€” empty then with appointments
# ---------------------------------------------------------------------------


def test_owner_dashboard_empty(client, owner_tok):
    r = client.get("/api/v1/partner/dashboard", headers=bearer(owner_tok))
    assert r.status_code == 200
    body = r.json()
    assert body["today_count"] == 0
    assert body["next_7_days_count"] == 0
    assert body["month_completed"] == 0


def test_owner_dashboard_counts_next7(client, su, salon, owner_tok, customer):
    _appt_at(su, salon, customer.id, +1)   # future within 7 days
    r = client.get("/api/v1/partner/dashboard", headers=bearer(owner_tok))
    assert r.status_code == 200
    assert r.json()["next_7_days_count"] >= 1


def test_owner_dashboard_counts_completed(client, su, salon, owner_tok, customer):
    _appt_at(su, salon, customer.id, -2, status="completed")
    r = client.get("/api/v1/partner/dashboard", headers=bearer(owner_tok))
    assert r.status_code == 200
    assert r.json()["month_completed"] >= 1


# ---------------------------------------------------------------------------
# Appointment status update
# ---------------------------------------------------------------------------


def test_status_update_invalid_value_422(client, su, salon, owner_tok, customer):
    appt_id = _appt_at(su, salon, customer.id, -2)
    r = client.patch(
        f"/api/v1/partner/appointments/{appt_id}/status",
        json={"status": "confirmed"},  # not a permitted transition value
        headers=bearer(owner_tok),
    )
    assert r.status_code == 422


def test_status_update_future_appointment_409(client, su, salon, owner_tok, customer):
    appt_id = _appt_at(su, salon, customer.id, +2)  # ends_at > now
    r = client.patch(
        f"/api/v1/partner/appointments/{appt_id}/status",
        json={"status": "completed"},
        headers=bearer(owner_tok),
    )
    assert r.status_code == 409


def test_status_update_already_non_confirmed_409(client, su, salon, owner_tok, customer):
    appt_id = _appt_at(su, salon, customer.id, -1, status="completed")
    r = client.patch(
        f"/api/v1/partner/appointments/{appt_id}/status",
        json={"status": "no_show"},
        headers=bearer(owner_tok),
    )
    assert r.status_code == 409


def test_status_update_marks_completed(client, su, salon, owner_tok, customer):
    appt_id = _appt_at(su, salon, customer.id, -2)
    r = client.patch(
        f"/api/v1/partner/appointments/{appt_id}/status",
        json={"status": "completed"},
        headers=bearer(owner_tok),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "completed"


def test_status_update_marks_no_show(client, su, salon, owner_tok, customer):
    appt_id = _appt_at(su, salon, customer.id, -3)
    r = client.patch(
        f"/api/v1/partner/appointments/{appt_id}/status",
        json={"status": "no_show"},
        headers=bearer(owner_tok),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "no_show"


def test_status_update_cannot_reach_other_tenant(client, su, salon, salon2, owner_tok, customer):
    """Owner of salon cannot mark salon2's appointment â€” RLS returns not-found (409)."""
    appt_id = _appt_at(su, salon2, customer.id, -1)
    r = client.patch(
        f"/api/v1/partner/appointments/{appt_id}/status",
        json={"status": "completed"},
        headers=bearer(owner_tok),
    )
    assert r.status_code == 409


# ---------------------------------------------------------------------------
# Owner customer list
# ---------------------------------------------------------------------------


def test_owner_customers_empty(client, owner_tok):
    r = client.get("/api/v1/partner/customers", headers=bearer(owner_tok))
    assert r.status_code == 200
    assert r.json() == []


def test_owner_customers_shows_booking_customer(client, su, salon, owner_tok, customer):
    _appt_at(su, salon, customer.id, -1, status="completed")
    r = client.get("/api/v1/partner/customers", headers=bearer(owner_tok))
    assert r.status_code == 200
    ids = [row["id"] for row in r.json()]
    assert str(customer.id) in ids


def test_owner_customers_excludes_other_tenant_customer(
    client, su, salon, salon2, owner_tok, customer
):
    _appt_at(su, salon2, customer.id, -1)
    r = client.get("/api/v1/partner/customers", headers=bearer(owner_tok))
    assert r.status_code == 200
    assert r.json() == []


# ---------------------------------------------------------------------------
# Stylist dashboard
# ---------------------------------------------------------------------------


def test_stylist_dashboard_empty(client, stylist_tok):
    r = client.get("/api/v1/stylist/dashboard", headers=bearer(stylist_tok))
    assert r.status_code == 200
    body = r.json()
    assert body["today_count"] == 0
    assert body["next_7_days_count"] == 0


def test_stylist_dashboard_next7(client, su, salon, stylist_tok, customer):
    _appt_at(su, salon, customer.id, +1)
    r = client.get("/api/v1/stylist/dashboard", headers=bearer(stylist_tok))
    assert r.status_code == 200
    assert r.json()["next_7_days_count"] >= 1


# ---------------------------------------------------------------------------
# Admin dashboard (needs super admin login with TOTP)
# ---------------------------------------------------------------------------


@pytest.fixture
def operator(database):
    db = Database(database.url("OPERATOR_DATABASE_URL"))
    yield db
    db.dispose()


def _get_admin_token(client, settings, operator) -> str:
    """Create a super admin and return its signed-in MFA-verified token."""
    box = SecretBox(settings.mfa_encryption_key)
    email = f"admin-{uuid4().hex}@example.test"
    uri = cli.create_super_admin(operator, box, email=email, name="Admin", password=_ADMIN_PASSWORD)
    secret = parse_qs(urlsplit(uri).query)["secret"][0]
    code = pyotp.TOTP(secret).now()
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": _ADMIN_PASSWORD,
            "role": "SUPER_ADMIN",
            "otp": code,
        },
        headers=caller_headers(settings, "admin"),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_admin_dashboard_returns_metrics(client, settings, operator, su, salon):
    admin_tok = _get_admin_token(client, settings, operator)
    headers = bearer(admin_tok) | caller_headers(settings, "admin")
    r = client.get("/api/v1/admin/dashboard", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert "salons_pending" in body
    assert "salons_active" in body
    assert "salons_suspended" in body
    assert "total_customers" in body
    assert body["bookings_last_30_days"] >= 0

