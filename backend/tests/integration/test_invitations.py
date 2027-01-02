"""Invitations over real roles, grants and row security (EM-05).

The email worker sets a token's hash and expiry; the tests do that step with the superuser.
"""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier, Event
from urllib.parse import parse_qs, urlsplit

import pyotp
import pytest
from fastapi.testclient import TestClient

from app import cli
from app.core.permissions import Role
from app.core.secretbox import SecretBox
from app.core.security import hash_email_code, hash_token
from app.modules.identity import repository as identity
from app.modules.staff import repository as staff
from app.modules.tenants import repository as tenants

from .conftest import PASSWORD, bearer, caller_headers, log_in, token_for

ACCEPT = "/api/v1/auth/invitations/accept"
TENANTS = "/api/v1/admin/tenants"
PARTNER = "/api/v1/partner"
CHOSEN = "a passphrase of their own"
ADMIN_PASSWORD = "an operator password"


def _email() -> str:
    return f"{uuid.uuid4().hex}@example.test"


@pytest.fixture
def admin(client, settings, operator, clock, su):
    """Headers of a signed-in Super Admin."""
    email = _email()
    uri = cli.create_super_admin(
        operator,
        SecretBox(settings.mfa_encryption_key),
        email=email,
        name="Platform Admin",
        password=ADMIN_PASSWORD,
    )
    secret = parse_qs(urlsplit(uri).query)["secret"][0]
    headers = caller_headers(settings, "admin")
    token = token_for(
        client,
        email,
        "SUPER_ADMIN",
        password=ADMIN_PASSWORD,
        otp=pyotp.TOTP(secret).at(int(clock())),
        headers=headers,
    )
    return headers | bearer(token)


def _send(su, email: str) -> str:
    """What the worker does for the newest unused link of an address."""
    raw = uuid.uuid4().hex
    updated = su.execute(
        "UPDATE identity.one_time_tokens SET token_hash = %s,"
        " expires_at = clock_timestamp() + interval '72 hours'"
        " WHERE used_at IS NULL AND user_id ="
        " (SELECT id FROM identity.users WHERE email = %s)",
        (hash_token(raw), email),
    )
    assert updated.rowcount == 1
    return raw


def _accept(client, raw: str, password: str = CHOSEN):
    return client.post(ACCEPT, json={"token": raw, "password": password})


def _category(su) -> str:
    (found,) = su.execute(
        "SELECT id::text FROM platform.tenant_categories WHERE name = 'Unisex Salon'"
    ).fetchone()
    return found


def _verified_code(client, su, admin, email: str) -> str:
    """Ask for a code, do the worker's part, and type it back."""
    sent = client.post(
        f"{TENANTS}/email-code",
        json={"values": {"owner_email": email, "owner_name": "Priya"}},
        headers=admin,
    )
    assert sent.status_code == 201, sent.text
    code_id = sent.json()["id"]
    su.execute(
        "UPDATE identity.email_codes SET code_hash = %s,"
        " expires_at = clock_timestamp() + interval '10 minutes' WHERE id = %s",
        (hash_email_code(code_id, "246810"), code_id),
    )
    verified = client.post(
        f"{TENANTS}/email-code/{code_id}/verify",
        json={"values": {"code": "246810"}},
        headers=admin,
    )
    assert verified.status_code == 204, verified.text
    return code_id


def _create(client, su, admin, email: str):
    values = {
        "name": "Studio", "owner_name": "Priya", "owner_email": email, "city": "Chennai",
        "category_id": _category(su),
        "email_code_id": _verified_code(client, su, admin, email),
    }
    response = client.post(TENANTS, json={"values": values}, headers=admin)
    assert response.status_code == 201, response.text
    return response


def _create_salon(client, su, admin, email: str) -> str:
    """A salon whose owner is still invited, as those made before release 1 are."""
    tenant_id = _create(client, su, admin, email).json()["id"]
    user = "(SELECT id FROM identity.users WHERE email = %s)"
    su.execute(
        "UPDATE salon.memberships SET status = 'invited', accepted_at = NULL"
        " WHERE tenant_id = %s",
        (tenant_id,),
    )
    su.execute(f"DELETE FROM identity.credentials WHERE user_id = {user}", (email,))
    su.execute(
        "UPDATE identity.users SET status = 'invited', email_verified_at = NULL"
        " WHERE email = %s",
        (email,),
    )
    su.execute(f"DELETE FROM messaging.email_outbox WHERE user_id = {user}", (email,))
    resent = client.post(f"{TENANTS}/{tenant_id}/invite", headers=admin)
    assert resent.status_code == 202, resent.text
    return tenant_id


def _row(client, admin, tenant_id: str) -> dict:
    rows = client.get(TENANTS, headers=admin).json()["rows"]
    return next(r for r in rows if r["id"] == tenant_id)["values"]


def _invite(client, owner: str, email: str, name: str = "Asha"):
    return client.post(
        f"{PARTNER}/stylists",
        json={"values": {"name": name, "email": email}},
        headers=bearer(owner),
    )


def _membership(su, tenant_id, email: str):
    return su.execute(
        "SELECT m.id, m.status, m.invited_email, m.accepted_at IS NOT NULL"
        " FROM salon.memberships m JOIN identity.users u ON u.id = m.user_id"
        " WHERE m.tenant_id = %s AND u.email = %s",
        (tenant_id, email),
    ).fetchone()


def test_an_invited_owner_accepts_and_signs_in(client, su, admin):
    email = _email()
    tenant_id = _create_salon(client, su, admin, email)
    assert _row(client, admin, tenant_id)["owner_status"] == "invited"
    queued = su.execute(
        "SELECT o.tenant_id::text FROM messaging.email_outbox o"
        " JOIN identity.users u ON u.id = o.user_id WHERE u.email = %s",
        (email,),
    ).fetchall()
    assert queued == [(tenant_id,)]
    raw = _send(su, email)

    response = _accept(client, raw)

    assert response.status_code == 204, response.text
    token_for(client, email, Role.TENANT_ADMIN, password=CHOSEN)
    assert _row(client, admin, tenant_id)["owner_status"] == "active"
    assert _membership(su, tenant_id, email)[1:] == ("active", email, True)
    again = _accept(client, raw)
    assert (again.status_code, again.json()["error"]["code"]) == (422, "invalid_link")
    event = su.execute(
        "SELECT tenant_id::text FROM audit.events WHERE action = 'auth.invitation_accepted'"
        " AND entity_id = %s",
        (_membership(su, tenant_id, email)[0],),
    ).fetchone()
    assert event == (tenant_id,)
    resent = client.post(f"{TENANTS}/{tenant_id}/invite", headers=admin)
    assert resent.status_code == 409


def test_a_resent_invitation_ends_the_older_link(client, su, admin):
    email = _email()
    tenant_id = _create_salon(client, su, admin, email)
    older = _send(su, email)

    resent = client.post(f"{TENANTS}/{tenant_id}/invite", headers=admin)

    assert resent.status_code == 202, resent.text
    newer = _send(su, email)
    assert _accept(client, older).status_code == 422
    assert _accept(client, newer).status_code == 204
    count = su.execute(
        "SELECT count(*) FROM messaging.email_outbox WHERE tenant_id = %s", (tenant_id,)
    ).fetchone()[0]
    assert count == 1  # the replaced token's row went with it
    unknown = client.post(f"{TENANTS}/{uuid.uuid4()}/invite", headers=admin)
    assert unknown.status_code == 404


def test_a_disabled_owner_who_never_accepted_can_be_invited_again(client, su, admin):
    email = _email()
    tenant_id = _create_salon(client, su, admin, email)
    su.execute(
        "UPDATE salon.memberships SET status = 'disabled' WHERE tenant_id = %s", (tenant_id,)
    )

    resent = client.post(f"{TENANTS}/{tenant_id}/invite", headers=admin)

    assert resent.status_code == 202, resent.text
    assert _accept(client, _send(su, email)).status_code == 204


def test_a_stylist_is_invited_accepts_is_disabled_and_is_invited_again(
    client, su, two_tenants
):
    first, _ = two_tenants
    email = _email()

    created = _invite(client, first.owner_token, email)

    assert created.status_code == 201, created.text
    [row] = created.json()["rows"]
    # The account is hidden from the owner until acceptance, so this is what they typed.
    assert (row["values"]["email"], row["values"]["status"]) == (email, "invited")
    assert _invite(client, first.owner_token, email).status_code == 409
    assert _accept(client, _send(su, email)).status_code == 204
    token = token_for(client, email, Role.STYLIST, password=CHOSEN)
    membership_id = _membership(su, first.id, email)[0]

    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (row["id"],))
    assert _membership(su, first.id, email)[1] == "disabled"

    again = _invite(client, first.owner_token, email, name="Asha R")

    assert again.status_code == 201, again.text
    [same] = again.json()["rows"]
    assert same["id"] == row["id"]
    assert (same["values"]["name"], same["values"]["status"]) == ("Asha R", "invited")
    assert _membership(su, first.id, email)[:2] == (membership_id, "invited")
    assert log_in(client, email, Role.STYLIST, password=CHOSEN).status_code == 401
    assert _accept(client, _send(su, email), "one more long passphrase").status_code == 204
    assert client.get("/api/v1/session", headers=bearer(token)).status_code == 401
    token_for(client, email, Role.STYLIST, password="one more long passphrase")


def test_active_at_another_business_is_409_and_the_link_stays_usable(client, su, two_tenants):
    first, second = two_tenants
    email = second.stylist.email
    assert _invite(client, first.owner_token, email).status_code == 201
    raw = _send(su, email)

    response = _accept(client, raw)

    assert response.status_code == 409, response.text
    assert _membership(su, first.id, email)[1] == "invited"
    token_for(client, email, Role.STYLIST, password=PASSWORD)  # nothing was changed
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (second.stylist_id,))
    assert _accept(client, raw).status_code == 204


def test_a_super_admin_address_is_refused_without_a_token(client, su, admin, two_tenants):
    first, _ = two_tenants
    email = su.execute(
        "SELECT u.email FROM identity.users u JOIN identity.platform_admins p"
        " ON p.user_id = u.id ORDER BY u.created_at DESC LIMIT 1"
    ).fetchone()[0]

    assert _invite(client, first.owner_token, email).status_code == 422
    refused = client.post(
        f"{TENANTS}/email-code",
        json={"values": {"owner_email": email, "owner_name": "P"}},
        headers=admin,
    )
    assert refused.status_code == 422
    count = su.execute(
        "SELECT count(*) FROM identity.one_time_tokens t JOIN identity.users u"
        " ON u.id = t.user_id WHERE u.email = %s",
        (email,),
    ).fetchone()[0]
    assert count == 0


def test_names_are_trimmed_and_a_duplicate_name_is_409(client, su, two_tenants):
    first, _ = two_tenants
    owner = bearer(first.owner_token)

    for path, values, inactive_code in (
        ("branches", {"city": "Chennai"}, "branch_name_taken"),
        (
            "services",
            {"price": 100, "duration_minutes": 30, "category": "Hair"},
            "service_name_inactive",
        ),
    ):
        url = f"{PARTNER}/{path}"
        made = client.post(url, json={"values": values | {"name": "  Main  "}}, headers=owner)
        assert made.status_code == 201, made.text
        assert made.json()["rows"][0]["values"]["name"] == "Main"
        same = client.post(url, json={"values": values | {"name": "main "}}, headers=owner)
        assert same.status_code == 409
        # A deactivated row keeps its name: only the database's index sees this one.
        su.execute(f"UPDATE salon.{path} SET active = false WHERE tenant_id = %s", (first.id,))
        kept = client.post(url, json={"values": values | {"name": "MAIN"}}, headers=owner)
        assert (kept.status_code, kept.json()["error"]["code"]) == (409, inactive_code)


def test_deactivating_a_stylist_ends_their_sessions_and_their_link(client, su, two_tenants):
    first, _ = two_tenants
    owner = bearer(first.owner_token)
    off = {"id": str(first.stylist_id), "values": {"status": "disabled"}}

    response = client.patch(f"{PARTNER}/stylists", json=off, headers=owner)

    assert response.status_code == 200, response.text
    assert response.json()["rows"][0]["values"]["status"] == "disabled"
    stylist = bearer(first.stylist_token)
    assert client.get("/api/v1/session", headers=stylist).status_code == 401
    assert log_in(client, first.stylist.email, Role.STYLIST).status_code == 401
    assert client.get("/api/v1/session", headers=owner).status_code == 200

    email = _email()
    [row] = _invite(client, first.owner_token, email).json()["rows"]
    raw = _send(su, email)
    off["id"] = row["id"]
    assert client.patch(f"{PARTNER}/stylists", json=off, headers=owner).status_code == 200
    assert _accept(client, raw).status_code == 422
    queued = su.execute(
        "SELECT count(*) FROM messaging.email_outbox o JOIN identity.users u"
        " ON u.id = o.user_id WHERE u.email = %s",
        (email,),
    ).fetchone()[0]
    assert queued == 0


def test_stylist_deactivation_and_invitation_acceptance_can_run_together(client, su, two_tenants):
    first, _ = two_tenants
    email = _email()
    created = _invite(client, first.owner_token, email)
    assert created.status_code == 201
    [stylist] = created.json()["rows"]
    link = _send(su, email)
    ready = Barrier(2, timeout=10)

    def accept():
        ready.wait()
        with closing(TestClient(client.app)) as invitation_client:
            return _accept(invitation_client, link)

    with ThreadPoolExecutor(max_workers=1) as pool:
        acceptance = pool.submit(accept)
        ready.wait()
        response = client.patch(
            f"{PARTNER}/stylists",
            json={"id": stylist["id"], "values": {"status": "disabled"}},
            headers=bearer(first.owner_token),
        )
        accepted = acceptance.result(timeout=15)

    assert response.status_code == 200, response.text
    assert accepted.status_code in (204, 422), accepted.text
    if accepted.status_code == 422:
        assert accepted.json()["error"]["code"] == "invalid_link"
    assert _membership(su, first.id, email)[1] == "disabled"
    assert _accept(client, link).status_code == 422
    assert log_in(client, email, Role.STYLIST, password=CHOSEN).status_code == 401


def test_an_owner_who_is_also_a_stylist_keeps_owner_access(client, su, two_tenants):
    first, _ = two_tenants
    owner = bearer(first.owner_token)
    [row] = _invite(client, first.owner_token, first.owner.email).json()["rows"]
    as_stylist = bearer(token_for(client, first.owner.email, Role.STYLIST))
    off = {"id": row["id"], "values": {"status": "disabled"}}

    assert client.patch(f"{PARTNER}/stylists", json=off, headers=owner).status_code == 200

    assert client.get("/api/v1/session", headers=as_stylist).status_code == 401
    assert client.get("/api/v1/session", headers=owner).status_code == 200
    token_for(client, first.owner.email, Role.TENANT_ADMIN)


def test_a_stylist_invitation_can_be_resent_until_accepted(client, su, two_tenants):
    first, second = two_tenants
    owner = bearer(first.owner_token)
    email = _email()
    [row] = _invite(client, first.owner_token, email).json()["rows"]
    older = _send(su, email)
    url = f"{PARTNER}/stylists/{row['id']}/invite"
    assert client.post(url, headers=bearer(second.owner_token)).status_code == 404

    resent = client.post(url, headers=owner)

    assert resent.status_code == 202, resent.text
    newer = _send(su, email)
    assert _accept(client, older).status_code == 422
    assert _accept(client, newer).status_code == 204
    assert client.post(url, headers=owner).status_code == 409


def test_the_owner_email_can_be_changed_until_accepted(client, su, admin):
    wrong, right = _email(), _email()
    tenant_id = _create_salon(client, su, admin, wrong)
    old_link = _send(su, wrong)

    def move(email):
        body = {"id": tenant_id, "values": {"owner_email": email}}
        return client.patch(TENANTS, json=body, headers=admin)

    response = move(right)

    assert response.status_code == 200, response.text
    [row] = response.json()["rows"]
    assert (row["values"]["owner_email"], row["values"]["owner_status"]) == (right, "invited")
    assert _accept(client, old_link).status_code == 422
    assert _membership(su, tenant_id, wrong)[1] == "disabled"

    # And back: the first membership is used again.
    assert move(wrong).status_code == 200
    assert move(right).status_code == 200
    assert _accept(client, _send(su, right)).status_code == 204
    token_for(client, right, Role.TENANT_ADMIN, password=CHOSEN)
    assert move(_email()).status_code == 409
    assert move(right).status_code == 200  # unchanged


def test_an_owner_who_accepts_during_email_correction_keeps_their_membership(
    client, su, admin, monkeypatch
):
    original_email, replacement_email = _email(), _email()
    tenant_id = _create_salon(client, su, admin, original_email)
    link = _send(su, original_email)
    read_owner = tenants.owner_membership
    accepted = []

    def read_before_acceptance(session, requested_tenant):
        owner = read_owner(session, requested_tenant)
        if str(requested_tenant) == tenant_id and not accepted:
            # Complete acceptance after the correction has read the old membership.
            with closing(TestClient(client.app)) as invitation_client:
                accepted.append(_accept(invitation_client, link).status_code)
        return owner

    monkeypatch.setattr(tenants, "owner_membership", read_before_acceptance)
    response = client.patch(
        TENANTS,
        json={"id": tenant_id, "values": {"owner_email": replacement_email}},
        headers=admin,
    )

    assert accepted == [204]
    assert response.status_code == 409, response.text
    assert response.json()["error"]["message"] == "The owner has already accepted the invitation"
    assert _membership(su, tenant_id, original_email)[1:] == ("active", original_email, True)
    assert _membership(su, tenant_id, replacement_email) is None


def test_an_owner_cannot_be_moved_to_someone_who_already_works(client, su, admin, two_tenants):
    first, _ = two_tenants
    tenant_id = _create_salon(client, su, admin, _email())

    body = {"id": tenant_id, "values": {"owner_email": first.stylist.email}}

    assert client.patch(TENANTS, json=body, headers=admin).status_code == 409


# Forced overlaps of acceptance with the two changes that withdraw a link. One request is
# paused while it holds its row locks, and the other is started and seen to wait for them.
# Acceptance is paused after it has locked the token and the membership, before it locks the
# account and sessions. A change is paused after it has changed the membership: were the link
# withdrawn after that, instead of before it, the two requests would deadlock.


def _overlap(su, monkeypatch, pause_in, first, second):
    """Both responses, `first` and then `second`.

    `pause_in` is (module, function name, which calls of it to pause after).
    """
    module, name, matches = pause_in
    held, release = Event(), Event()
    original = getattr(module, name)

    def pause(*args, **kwargs):
        result = original(*args, **kwargs)
        if matches(kwargs):
            held.set()
            assert release.wait(20), "never released"
        return result

    monkeypatch.setattr(module, name, pause)
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            one = pool.submit(first)
            assert held.wait(10), "the first request never reached the pause"
            other = pool.submit(second)
            deadline = time.monotonic() + 10
            while not su.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                " AND cardinality(pg_blocking_pids(pid)) > 0"
            ).fetchone()[0]:
                assert not other.done(), f"did not wait: {other.result().text}"
                assert time.monotonic() < deadline, "the second request never blocked"
                time.sleep(0.02)
        finally:
            release.set()
        return one.result(timeout=20), other.result(timeout=20)


ACCEPTING = (identity, "replace_password", lambda given: True)
DEACTIVATING = (staff, "update_stylist", lambda given: given.get("active") is False)
CORRECTING = (tenants, "disable_owner", lambda given: True)


def _account(su, email: str):
    """Account status, and whether it has a password."""
    return su.execute(
        "SELECT u.status, c.user_id IS NOT NULL FROM identity.users u"
        " LEFT JOIN identity.credentials c ON c.user_id = u.id WHERE u.email = %s",
        (email,),
    ).fetchone()


def _invited_stylist(client, su, tenant):
    """(email, link, a call that deactivates them and renames them at once)."""
    email = _email()
    created = _invite(client, tenant.owner_token, email)
    assert created.status_code == 201, created.text
    [row] = created.json()["rows"]

    def deactivate():
        return client.patch(
            f"{PARTNER}/stylists",
            json={"id": row["id"], "values": {"name": "Renamed", "status": "disabled"}},
            headers=bearer(tenant.owner_token),
        )

    return email, _send(su, email), deactivate


def _assert_deactivated(client, su, tenant, email: str, link: str) -> None:
    assert _membership(su, tenant.id, email)[1] == "disabled"
    active = su.execute(
        "SELECT s.active FROM salon.stylists s WHERE s.membership_id = %s",
        (_membership(su, tenant.id, email)[0],),
    ).fetchone()[0]
    assert active is False
    again = _accept(client, link)
    assert (again.status_code, again.json()["error"]["code"]) == (422, "invalid_link")
    assert log_in(client, email, Role.STYLIST, password=CHOSEN).status_code == 401


def test_deactivation_waits_for_an_acceptance_in_progress(
    client, su, two_tenants, monkeypatch
):
    first, _ = two_tenants
    email, link, deactivate = _invited_stylist(client, su, first)

    accepted, deactivated = _overlap(
        su, monkeypatch, ACCEPTING, lambda: _accept(client, link), deactivate
    )

    assert accepted.status_code == 204, accepted.text
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["rows"][0]["values"]["status"] == "disabled"
    assert _membership(su, first.id, email)[3] is True  # accepted, then deactivated
    _assert_deactivated(client, su, first, email, link)


def test_acceptance_waits_for_a_deactivation_in_progress(client, su, two_tenants, monkeypatch):
    first, _ = two_tenants
    email, link, deactivate = _invited_stylist(client, su, first)

    deactivated, accepted = _overlap(
        su, monkeypatch, DEACTIVATING, deactivate, lambda: _accept(client, link)
    )

    assert deactivated.status_code == 200, deactivated.text
    assert (accepted.status_code, accepted.json()["error"]["code"]) == (422, "invalid_link")
    assert _membership(su, first.id, email)[3] is False
    assert _account(su, email) == ("invited", False)
    _assert_deactivated(client, su, first, email, link)


def _owner_correction(client, su, admin):
    """(tenant, old email, new email, old link, a call that corrects it and more)."""
    old, new = _email(), _email()
    tenant_id = _create_salon(client, su, admin, old)
    values = {"owner_email": new, "name": "Renamed", "status": "approved", "city": "Madurai"}

    def correct():
        body = {"id": tenant_id, "values": values}
        return client.patch(TENANTS, json=body, headers=admin)

    return tenant_id, old, new, _send(su, old), correct


def test_an_email_correction_loses_to_an_acceptance_in_progress(client, su, admin, monkeypatch):
    tenant_id, old, new, link, correct = _owner_correction(client, su, admin)

    accepted, corrected = _overlap(
        su, monkeypatch, ACCEPTING, lambda: _accept(client, link), correct
    )

    assert accepted.status_code == 204, accepted.text
    assert corrected.status_code == 409, corrected.text
    assert _membership(su, tenant_id, old)[1:] == ("active", old, True)
    assert _membership(su, tenant_id, new) is None and _account(su, new) is None
    row = _row(client, admin, tenant_id)  # nothing else of the refused request was kept
    assert (row["owner_email"], row["name"], row["status"]) == (old, "Studio", "pending")
    token_for(client, old, Role.TENANT_ADMIN, password=CHOSEN)


def test_an_acceptance_loses_to_an_email_correction_in_progress(client, su, admin, monkeypatch):
    tenant_id, old, new, link, correct = _owner_correction(client, su, admin)

    corrected, accepted = _overlap(
        su, monkeypatch, CORRECTING, correct, lambda: _accept(client, link)
    )

    assert corrected.status_code == 200, corrected.text
    assert (accepted.status_code, accepted.json()["error"]["code"]) == (422, "invalid_link")
    assert _membership(su, tenant_id, old)[1:] == ("disabled", old, False)
    assert _account(su, old) == ("invited", False)
    assert _membership(su, tenant_id, new)[1:] == ("invited", new, False)
    assert _accept(client, link).status_code == 422
    assert _accept(client, _send(su, new)).status_code == 204
    token_for(client, new, Role.TENANT_ADMIN, password=CHOSEN)


def test_a_new_owner_signs_in_with_the_temporary_password_and_replaces_it(
    client, settings, su, admin
):
    email = _email()
    access = _create(client, su, admin, email).json()
    assert access["login_url"] == "https://salon.example/partner/login"
    temporary = access["temporary_password"]
    assert _row(client, admin, access["id"])["owner_status"] == "temporary"
    assert _row(client, admin, access["id"])["category"] == "Unisex Salon"

    token = token_for(client, email, Role.TENANT_ADMIN, password=temporary)
    session = client.get("/api/v1/session", headers=bearer(token)).json()
    assert session["must_change_password"] is True
    refused = client.get(f"{PARTNER}/services", headers=bearer(token))
    assert (refused.status_code, refused.json()["error"]["code"]) == (
        403, "password_change_required",
    )

    changed = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": temporary, "new_password": CHOSEN},
        headers=bearer(token),
    )
    assert changed.status_code == 204, changed.text
    assert client.get("/api/v1/session", headers=bearer(token)).status_code == 401
    fresh = token_for(client, email, Role.TENANT_ADMIN, password=CHOSEN)
    assert client.get(f"{PARTNER}/services", headers=bearer(fresh)).status_code == 200
    assert _row(client, admin, access["id"])["owner_status"] == "active"
    late = client.post(f"{TENANTS}/{access['id']}/temporary-password", headers=admin)
    assert late.status_code == 409


def _audited(su, *actions: str) -> list[str]:
    rows = su.execute(
        "SELECT action FROM audit.events WHERE action = ANY(%s) ORDER BY action", (list(actions),)
    ).fetchall()
    return [action for (action,) in rows]


def test_the_owner_name_corrected_after_the_code_was_sent_is_the_one_stored(client, su, admin):
    email = _email()
    code_id = _verified_code(client, su, admin, email)  # asked for as "Priya"
    values = {
        "name": "Studio", "owner_name": "Priya Raman", "owner_email": email, "city": "Chennai",
        "category_id": _category(su), "email_code_id": code_id,
    }
    assert client.post(TENANTS, json={"values": values}, headers=admin).status_code == 201
    stored = su.execute("SELECT name FROM identity.users WHERE email = %s", (email,)).fetchone()
    assert stored == ("Priya Raman",)
    again = client.post(TENANTS, json={"values": values}, headers=admin)
    assert again.status_code == 422 and "temporary_password" not in again.text


def test_asking_for_and_checking_a_code_is_audited_without_the_code(client, su, admin):
    email = _email()
    sent = client.post(
        f"{TENANTS}/email-code",
        json={"values": {"owner_email": email, "owner_name": "Priya"}},
        headers=admin,
    )
    code_id = sent.json()["id"]
    su.execute(
        "UPDATE identity.email_codes SET code_hash = %s,"
        " expires_at = clock_timestamp() + interval '10 minutes' WHERE id = %s",
        (hash_email_code(code_id, "246810"), code_id),
    )
    verify = f"{TENANTS}/email-code/{code_id}/verify"
    for code, status in (("000000", 422), ("246810", 204)):
        reply = client.post(verify, json={"values": {"code": code}}, headers=admin)
        assert reply.status_code == status
    rows = su.execute(
        "SELECT action, coalesce(changes::text, '') FROM audit.events"
        " WHERE entity_id = %s ORDER BY action",
        (code_id,),
    ).fetchall()
    assert [action for action, _ in rows] == [
        "tenant.email_code_refused",
        "tenant.email_code_requested",
        "tenant.email_code_verified",
    ]
    assert not any("246810" in changes or email in changes for _, changes in rows)


def test_who_may_ask_for_a_temporary_password_and_change_one(client, su, admin):
    email = _email()
    access = _create(client, su, admin, email).json()
    path = f"{TENANTS}/{access['id']}/temporary-password"
    temporary = access["temporary_password"]
    owner = bearer(token_for(client, email, Role.TENANT_ADMIN, password=temporary))
    body = {"current_password": ADMIN_PASSWORD, "new_password": CHOSEN}
    assert client.post(path).status_code == 401
    assert client.post(path, headers={**admin, **owner}).status_code == 403
    missing = f"{TENANTS}/{uuid.uuid4()}/temporary-password"
    assert client.post(missing, headers=admin).status_code == 404
    assert client.post("/api/v1/auth/password/change", json=body).status_code == 401
    refused = client.post("/api/v1/auth/password/change", json=body, headers=admin)
    assert refused.status_code == 403
    assert client.post(path, headers=admin).status_code == 200
