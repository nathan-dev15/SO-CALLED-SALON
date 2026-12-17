"""The local test accounts of `app.seed`, signed in through the API."""

import pytest

from app import seed

from .conftest import PASSWORD, log_in, token_for

ROLES = {account.email: account.role for account in seed.ACCOUNTS}


@pytest.fixture
def env(database, su, monkeypatch):
    values = {**database.env, "APP_ENV": "development", "SEED_PASSWORD": PASSWORD}
    monkeypatch.setattr(seed, "load_env", lambda: values)
    return values


def test_every_seeded_account_signs_in(env, client, su):
    assert seed.main() == 0

    assert sorted(ROLES.values()) == sorted(
        ["TENANT_ADMIN", "STYLIST", "TENANT_ADMIN", "STYLIST", "CUSTOMER"]
    )
    for email, role in ROLES.items():
        token_for(client, email, role)

    tenants = dict(
        su.execute(
            "SELECT u.email, s.tenant_id FROM identity.sessions s"
            " JOIN identity.users u ON u.id = s.user_id WHERE u.email = ANY(%s)",
            (list(ROLES),),
        ).fetchall()
    )
    owner_a, stylist_a, owner_b, stylist_b, customer = (tenants[email] for email in ROLES)
    assert owner_a == stylist_a != owner_b == stylist_b
    assert customer is None and None not in (owner_a, owner_b)


def test_a_second_run_keeps_the_rows_and_resets_the_password(env, client, su):
    assert seed.main() == 0
    su.execute(
        "UPDATE salon.memberships SET status = 'disabled' WHERE user_id IN"
        " (SELECT id FROM identity.users WHERE email = ANY(%s))",
        (list(ROLES),),
    )
    env["SEED_PASSWORD"] = "another long password"

    assert seed.main() == 0

    for email, role in ROLES.items():
        assert log_in(client, email, role).status_code == 401
        token_for(client, email, role, password="another long password")
    count = su.execute(
        "SELECT count(*) FROM identity.users WHERE email = ANY(%s)", (list(ROLES),)
    ).fetchone()[0]
    assert count == len(ROLES)


def test_without_a_password_setting_one_is_generated_and_printed(env, client, capsys):
    del env["SEED_PASSWORD"]

    assert seed.main() == 0

    password = capsys.readouterr().out.split("Password for all of them: ")[1].split()[0]
    email, role = next(iter(ROLES.items()))
    token_for(client, email, role, password=password)


def test_a_given_password_is_not_printed(env, capsys):
    assert seed.main() == 0
    assert PASSWORD not in capsys.readouterr().out


@pytest.mark.parametrize("environment", ["production", "Production", "", None, "staging"])
def test_it_refuses_outside_local_environments(env, capsys, monkeypatch, environment):
    if environment is None:
        del env["APP_ENV"]  # unset means production, as for the API
    else:
        env["APP_ENV"] = environment
    monkeypatch.setattr(seed, "admin_connection", lambda *args: pytest.fail("connected"))

    assert seed.main() == 1
    assert "APP_ENV" in capsys.readouterr().err


def test_a_password_that_is_too_short_stops_it(env, capsys):
    env["SEED_PASSWORD"] = "short"
    assert seed.main() == 1
    assert "Stopped" in capsys.readouterr().err
