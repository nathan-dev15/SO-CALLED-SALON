"""Login, session and logout for customers, owners and stylists."""

import hashlib
import logging
import uuid
from dataclasses import replace

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from app.core.config import Environment, Settings
from app.core.logging import JsonFormatter
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.main import create_app
from app.modules.identity.memberships import DatabaseMemberships

from .conftest import PASSWORD, bearer, caller_headers, log_in, token_for

WRONG = "not the right password"


def session_of(client, token, **headers):
    return client.get("/api/v1/session", headers={**bearer(token), **headers})


def test_a_customer_signs_in_and_reads_the_session(client, people, su):
    person = people.add(name="Asha")
    response = log_in(client, f"  {person.email.upper()} ", "CUSTOMER")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "expires_in"}
    assert body["expires_in"] == 3600
    assert response.headers["Cache-Control"] == "no-store"
    token = body["access_token"]
    assert 1 <= len(token) <= 3800

    session = session_of(client, token)
    assert session.status_code == 200
    # Optional fields are omitted, not null.
    assert session.json() == {"role": "CUSTOMER", "permissions": [], "display_name": "Asha"}

    stored = su.execute(
        "SELECT token_hash, role, audience, mfa_verified,"
        " extract(epoch FROM expires_at - created_at)"
        " FROM identity.sessions WHERE user_id = %s",
        (person.id,),
    ).fetchone()
    assert bytes(stored[0]) == hashlib.sha256(token.encode()).digest()
    assert stored[1:4] == ("CUSTOMER", "app", False)
    assert 3590 <= stored[4] <= 3601


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
def test_staff_sign_in_with_a_membership(client, people, memberships, su, role):
    person = people.add()
    membership = memberships.add(person.id, role)

    session = session_of(client, token_for(client, person.email, role)).json()

    assert session["role"] == role
    assert session["permissions"] == sorted(ROLE_PERMISSIONS[role])
    assert "mfa_verified" not in session
    row = su.execute(
        "SELECT membership_id, tenant_id FROM identity.sessions WHERE user_id = %s", (person.id,)
    ).fetchone()
    assert row == (membership.membership_id, membership.tenant_id)


@pytest.mark.parametrize("status", ["invited", "disabled"])
@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
def test_only_an_active_membership_can_sign_in(client, people, memberships, su, role, status):
    person = people.add()
    memberships.add(person.id, role, status=status)

    assert refusal(log_in(client, person.email, role)) == REFUSED
    assert su.execute(
        "SELECT count(*) FROM identity.sessions WHERE user_id = %s", (person.id,)
    ).fetchone()[0] == 0


def test_a_stylist_without_a_stylist_record_cannot_sign_in(client, people, memberships):
    person = people.add()
    memberships.add(person.id, Role.STYLIST, record=False)
    assert refusal(log_in(client, person.email, Role.STYLIST)) == REFUSED


def refusal(response):
    error = response.json()["error"]
    return (
        response.status_code,
        error["code"],
        error["message"],
        response.headers.get("WWW-Authenticate"),
    )


REFUSED = (401, "unauthorized", "Authentication failed", "Bearer")


def test_every_failure_looks_the_same(client, people, su):
    ordinary = people.add()
    unverified = people.add(verified=False)
    disabled = people.add(status="disabled")
    invited = people.add(status="invited")
    admin = people.add()
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (admin.id,))

    attempts = [
        log_in(client, f"nobody-{uuid.uuid4().hex}@example.test", "CUSTOMER"),
        log_in(client, ordinary.email, "CUSTOMER", password=WRONG),
        log_in(client, ordinary.email, "CUSTOMER", password="x" * 200),
        log_in(client, ordinary.email, "TENANT_ADMIN"),  # a role the account does not hold
        log_in(client, ordinary.email, "STYLIST"),
        log_in(client, unverified.email, "CUSTOMER"),
        log_in(client, disabled.email, "CUSTOMER"),
        log_in(client, invited.email, "CUSTOMER"),
        log_in(client, admin.email, "CUSTOMER"),  # Super Admin accounts have no app sign-in
        log_in(client, ordinary.email, "SUPER_ADMIN", otp="123456"),
    ]

    assert [refusal(response) for response in attempts] == [REFUSED] * len(attempts)
    assert su.execute(
        "SELECT count(*) FROM identity.sessions WHERE user_id = ANY(%s)",
        ([p.id for p in (ordinary, unverified, disabled, invited, admin)],),
    ).fetchone()[0] == 0


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"email": "a@b.test", "password": "x", "role": "OWNER"},
        {"email": "a@b.test", "password": "x", "role": "CUSTOMER", "tenant_id": "x"},
    ],
)
def test_a_bad_body_is_422_without_echo(client, body):
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 422
    assert "a@b.test" not in response.text


def test_logout_revokes_the_token_and_is_always_204(client, people):
    person = people.add()
    first = token_for(client, person.email, "CUSTOMER")
    second = token_for(client, person.email, "CUSTOMER")

    for _ in range(2):  # the second time the token is already invalid
        response = client.post("/api/v1/auth/logout", headers=bearer(first))
        assert (response.status_code, response.content) == (204, b"")
    assert client.post("/api/v1/auth/logout", headers=bearer("unknown")).status_code == 204
    assert client.post("/api/v1/auth/logout").status_code == 204

    assert session_of(client, first).status_code == 401
    assert session_of(client, second).status_code == 200  # only the presented one


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer nonsense"},
                                    {"Authorization": "Basic abc"}])
def test_session_without_a_valid_token_is_401(client, header):
    assert client.get("/api/v1/session", headers=header).status_code == 401


def test_an_expired_session_is_refused(client, people, su):
    person = people.add()
    token = token_for(client, person.email, "CUSTOMER")
    su.execute(
        "UPDATE identity.sessions SET expires_at = now() - interval '1 second'"
        " WHERE user_id = %s",
        (person.id,),
    )
    assert session_of(client, token).status_code == 401


def test_disabling_an_account_acts_on_the_next_request(client, people, su):
    person = people.add()
    token = token_for(client, person.email, "CUSTOMER")
    su.execute("UPDATE identity.users SET status = 'disabled' WHERE id = %s", (person.id,))
    assert session_of(client, token).status_code == 401


@pytest.mark.parametrize("status", ["disabled", "invited"])
@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
def test_a_membership_that_stops_being_active_stops_the_next_request(
    client, people, memberships, su, role, status
):
    person = people.add()
    membership = memberships.add(person.id, role)
    token = token_for(client, person.email, role)
    assert session_of(client, token).status_code == 200

    su.execute(
        "UPDATE salon.memberships SET status = %s WHERE id = %s",
        (status, membership.membership_id),
    )
    assert session_of(client, token).status_code == 401
    assert log_in(client, person.email, role).status_code == 401


def test_a_removed_stylist_record_stops_the_next_request(client, people, memberships, su):
    person = people.add()
    membership = memberships.add(person.id, Role.STYLIST)
    token = token_for(client, person.email, Role.STYLIST)
    assert session_of(client, token).status_code == 200

    su.execute("DELETE FROM salon.stylists WHERE id = %s", (membership.stylist_id,))
    assert session_of(client, token).status_code == 401


def test_a_membership_of_another_tenant_than_the_session_is_refused(
    settings, people, memberships
):
    """The session's foreign key prevents this; the service checks it anyway."""

    class Elsewhere(DatabaseMemberships):
        moved = False

        def find_active(self, session, user_id, role, membership_id=None):
            found = super().find_active(session, user_id, role, membership_id)
            return replace(found, tenant_id=uuid.uuid4()) if self.moved else found

    person = people.add()
    memberships.add(person.id, Role.TENANT_ADMIN)
    directory = Elsewhere()
    with TestClient(create_app(settings, memberships=directory)) as client:
        token = token_for(client, person.email, Role.TENANT_ADMIN)
        assert session_of(client, token).status_code == 200
        directory.moved = True
        assert session_of(client, token).status_code == 401


def test_promotion_to_super_admin_ends_app_sessions(client, people, su):
    person = people.add()
    token = token_for(client, person.email, "CUSTOMER")
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (person.id,))
    assert session_of(client, token).status_code == 401


def test_only_the_five_newest_sessions_stay(client, people):
    person = people.add()
    tokens = [token_for(client, person.email, "CUSTOMER") for _ in range(7)]
    assert [session_of(client, t).status_code for t in tokens] == [401, 401] + [200] * 5


def test_an_outdated_password_hash_is_renewed_at_sign_in(client, people, su):
    person = people.add()
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    su.execute(
        "UPDATE identity.credentials SET password_hash = %s WHERE user_id = %s",
        (weak, person.id),
    )
    token_for(client, person.email, "CUSTOMER")
    stored = su.execute(
        "SELECT password_hash FROM identity.credentials WHERE user_id = %s", (person.id,)
    ).fetchone()[0]
    assert stored != weak
    token_for(client, person.email, "CUSTOMER")  # and the new one works


def test_sign_in_and_out_are_audited_without_personal_data(client, settings, people, su):
    person = people.add()
    headers = {**caller_headers(settings, ip="203.0.113.9"), "X-Request-ID": "audit-1"}
    log_in(client, person.email, "CUSTOMER", password=WRONG, headers=headers)
    token = token_for(client, person.email, "CUSTOMER", headers=headers)
    client.post("/api/v1/auth/logout", headers={**headers, **bearer(token)})

    rows = su.execute(
        "SELECT action, actor_user_id, actor_role, entity_type, host(source_ip), request_id,"
        " row_to_json(e)::text FROM audit.events e WHERE entity_id = %s ORDER BY id",
        (person.id,),
    ).fetchall()
    assert [row[:3] for row in rows] == [
        ("auth.sign_in_failed", None, "CUSTOMER"),
        ("auth.sign_in", person.id, "CUSTOMER"),
        ("auth.sign_out", person.id, "CUSTOMER"),
    ]
    assert all(row[3:6] == ("user", "203.0.113.9", "audit-1") for row in rows)
    text = " ".join(row[6] for row in rows)
    assert person.email not in text
    assert PASSWORD not in text
    assert token not in text


def test_no_credential_reaches_the_log(client, settings, people):
    person = people.add()
    lines: list[str] = []
    handler = logging.Handler()
    handler.setFormatter(JsonFormatter())
    handler.emit = lambda record: lines.append(handler.format(record))
    logging.getLogger().addHandler(handler)
    try:
        headers = caller_headers(settings)
        token = token_for(client, person.email, "CUSTOMER", headers=headers)
        session_of(client, token, **headers)
        log_in(client, person.email, "CUSTOMER", password=WRONG, headers=headers)
    finally:
        logging.getLogger().removeHandler(handler)

    text = "\n".join(lines)
    assert str(person.id) in text  # the request log carries the user id
    for secret in (PASSWORD, WRONG, token, person.email, settings.bff_key_web):
        assert secret not in text


def test_health_ready_pings_both_pools(client):
    assert client.get("/health/ready").status_code == 200


@pytest.mark.parametrize("broken", ["database_url", "admin_database_url"])
def test_health_ready_and_sign_in_report_an_unreachable_database(database, broken):
    from sqlalchemy.engine import make_url

    urls = {
        "database_url": database.url("DATABASE_URL"),
        "admin_database_url": database.url("ADMIN_DATABASE_URL"),
    }
    urls[broken] = make_url(urls[broken]).set(port=1).render_as_string(hide_password=False)
    settings = replace(Settings(environment=Environment.TEST), **urls)
    with TestClient(create_app(settings)) as client:
        assert client.get("/health/ready").status_code == 503
        assert client.get("/health/live").status_code == 200
        if broken == "database_url":
            response = log_in(client, "a@b.test", "CUSTOMER")
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "unavailable"
