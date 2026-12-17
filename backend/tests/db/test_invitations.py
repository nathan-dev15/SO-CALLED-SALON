"""Migration 0005: owner onboarding, acceptance and deactivation."""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting
from datetime import timedelta
from uuid import uuid4

import pytest
from psycopg.errors import (
    ExclusionViolation,
    InsufficientPrivilege,
    RestrictViolation,
    UniqueViolation,
)
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.permissions import Role
from app.core.security import hash_password, hash_token, new_token
from app.db.audit import record_event
from app.db.membership import find_active_membership
from app.db.outbox import claim_due_email, enqueue_email, record_email_result
from app.db.roles import DbRole
from app.db.session import Scope, switch_role
from app.db.tokens import accept_invitation, consume_token, issue_token

from .salon_data import make_salon


@pytest.fixture
def salon(data):
    return make_salon(data)


def run(database, role, statement: str, scope: Scope = Scope(), **parameters) -> int:
    with database.transaction(role, scope) as session:
        return session.execute(text(statement), parameters).rowcount


def refused(database, role, statement: str, scope: Scope = Scope(), error=InsufficientPrivilege,
            **parameters) -> None:
    with pytest.raises(DBAPIError) as caught:
        run(database, role, statement, scope, **parameters)
    assert isinstance(caught.value.orig, error), caught.value.orig


def invite(data, tenant, *, status="invited", role="stylist", expires="1 hour"):
    """An invited person with a live link: (user, membership, raw token)."""
    user = data.user(status="invited")
    membership = data.membership(tenant, user=user, role=role, status=status)
    return user, membership, link(data, user, membership, expires=expires)


def link(data, user, membership, *, expires="1 hour") -> str:
    raw = new_token()
    data.token(user, kind="invitation", membership=membership, token_hash=hash_token(raw),
               expires=expires)
    return raw


def accept(api, raw: str):
    with api.transaction(DbRole.AUTH) as session:
        return accept_invitation(session, token_hash=hash_token(raw))


def state(data, membership) -> tuple:
    return data.connection.execute(
        "SELECT status, accepted_at IS NOT NULL FROM salon.memberships WHERE id = %s",
        (membership,),
    ).fetchone()


def unused(data, raw: str) -> bool:
    return data.scalar(
        "SELECT used_at IS NULL FROM identity.one_time_tokens WHERE token_hash = %s",
        (hash_token(raw),),
    )


def visible_accounts(api, salon) -> set:
    with api.transaction(DbRole.TENANT, salon.owner_scope) as session:
        return set(session.execute(text("SELECT id FROM identity.users")).scalars())


# --- what an owner can and cannot do ------------------------------------------------------


@pytest.mark.parametrize("status", ["invited", "disabled"])
def test_an_owner_cannot_activate_a_membership(api, data, salon, status):
    _, membership, _ = invite(data, salon.tenant, status=status)
    refused(api, DbRole.TENANT,
            "UPDATE salon.memberships SET status = 'active' WHERE id = :id",
            salon.owner_scope, id=membership)
    assert state(data, membership) == (status, False)


def test_an_owner_may_activate_themself_as_a_stylist(api, data, salon):
    membership = uuid4()
    run(api, DbRole.TENANT,
        "INSERT INTO salon.memberships (id, tenant_id, user_id, role, status)"
        " VALUES (:id, :tenant, :user, 'stylist', 'invited')",
        salon.owner_scope, id=membership, tenant=salon.tenant, user=salon.owner)
    assert run(api, DbRole.TENANT,
               "UPDATE salon.memberships SET status = 'active' WHERE id = :id",
               salon.owner_scope, id=membership) == 1
    assert state(data, membership) == ("active", False)


def test_an_owner_cannot_claim_that_someone_accepted(api, data, salon):
    person = data.user(status="invited")
    refused(api, DbRole.TENANT,
            "INSERT INTO salon.memberships (tenant_id, user_id, role, status, accepted_at)"
            " VALUES (:tenant, :user, 'stylist', 'invited', now())",
            salon.owner_scope, tenant=salon.tenant, user=person)
    _, membership, _ = invite(data, salon.tenant)
    refused(api, DbRole.TENANT,
            "UPDATE salon.memberships SET accepted_at = now() WHERE id = :id",
            salon.owner_scope, id=membership)
    assert run(api, DbRole.TENANT,
               "INSERT INTO salon.memberships"
               " (tenant_id, user_id, role, status, invited_email)"
               " VALUES (:tenant, :user, 'stylist', 'invited', 'typed@example.test')",
               salon.owner_scope, tenant=salon.tenant, user=person) == 1


def test_account_details_show_only_after_acceptance(api, data, salon):
    person, membership, raw = invite(data, salon.tenant)
    assert person not in visible_accounts(api, salon)
    disable = "UPDATE salon.memberships SET status = 'disabled' WHERE id = :id"
    assert run(api, DbRole.TENANT, disable, salon.owner_scope, id=membership) == 1
    assert person not in visible_accounts(api, salon)  # invited, then disabled

    run(api, DbRole.TENANT,
        "UPDATE salon.memberships SET status = 'invited' WHERE id = :id",
        salon.owner_scope, id=membership)
    assert accept(api, raw) == (person, membership)
    assert person in visible_accounts(api, salon)
    run(api, DbRole.TENANT, disable, salon.owner_scope, id=membership)
    assert person in visible_accounts(api, salon)  # once accepted, stays visible


# --- acceptance ---------------------------------------------------------------------------


def test_a_link_activates_exactly_once(api, data, salon):
    person, membership, raw = invite(data, salon.tenant)
    assert accept(api, raw) == (person, membership)
    assert state(data, membership) == ("active", True)
    assert not unused(data, raw)
    assert accept(api, raw) is None


def test_expired_wrong_kind_and_unknown_links_do_nothing(api, data, salon):
    _, membership, expired = invite(data, salon.tenant, expires="-1 second")
    assert accept(api, expired) is None
    assert state(data, membership) == ("invited", False)
    reset = new_token()
    data.token(data.user(), token_hash=hash_token(reset), expires="1 hour")
    assert accept(api, reset) is None
    assert unused(data, reset)
    assert accept(api, new_token()) is None


def test_a_replaced_link_is_dead(api, data, salon):
    person, membership, old = invite(data, salon.tenant)
    with api.transaction(DbRole.AUTH) as session:
        issue_token(session, user_id=person, kind="invitation", membership_id=membership)
    assert accept(api, old) is None
    assert state(data, membership) == ("invited", False)


@pytest.mark.parametrize("status", ["disabled", "active"])
def test_only_an_invited_membership_is_activated_and_the_link_is_kept(api, data, salon, status):
    _, membership, raw = invite(data, salon.tenant, status=status)
    before = state(data, membership)
    assert accept(api, raw) is None
    assert unused(data, raw)
    assert state(data, membership) == before


@pytest.mark.parametrize("status", ["disabled", "anonymised"])
def test_a_disabled_or_anonymised_account_cannot_accept(api, data, su, salon, status):
    person, membership, raw = invite(data, salon.tenant)
    su.execute(
        "UPDATE identity.users SET status = %(status)s,"
        " email = CASE WHEN %(status)s = 'anonymised' THEN NULL ELSE email END,"
        " phone = '', anonymised_at = CASE WHEN %(status)s = 'anonymised' THEN now() END"
        " WHERE id = %(id)s",
        {"status": status, "id": person},
    )
    assert accept(api, raw) is None
    assert unused(data, raw)
    assert state(data, membership) == ("invited", False)


def test_two_parallel_accepts_give_one_success(api, data, salon):
    person, membership, raw = invite(data, salon.tenant)
    with ThreadPoolExecutor(1) as other:
        with api.transaction(DbRole.AUTH) as session:
            assert accept_invitation(session, token_hash=hash_token(raw)) == (person, membership)
            second = other.submit(accept, api, raw)
            with pytest.raises(StillWaiting):
                second.result(timeout=0.5)  # waits for the token row
        assert second.result(timeout=5) is None


def test_active_at_another_business_keeps_the_link(api, data, salon):
    person, membership, raw = invite(data, salon.tenant)
    elsewhere = data.membership(user=person)
    with pytest.raises(DBAPIError) as caught:
        accept(api, raw)
    assert isinstance(caught.value.orig, ExclusionViolation)
    assert unused(data, raw)
    assert state(data, membership) == ("invited", False)
    data.connection.execute(
        "UPDATE salon.memberships SET status = 'disabled' WHERE id = %s", (elsewhere,)
    )
    assert accept(api, raw) == (person, membership)


CALL = "SELECT * FROM salon.accept_invitation(sha256('x'))"


@pytest.mark.parametrize(
    "role",
    [DbRole.PUBLIC, DbRole.TENANT, DbRole.STYLIST, DbRole.CUSTOMER, DbRole.RATELIMIT],
)
def test_only_the_sign_in_role_runs_the_function(api, role):
    refused(api, role, CALL)


def test_the_platform_role_and_the_worker_cannot_run_the_function(admin, worker):
    refused(admin, DbRole.PLATFORM, CALL)
    refused(worker, None, CALL)


# --- owner onboarding ---------------------------------------------------------------------

ADD_OWNER = (
    "INSERT INTO salon.memberships (id, tenant_id, user_id, role, status, invited_email)"
    " VALUES (:id, :tenant, :user, :member_role, :status, 'typed@example.test')"
)


def test_the_platform_role_creates_and_withdraws_owner_invitations(admin, data):
    tenant, user, membership = data.tenant(), data.user(status="invited"), uuid4()
    assert run(admin, DbRole.PLATFORM, ADD_OWNER, id=membership, tenant=tenant, user=user,
               member_role="owner", status="invited") == 1
    change = "UPDATE salon.memberships SET status = :status WHERE id = :id"
    for status in ("disabled", "invited"):
        assert run(admin, DbRole.PLATFORM, change, status=status, id=membership) == 1
    refused(admin, DbRole.PLATFORM, change, status="active", id=membership)
    refused(admin, DbRole.PLATFORM,
            "UPDATE salon.memberships SET role = 'stylist' WHERE id = :id", id=membership)
    refused(admin, DbRole.PLATFORM, "DELETE FROM salon.memberships WHERE id = :id",
            id=membership)


@pytest.mark.parametrize(
    "role, status",
    [("stylist", "invited"), ("owner", "active"), ("owner", "disabled"), ("stylist", "active")],
)
def test_the_platform_role_creates_nothing_else(admin, data, role, status):
    refused(admin, DbRole.PLATFORM, ADD_OWNER, id=uuid4(), tenant=data.tenant(),
            user=data.user(), member_role=role, status=status)


def test_the_platform_role_cannot_create_an_accepted_owner(admin, data):
    refused(admin, DbRole.PLATFORM,
            "INSERT INTO salon.memberships (tenant_id, user_id, role, status, accepted_at)"
            " VALUES (:tenant, :user, 'owner', 'invited', now())",
            tenant=data.tenant(), user=data.user())


def test_an_accepted_owner_and_every_stylist_are_out_of_its_reach(admin, data, salon):
    disable = "UPDATE salon.memberships SET status = 'disabled' WHERE id = :id"
    _, invited_stylist, _ = invite(data, salon.tenant)
    for membership in (salon.owner_membership, salon.stylist_membership, invited_stylist):
        assert run(admin, DbRole.PLATFORM, disable, id=membership) == 0
    assert state(data, salon.owner_membership) == ("active", True)


def test_one_owner_per_business_still_holds(admin, data):
    tenant = data.tenant()
    run(admin, DbRole.PLATFORM, ADD_OWNER, id=uuid4(), tenant=tenant, user=data.user(),
        member_role="owner", status="invited")
    refused(admin, DbRole.PLATFORM, ADD_OWNER, error=UniqueViolation, id=uuid4(),
            tenant=tenant, user=data.user(), member_role="owner", status="invited")


def test_a_super_admin_is_still_refused(api, admin, data, su, salon):
    boss = data.user()
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (boss,))
    refused(admin, DbRole.PLATFORM, ADD_OWNER, error=RestrictViolation, id=uuid4(),
            tenant=data.tenant(), user=boss, member_role="owner", status="invited")
    refused(api, DbRole.TENANT, ADD_OWNER, salon.owner_scope, error=RestrictViolation,
            id=uuid4(), tenant=salon.tenant, user=boss, member_role="stylist", status="invited")
    with pytest.raises(DBAPIError), api.transaction(DbRole.AUTH) as session:
        issue_token(session, user_id=boss, kind="password_reset")


# --- deactivating a stylist ---------------------------------------------------------------

DEACTIVATE = "UPDATE salon.stylists SET active = false WHERE id = :id"


def signs_in(api, user, role=Role.STYLIST):
    with api.transaction(DbRole.AUTH) as session:
        return find_active_membership(session, user, role)


def test_deactivation_disables_that_membership_only(api, data, salon):
    other = make_salon(data)
    assert run(api, DbRole.TENANT, DEACTIVATE, salon.owner_scope, id=salon.stylist) == 1
    assert state(data, salon.stylist_membership) == ("disabled", True)
    assert signs_in(api, salon.stylist_user) is None
    assert signs_in(api, salon.colleague_user) is not None
    assert signs_in(api, salon.owner, Role.TENANT_ADMIN) is not None
    assert state(data, other.stylist_membership) == ("active", True)
    assert run(api, DbRole.TENANT, DEACTIVATE, salon.owner_scope, id=other.stylist) == 0
    assert state(data, other.stylist_membership) == ("active", True)


def test_reactivating_the_record_does_not_restore_access(api, data, salon):
    run(api, DbRole.TENANT, DEACTIVATE, salon.owner_scope, id=salon.stylist)
    run(api, DbRole.TENANT, "UPDATE salon.stylists SET active = true WHERE id = :id",
        salon.owner_scope, id=salon.stylist)
    assert state(data, salon.stylist_membership) == ("disabled", True)
    refused(api, DbRole.TENANT,
            "UPDATE salon.memberships SET status = 'active' WHERE id = :id",
            salon.owner_scope, id=salon.stylist_membership)


def test_an_owner_who_is_also_a_stylist_keeps_owner_access(api, data, salon):
    membership = data.membership(salon.tenant, user=salon.owner, role="stylist")
    stylist = data.stylist(salon.tenant, membership)
    run(api, DbRole.TENANT, DEACTIVATE, salon.owner_scope, id=stylist)
    assert signs_in(api, salon.owner) is None
    assert signs_in(api, salon.owner, Role.TENANT_ADMIN) is not None


# --- the two journeys, under the real roles -----------------------------------------------


def deliver(worker) -> str:
    """What the email worker does with the next due row. Returns the raw token."""
    raw = new_token()
    with worker.transaction() as session:
        email = claim_due_email(
            session,
            token_hash=hash_token(raw),
            lifetimes={"invitation": timedelta(hours=72),
                       "password_reset": timedelta(minutes=30)},
            lease=timedelta(minutes=5),
        )
    assert email.recipient and not email.token_used
    assert (email.salon_name is None) == (email.tenant_id is None)
    with worker.transaction() as session:
        record_email_result(session, email_id=email.email_id, outcome="sent")
    return raw


def set_password(session, user) -> None:
    """The rest of accept and reset, all as `salon_auth`."""
    session.execute(
        text(
            "INSERT INTO identity.credentials (user_id, password_hash) VALUES (:id, :hash)"
            " ON CONFLICT (user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash"
        ),
        {"id": user, "hash": hash_password("a long enough password")},
    )
    session.execute(
        text(
            "UPDATE identity.users SET status = 'active',"
            " email_verified_at = coalesce(email_verified_at, now()) WHERE id = :id"
        ),
        {"id": user},
    )
    session.execute(
        text(
            "UPDATE identity.sessions SET revoked_at = clock_timestamp()"
            " WHERE user_id = :id AND revoked_at IS NULL"
        ),
        {"id": user},
    )
    record_event(session, action="password.set", entity_type="user", entity_id=user,
                 actor_user_id=user)


@pytest.fixture
def empty_outbox(su):
    su.execute("DELETE FROM messaging.email_outbox")


def test_owner_onboarding_from_creation_to_acceptance(api, admin, worker, data, empty_outbox):
    tenant, user, membership = uuid4(), uuid4(), uuid4()
    with admin.transaction(DbRole.PLATFORM) as session:
        session.execute(
            text("INSERT INTO salon.tenants (id, name) VALUES (:id, 'New Salon')"),
            {"id": tenant},
        )
        switch_role(session, DbRole.AUTH)
        session.execute(
            text(
                "INSERT INTO identity.users (id, email, name, status)"
                " VALUES (:id, :email, 'New Owner', 'invited')"
            ),
            {"id": user, "email": f"{user.hex}@example.test"},
        )
        switch_role(session, DbRole.PLATFORM)
        session.execute(text(ADD_OWNER), {"id": membership, "tenant": tenant, "user": user,
                                          "member_role": "owner", "status": "invited"})
        switch_role(session, DbRole.AUTH)
        token = issue_token(session, user_id=user, kind="invitation", membership_id=membership)
        enqueue_email(session, kind="invitation", event_id=token, user_id=user,
                      tenant_id=tenant, token_id=token)
    raw = deliver(worker)
    with api.transaction(DbRole.AUTH) as session:
        assert accept_invitation(session, token_hash=hash_token(raw)) == (user, membership)
        set_password(session, user)
    assert state(data, membership) == ("active", True)
    assert signs_in(api, user, Role.TENANT_ADMIN).tenant_id == tenant


def test_password_reset_from_request_to_use(api, worker, data, empty_outbox):
    user = data.user()
    old_session = data.session(user)
    with api.transaction(DbRole.AUTH) as session:
        token = issue_token(session, user_id=user, kind="password_reset")
        enqueue_email(session, kind="password_reset", event_id=token, user_id=user,
                      token_id=token)
    raw = deliver(worker)
    with api.transaction(DbRole.AUTH) as session:
        used = consume_token(session, token_hash=hash_token(raw), kind="password_reset")
        assert (used.user_id, used.membership_id) == (user, None)
        set_password(session, user)
    assert data.scalar(
        "SELECT revoked_at IS NOT NULL FROM identity.sessions WHERE id = %s", (old_session,)
    )


# --- existing rows ------------------------------------------------------------------------


def test_the_upgrade_marks_active_memberships_as_accepted(empty_db):
    empty_db.upgrade("0004")
    with empty_db.superuser() as connection:
        tenant = connection.execute(
            "INSERT INTO salon.tenants (name) VALUES ('Old') RETURNING id"
        ).fetchone()[0]
        for status in ("active", "invited", "disabled"):
            user = uuid4()
            connection.execute(
                "INSERT INTO identity.users (id, email, name, status)"
                " VALUES (%s, %s, 'Old', 'active')",
                (user, f"{user.hex}@example.test"),
            )
            connection.execute(
                "INSERT INTO salon.memberships (tenant_id, user_id, role, status)"
                " VALUES (%s, %s, 'stylist', %s)",
                (tenant, user, status),
            )
    empty_db.upgrade("0005")
    with empty_db.superuser() as connection:
        rows = dict(
            connection.execute(
                "SELECT status, accepted_at IS NOT NULL FROM salon.memberships"
            ).fetchall()
        )
    assert rows == {"active": True, "invited": False, "disabled": False}
