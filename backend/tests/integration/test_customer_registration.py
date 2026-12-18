"""T2: customer registration, verification, resend and profile, over real roles and HTTP.

The email worker sets a token's hash and expiry; these tests do that step with the
superuser, exactly as `test_password_reset.py` does for the password-reset link.
"""

from app.core.permissions import Role
from app.core.security import hash_token

from .conftest import bearer, log_in, token_for

REGISTER = "/api/v1/customer/register"
VERIFY = "/api/v1/auth/email/verify"
RESEND = "/api/v1/auth/email/resend"
PROFILE = "/api/v1/customer/profile"


def _send(su, user_id, raw: str) -> None:
    su.execute(
        "UPDATE identity.one_time_tokens SET token_hash = %s,"
        " expires_at = clock_timestamp() + interval '30 minutes'"
        " WHERE user_id = %s AND used_at IS NULL",
        (hash_token(raw), user_id),
    )


# ---------------------------------------------------------------------------
# Registration, verification, resend
# ---------------------------------------------------------------------------


def test_register_verify_and_sign_in(client, su):
    response = client.post(
        REGISTER,
        json={"email": "new@example.test", "name": "Alice", "password": "a very long passphrase"},
    )
    assert response.status_code == 202
    assert response.json() == {"accepted": True}

    user_id = su.execute(
        "SELECT id FROM identity.users WHERE lower(email) = 'new@example.test'"
    ).fetchone()[0]
    assert su.execute(
        "SELECT status FROM identity.users WHERE id = %s", (user_id,)
    ).fetchone()[0] == "invited"

    _send(su, user_id, "raw-verify-token")
    verify = client.post(VERIFY, json={"token": "raw-verify-token"})
    assert verify.status_code == 204
    assert verify.content == b""

    assert su.execute(
        "SELECT status, email_verified_at IS NOT NULL FROM identity.users WHERE id = %s",
        (user_id,),
    ).fetchone() == ("active", True)

    signed_in = log_in(client, "new@example.test", Role.CUSTOMER, password="a very long passphrase")
    assert signed_in.status_code == 200

    # The link cannot be used twice.
    again = client.post(VERIFY, json={"token": "raw-verify-token"})
    assert again.status_code == 422
    assert again.json()["error"]["code"] == "invalid_link"


def test_register_never_reveals_an_existing_verified_account(client, people):
    person = people.add(verified=True)
    response = client.post(
        REGISTER,
        json={"email": person.email, "name": "Someone else", "password": "a very long passphrase"},
    )
    assert response.status_code == 202
    assert response.json() == {"accepted": True}


def test_register_for_an_invited_unverified_account_replaces_the_password_and_token(
    client, su, people
):
    person = people.add(status="invited", verified=False)
    old_token = su.execute(
        "SELECT id FROM identity.one_time_tokens WHERE user_id = %s", (person.id,)
    ).fetchone()
    assert old_token is None  # `people.add` makes no token; registration issues the first one

    response = client.post(
        REGISTER,
        json={"email": person.email, "name": "Alice", "password": "a replacement passphrase"},
    )
    assert response.status_code == 202
    count = su.execute(
        "SELECT count(*) FROM identity.one_time_tokens WHERE user_id = %s AND used_at IS NULL",
        (person.id,),
    ).fetchone()[0]
    assert count == 1

    # `usable` needs status=active too: signing in needs the (re-issued) link verified first.
    _send(su, person.id, "replacement-token")
    assert client.post(VERIFY, json={"token": "replacement-token"}).status_code == 204

    signed_in = log_in(client, person.email, Role.CUSTOMER, password="a replacement passphrase")
    assert signed_in.status_code == 200


def test_resend_reissues_a_token_and_a_newer_request_ends_the_older_link(client, su, people):
    person = people.add(verified=False)
    client.post(RESEND, json={"email": person.email})
    _send(su, person.id, "older")
    resend_again = client.post(RESEND, json={"email": person.email})
    assert resend_again.status_code == 202
    assert resend_again.json() == {"accepted": True}

    response = client.post(VERIFY, json={"token": "older"})
    assert response.status_code == 422


def test_resend_is_silent_for_an_already_verified_account(client, su, people):
    person = people.add(verified=True)
    response = client.post(RESEND, json={"email": person.email})
    assert response.status_code == 202
    count = su.execute(
        "SELECT count(*) FROM identity.one_time_tokens WHERE user_id = %s", (person.id,)
    ).fetchone()[0]
    assert count == 0


def test_resend_is_silent_for_an_unknown_email(client):
    response = client.post(RESEND, json={"email": "nobody@example.test"})
    assert response.status_code == 202
    assert response.json() == {"accepted": True}


# ---------------------------------------------------------------------------
# Profile: 401, 403, success, and D-018 rule 10 (email change -> 422)
# ---------------------------------------------------------------------------


def test_profile_get_401_without_a_token(client):
    assert client.get(PROFILE).status_code == 401


def test_profile_get_403_for_a_non_customer_role(client, two_tenants):
    t1, _ = two_tenants
    response = client.get(PROFILE, headers=bearer(t1.owner_token))
    assert response.status_code == 403


def test_profile_get_returns_the_callers_own_row(client, su, people):
    person = people.add(name="Alice")
    su.execute("UPDATE identity.users SET phone = '' WHERE id = %s", (person.id,))
    token = token_for(client, person.email, Role.CUSTOMER)
    response = client.get(PROFILE, headers=bearer(token))
    assert response.status_code == 200
    assert response.json() == {"name": "Alice", "email": person.email, "phone": ""}


def test_profile_patch_updates_name_and_phone(client, su, people):
    person = people.add(name="Alice")
    token = token_for(client, person.email, Role.CUSTOMER)
    response = client.patch(
        PROFILE,
        headers=bearer(token),
        json={"name": "Alicia", "email": person.email, "phone": "9999999999"},
    )
    assert response.status_code == 200
    assert response.json() == {"name": "Alicia", "email": person.email, "phone": "9999999999"}
    assert su.execute(
        "SELECT name, phone FROM identity.users WHERE id = %s", (person.id,)
    ).fetchone() == ("Alicia", "9999999999")


def test_profile_patch_refuses_an_email_change(client, su, people):
    """D-018 rule 10: customers cannot change their email in release 1."""
    person = people.add(name="Alice")
    token = token_for(client, person.email, Role.CUSTOMER)
    response = client.patch(
        PROFILE,
        headers=bearer(token),
        json={"name": "Alice", "email": "new-address@example.test", "phone": ""},
    )
    assert response.status_code == 422
    assert su.execute(
        "SELECT email FROM identity.users WHERE id = %s", (person.id,)
    ).fetchone()[0] == person.email


def test_profile_patch_401_without_a_token(client):
    response = client.patch(PROFILE, json={"name": "Alice", "email": "a@b.com", "phone": ""})
    assert response.status_code == 401


def test_profile_patch_403_for_a_non_customer_role(client, two_tenants):
    t1, _ = two_tenants
    response = client.patch(
        PROFILE,
        headers=bearer(t1.owner_token),
        json={"name": "Alice", "email": "a@b.com", "phone": ""},
    )
    assert response.status_code == 403


def test_profile_never_reaches_another_customers_row(client, people):
    """There is no id in the request: only the bearer token's own account can ever be read."""
    mine = people.add(name="Mine")
    other = people.add(name="Other")
    my_token = token_for(client, mine.email, Role.CUSTOMER)

    get_response = client.get(PROFILE, headers=bearer(my_token))
    assert get_response.json()["name"] == "Mine"

    patch_response = client.patch(
        PROFILE,
        headers=bearer(my_token),
        json={"name": "Changed", "email": mine.email, "phone": ""},
    )
    assert patch_response.json()["name"] == "Changed"

    other_token = token_for(client, other.email, Role.CUSTOMER)
    other_profile = client.get(PROFILE, headers=bearer(other_token))
    assert other_profile.json()["name"] == "Other"  # untouched by the first customer's patch
