"""The command line and Super Admin sign-in with TOTP."""

import uuid
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import pyotp
import pytest
from fastapi.testclient import TestClient

from app import cli
from app.core.secretbox import SecretBox
from app.main import create_app

from .conftest import bearer, caller_headers, log_in

PASSWORD = "an operator password"


def secret_of(uri: str) -> str:
    return parse_qs(urlsplit(uri).query)["secret"][0]


@dataclass
class Admin:
    email: str
    secret: str
    clock: object

    def code(self, steps_ahead: int = 0) -> str:
        return pyotp.TOTP(self.secret).at(int(self.clock()) + steps_ahead * 30)


@pytest.fixture
def box(settings):
    return SecretBox(settings.mfa_encryption_key)


@pytest.fixture
def admin(operator, box, clock, su):
    email = f"admin-{uuid.uuid4().hex}@example.test"
    uri = cli.create_super_admin(
        operator, box, email=email, name="Platform Admin", password=PASSWORD
    )
    return Admin(email, secret_of(uri), clock)


@pytest.fixture
def sign_in(client, settings):
    def attempt(email, otp, *, password=PASSWORD, app="admin", target=None):
        return log_in(
            target or client,
            email,
            "SUPER_ADMIN",
            password=password,
            otp=otp,
            headers=caller_headers(settings, app) if app else None,
        )

    return attempt


def session_of(client, settings, token, app="admin"):
    headers = bearer(token) | (caller_headers(settings, app) if app else {})
    return client.get("/api/v1/session", headers=headers)


def test_the_cli_stores_a_dedicated_account_and_only_encrypted_secrets(admin, su):
    row = su.execute(
        "SELECT u.id, u.status, u.email_verified_at IS NOT NULL, c.password_hash,"
        " m.secret_encrypted, m.confirmed_at IS NOT NULL"
        " FROM identity.users u JOIN identity.platform_admins p ON p.user_id = u.id"
        " JOIN identity.credentials c ON c.user_id = u.id"
        " JOIN identity.mfa_factors m ON m.user_id = u.id WHERE u.email = %s",
        (admin.email,),
    ).fetchone()
    assert row[1:3] == ("active", True)
    assert row[3].startswith("$argon2id$")
    assert admin.secret.encode() not in bytes(row[4])
    assert row[5] is True
    event = su.execute(
        "SELECT action FROM audit.events WHERE entity_id = %s", (row[0],)
    ).fetchone()
    assert event == ("super_admin.create",)


def test_super_admin_signs_in_with_a_code(client, settings, sign_in, admin, su):
    response = sign_in(admin.email, admin.code())
    assert response.status_code == 200
    assert response.json()["expires_in"] == 3600

    session = session_of(client, settings, response.json()["access_token"]).json()
    assert session["role"] == "SUPER_ADMIN"
    assert session["mfa_verified"] is True
    assert session["display_name"] == "Platform Admin"
    assert "super_admin.tenants.write" in session["permissions"]


@pytest.mark.parametrize("otp", [None, "", "abcdef", "12345", "wrong"])
def test_no_token_without_a_valid_code(sign_in, admin, su, otp):
    if otp == "wrong":
        valid = {admin.code(step) for step in (-1, 0, 1, 2)}
        otp = next(f"{n:06d}" for n in range(10) if f"{n:06d}" not in valid)
    assert sign_in(admin.email, otp).status_code == 401
    assert su.execute(
        "SELECT count(*) FROM identity.sessions s JOIN identity.users u ON u.id = s.user_id"
        " WHERE u.email = %s",
        (admin.email,),
    ).fetchone()[0] == 0


def test_a_right_code_with_a_wrong_password_is_refused_and_not_used_up(sign_in, admin):
    code = admin.code()
    assert sign_in(admin.email, code, password="wrong password!").status_code == 401
    assert sign_in(admin.email, code).status_code == 200


def test_a_code_works_once_and_older_steps_are_refused(sign_in, admin):
    code, earlier = admin.code(), admin.code(-1)
    assert sign_in(admin.email, code).status_code == 200
    assert sign_in(admin.email, code).status_code == 401
    assert sign_in(admin.email, earlier).status_code == 401
    assert sign_in(admin.email, admin.code(1)).status_code == 200


@pytest.mark.parametrize("sender", ["web", None])
def test_super_admin_sign_in_needs_the_admin_apps_key(sign_in, admin, su, sender):
    assert sign_in(admin.email, admin.code(), app=sender).status_code == 401
    # Refused before counting, so outsiders cannot use up the account's limit.
    assert su.execute("SELECT count(*) FROM identity.rate_limits").fetchone()[0] == 0


@pytest.mark.parametrize("sender", ["web", None])
def test_an_admin_session_is_useless_without_the_admin_apps_key(
    client, settings, sign_in, admin, sender
):
    token = sign_in(admin.email, admin.code()).json()["access_token"]
    assert session_of(client, settings, token, sender).status_code == 401
    assert session_of(client, settings, token).status_code == 200


def test_a_new_sign_in_ends_the_earlier_session(client, settings, sign_in, admin):
    first = sign_in(admin.email, admin.code()).json()["access_token"]
    second = sign_in(admin.email, admin.code(1)).json()["access_token"]
    assert session_of(client, settings, first).status_code == 401
    assert session_of(client, settings, second).status_code == 200


def test_logout_ends_an_admin_session(client, settings, sign_in, admin):
    token = sign_in(admin.email, admin.code()).json()["access_token"]
    headers = bearer(token) | caller_headers(settings, "admin")
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert session_of(client, settings, token).status_code == 401


def age(su, email, minutes: int) -> None:
    su.execute(
        "UPDATE identity.sessions s SET last_seen_at = now() - make_interval(mins => %s),"
        " created_at = now() - interval '30 minutes'"
        " FROM identity.users u WHERE u.id = s.user_id AND u.email = %s",
        (minutes, email),
    )


def test_an_idle_admin_session_ends_and_activity_keeps_it(
    client, settings, sign_in, admin, su
):
    token = sign_in(admin.email, admin.code()).json()["access_token"]
    age(su, admin.email, 14)
    assert session_of(client, settings, token).status_code == 200
    seen = su.execute(
        "SELECT now() - last_seen_at < interval '1 minute' FROM identity.sessions s"
        " JOIN identity.users u ON u.id = s.user_id WHERE u.email = %s",
        (admin.email,),
    ).fetchone()[0]
    assert seen is True
    age(su, admin.email, 16)
    assert session_of(client, settings, token).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE identity.users SET status = 'disabled' WHERE email = %s",
        "DELETE FROM identity.platform_admins WHERE user_id ="
        " (SELECT id FROM identity.users WHERE email = %s)",
    ],
)
def test_removing_the_admin_acts_on_the_next_request(
    client, settings, sign_in, admin, su, change
):
    token = sign_in(admin.email, admin.code()).json()["access_token"]
    su.execute(change, (admin.email,))
    assert session_of(client, settings, token).status_code == 401
    assert sign_in(admin.email, admin.code(1)).status_code == 401


@pytest.mark.usefixtures("frozen_rate_limit_clock")
def test_admin_sign_in_is_limited_to_five_failures(sign_in, admin):
    for _ in range(5):
        assert sign_in(admin.email, "000000", password="wrong password!").status_code == 401
    response = sign_in(admin.email, admin.code())
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "450"  # the rest of the frozen window


def test_a_reset_replaces_password_and_secret_and_ends_sessions(
    client, settings, sign_in, admin, operator, box
):
    token = sign_in(admin.email, admin.code()).json()["access_token"]
    uri = cli.reset_super_admin(
        operator, box, email=admin.email.upper(), password="the replacement password"
    )
    assert secret_of(uri) != admin.secret
    assert session_of(client, settings, token).status_code == 401
    assert sign_in(admin.email, admin.code(1)).status_code == 401  # old password and secret

    admin.secret = secret_of(uri)
    response = sign_in(admin.email, admin.code(), password="the replacement password")
    assert response.status_code == 200  # the used-step memory went with the old secret


def test_the_cli_refuses_bad_requests(admin, operator, box, people):
    customer = people.add()
    with pytest.raises(cli.CliError, match="exists"):
        cli.create_super_admin(
            operator, box, email=customer.email, name="N", password=PASSWORD
        )
    with pytest.raises(cli.CliError, match="exists"):
        cli.create_super_admin(operator, box, email=admin.email, name="N", password=PASSWORD)
    with pytest.raises(cli.CliError, match="No Super Admin"):
        cli.reset_super_admin(operator, box, email=customer.email, password=PASSWORD)
    with pytest.raises(cli.CliError, match="Password"):
        cli.create_super_admin(operator, box, email="x@example.test", name="N", password="short")
    with pytest.raises(cli.CliError, match="email"):
        cli.create_super_admin(operator, box, email="nobody", name="N", password=PASSWORD)
    with pytest.raises(cli.CliError, match="name"):
        cli.create_super_admin(
            operator, box, email="x@example.test", name="  ", password=PASSWORD
        )


def test_the_command_reads_settings_prompts_and_prints_the_uri_once(
    database, settings, monkeypatch, capsys, su
):
    monkeypatch.setattr(
        cli,
        "load_env",
        lambda: {
            "OPERATOR_DATABASE_URL": database.url("OPERATOR_DATABASE_URL"),
            "MFA_ENCRYPTION_KEY": settings.mfa_encryption_key,
        },
    )
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: PASSWORD)
    email = f"cli-{uuid.uuid4().hex}@example.test"

    assert cli.main(["create-super-admin", "--email", email, "--name", "Cli Admin"]) == 0
    output = capsys.readouterr().out
    assert output.count("otpauth://totp/") == 1
    assert PASSWORD not in output

    assert cli.main(["create-super-admin", "--email", email, "--name", "Cli Admin"]) == 1
    assert "exists" in capsys.readouterr().err
    assert cli.main(["reset-super-admin", "--email", email]) == 0


def test_the_command_stops_without_settings_or_matching_passwords(
    monkeypatch, capsys, database, settings
):
    arguments = ["reset-super-admin", "--email", "a@example.test"]
    monkeypatch.setattr(cli, "load_env", dict)
    assert cli.main(arguments) == 1
    assert "OPERATOR_DATABASE_URL, MFA_ENCRYPTION_KEY" in capsys.readouterr().err

    monkeypatch.setattr(
        cli,
        "load_env",
        lambda: {
            "OPERATOR_DATABASE_URL": database.url("OPERATOR_DATABASE_URL"),
            "MFA_ENCRYPTION_KEY": settings.mfa_encryption_key,
        },
    )
    typed = iter([PASSWORD, PASSWORD + "x"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: next(typed))
    assert cli.main(arguments) == 1
    assert "differ" in capsys.readouterr().err


def test_production_without_the_admin_key_refuses_admin_sign_in(settings, admin, sign_in):
    from dataclasses import replace

    from app.core.config import Environment

    strict = replace(settings, environment=Environment.PRODUCTION, bff_key_admin=None)
    with TestClient(create_app(strict, clock=admin.clock)) as client:
        response = sign_in(admin.email, admin.code(), app=None, target=client)
        assert response.status_code == 401
