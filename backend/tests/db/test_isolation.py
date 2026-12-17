"""Isolation cases that apply to the tables of migration 0002: IS-2, IS-3, IS-6, IS-10."""

from uuid import uuid4

import pytest
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.audit import record_event
from app.db.models import EmailKind
from app.db.outbox import enqueue_email
from app.db.roles import DbRole
from app.db.session import Scope

from .booking_data import standalone_appointment

SNAPSHOT = {
    "starts_at": "2027-01-05T10:00:00+05:30",
    "ends_at": "2027-01-05T10:30:00+05:30",
    "services": ["Haircut"],
    "total": "300.00",
}


def refused(database, role, statement: str, scope: Scope = Scope(), **parameters) -> None:
    """The statement fails for lack of a grant or by a row security check."""
    with pytest.raises(DBAPIError) as caught:
        with database.transaction(role, scope) as session:
            session.execute(text(statement), parameters)
    assert isinstance(caught.value.orig, InsufficientPrivilege), caught.value.orig


def refused_call(database, role, scope, call) -> None:
    with pytest.raises(DBAPIError) as caught:
        with database.transaction(role, scope) as session:
            call(session)
    assert isinstance(caught.value.orig, InsufficientPrivilege), caught.value.orig


def rows(database, role, statement: str, scope: Scope = Scope(), **parameters) -> int:
    with database.transaction(role, scope) as session:
        return session.execute(text(statement), parameters).rowcount


SELF_ONLY_ROLES = [DbRole.CUSTOMER, DbRole.TENANT, DbRole.STYLIST]


@pytest.mark.parametrize("role", SELF_ONLY_ROLES)
def test_a_user_sees_only_their_own_account(api, data, role):
    mine, other = data.user(), data.user()
    with api.transaction(role, Scope(user_id=mine, tenant_id=uuid4())) as session:
        assert session.execute(text("SELECT id FROM identity.users")).scalars().all() == [mine]
    assert rows(api, role, "SELECT 1 FROM identity.users WHERE id = :id",
                Scope(user_id=mine), id=other) == 0


@pytest.mark.parametrize("role", SELF_ONLY_ROLES)
def test_without_context_no_account_is_visible(api, data, role):
    user = data.user()
    with api.transaction(role, Scope(user_id=user)) as session:
        session.execute(text("SELECT 1"))  # an earlier transaction on the pool had a context
    assert rows(api, role, "SELECT 1 FROM identity.users") == 0
    with api.transaction(role) as session:
        session.execute(text("SELECT set_config('app.user_id', '', true)"))
        assert session.execute(text("SELECT count(*) FROM identity.users")).scalar_one() == 0


def test_a_customer_changes_only_their_own_name_and_phone(api, data):
    mine, other = data.user(), data.user()
    scope = Scope(user_id=mine)
    assert rows(api, DbRole.CUSTOMER, "UPDATE identity.users SET name = 'New', phone = '1'",
                scope) == 1
    assert rows(api, DbRole.CUSTOMER, "UPDATE identity.users SET name = 'X' WHERE id = :id",
                scope, id=other) == 0
    for column in ("status = 'disabled'", "email = 'x@example.test'"):
        refused(api, DbRole.CUSTOMER, f"UPDATE identity.users SET {column}", scope)
    refused(api, DbRole.CUSTOMER, "DELETE FROM identity.users", scope)
    assert data.scalar("SELECT name FROM identity.users WHERE id = %s", (other,)) == "Test Person"


@pytest.mark.parametrize(
    "role", [role for role in DbRole if role not in (DbRole.AUTH, DbRole.PLATFORM)]
)
@pytest.mark.parametrize(
    "table", ["identity.credentials", "identity.sessions", "identity.one_time_tokens"]
)
def test_only_the_sign_in_role_reads_secrets(api, role, table):
    refused(api, role, f"SELECT 1 FROM {table}")


@pytest.mark.parametrize(
    "role",
    [DbRole.PUBLIC, DbRole.AUTH, DbRole.TENANT, DbRole.STYLIST, DbRole.CUSTOMER,
     DbRole.RATELIMIT],
)
@pytest.mark.parametrize("table", ["identity.mfa_factors", "identity.platform_admins"])
def test_the_public_facing_login_never_reads_mfa_or_admin_rows(api, role, table):
    refused(api, role, f"SELECT 1 FROM {table}")


def test_the_sign_in_role_cannot_create_or_convert_an_admin_session(api, data):
    user = data.user()
    refused(
        api,
        DbRole.AUTH,
        "INSERT INTO identity.sessions"
        " (token_hash, user_id, role, audience, mfa_verified, expires_at)"
        " VALUES (sha256('a'::bytea), :user, 'SUPER_ADMIN', 'admin', true,"
        " now() + interval '1 hour')",
        user=user,
    )
    data.session(user)
    for change in ("audience = 'admin'", "role = 'SUPER_ADMIN'", "mfa_verified = true",
                   "expires_at = now() + interval '1 year'"):
        refused(api, DbRole.AUTH, f"UPDATE identity.sessions SET {change}")


def test_the_platform_role_creates_and_changes_admin_sessions_only(admin, data):
    user = data.user()
    app_session = data.session(user)
    admin_session = data.session(user, audience="admin")
    refused(
        admin,
        DbRole.PLATFORM,
        "INSERT INTO identity.sessions (token_hash, user_id, role, audience, expires_at)"
        " VALUES (sha256(gen_random_uuid()::text::bytea), :user, 'CUSTOMER', 'app',"
        " now() + interval '1 hour')",
        user=user,
    )
    revoke = "UPDATE identity.sessions SET revoked_at = clock_timestamp() WHERE id = :id"
    assert rows(admin, DbRole.PLATFORM, revoke, id=admin_session) == 1
    assert rows(admin, DbRole.PLATFORM, revoke, id=app_session) == 0


def test_a_tenant_writes_audit_events_only_for_itself(api, admin, data):
    tenant_a, tenant_b, owner = data.tenant(), data.tenant(), data.user()
    scope = Scope(user_id=owner, tenant_id=tenant_a)
    entity = uuid4()

    def write(session, tenant=tenant_a, actor=owner):
        record_event(
            session, action="closure.added", entity_type="closure", entity_id=entity,
            tenant_id=tenant, actor_user_id=actor, actor_role="TENANT_ADMIN",
        )

    with api.transaction(DbRole.TENANT, scope) as session:
        write(session)
    for wrong in (dict(tenant=tenant_b), dict(tenant=None), dict(actor=uuid4())):
        refused_call(api, DbRole.TENANT, scope, lambda s, wrong=wrong: write(s, **wrong))
    refused_call(api, DbRole.TENANT, Scope(), write)  # no context
    refused(api, DbRole.TENANT, "SELECT 1 FROM audit.events", scope)
    with admin.transaction(DbRole.PLATFORM) as session:
        found = session.execute(
            text("SELECT tenant_id FROM audit.events WHERE entity_id = :id"), {"id": entity}
        ).scalars().all()
    assert found == [tenant_a]


def test_a_customer_cannot_write_an_audit_event_as_someone_else(api, data):
    customer = data.user()
    scope = Scope(user_id=customer, tenant_id=data.tenant())

    def write(session, **changes):
        values = dict(
            action="booking.cancelled", entity_type="appointment", entity_id=uuid4(),
            tenant_id=scope.tenant_id, actor_user_id=customer, actor_role="CUSTOMER",
        )
        record_event(session, **{**values, **changes})

    with api.transaction(DbRole.CUSTOMER, scope) as session:
        write(session)
        write(session, tenant_id=None)
    for wrong in (dict(actor_user_id=uuid4()), dict(actor_role="SUPER_ADMIN"),
                  dict(tenant_id=uuid4())):
        refused_call(api, DbRole.CUSTOMER, scope, lambda s, wrong=wrong: write(s, **wrong))


def test_a_customer_queues_mail_only_for_themself_in_the_context_tenant(api, data):
    customer, other, tenant = data.user(), data.user(), data.tenant()
    scope = Scope(user_id=customer, tenant_id=tenant)

    def mail(**changes):
        values = dict(
            kind=EmailKind.BOOKING_CONFIRMED, event_id=uuid4(), user_id=customer,
            tenant_id=tenant, appointment_id=standalone_appointment(data, tenant, customer),
            snapshot=SNAPSHOT,
        )
        return lambda session: enqueue_email(session, **{**values, **changes})

    with api.transaction(DbRole.CUSTOMER, scope) as session:
        mail()(session)
    refused_call(api, DbRole.CUSTOMER, scope, mail(user_id=other))
    refused_call(api, DbRole.CUSTOMER, scope, mail(tenant_id=uuid4()))
    refused_call(api, DbRole.CUSTOMER, Scope(), mail())
    refused_call(
        api, DbRole.CUSTOMER, scope,
        mail(kind=EmailKind.ACCOUNT_EXISTS, appointment_id=None, snapshot={}),
    )
    refused(api, DbRole.CUSTOMER, "SELECT 1 FROM messaging.email_outbox", scope)
    refused(api, DbRole.TENANT, "SELECT 1 FROM messaging.email_outbox", scope)


def test_a_tenant_cannot_queue_mail_for_another_tenant(api, data):
    customer, tenant = data.user(), data.tenant()
    scope = Scope(user_id=data.user(), tenant_id=tenant)
    appointment = standalone_appointment(data, tenant, customer)

    def mail(tenant_id):
        return lambda session: enqueue_email(
            session, kind=EmailKind.BOOKING_CANCELLED, event_id=uuid4(), user_id=customer,
            tenant_id=tenant_id, appointment_id=appointment, snapshot=SNAPSHOT,
        )

    with api.transaction(DbRole.TENANT, scope) as session:
        mail(tenant)(session)
    refused_call(api, DbRole.TENANT, scope, mail(uuid4()))


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.STYLIST, DbRole.RATELIMIT])
def test_roles_without_a_write_path_cannot_queue_mail(api, data, role):
    user = data.user()
    refused_call(
        api, role, Scope(user_id=user, tenant_id=uuid4()),
        lambda s: enqueue_email(
            s, kind=EmailKind.ACCOUNT_EXISTS, event_id=uuid4(), user_id=user
        ),
    )


def test_account_and_invitation_mail_paths(api, admin, data):
    user = data.user()

    def mail(kind, **values):
        return lambda s: enqueue_email(s, kind=kind, event_id=uuid4(), user_id=user, **values)

    with api.transaction(DbRole.AUTH) as session:
        mail(EmailKind.ACCOUNT_EXISTS)(session)
    refused_call(
        api, DbRole.AUTH, Scope(),
        mail(EmailKind.BOOKING_CANCELLED, tenant_id=uuid4(), appointment_id=uuid4(),
             snapshot=SNAPSHOT),
    )
    with admin.transaction(DbRole.PLATFORM) as session:
        mail(EmailKind.INVITATION, token_id=data.token(user, kind="invitation"))(session)
    refused_call(admin, DbRole.PLATFORM, Scope(), mail(EmailKind.ACCOUNT_EXISTS))


def test_a_stylist_writes_audit_events_only_as_themself_in_their_tenant(api, data):
    scope = Scope(user_id=data.user(), tenant_id=data.tenant(), stylist_id=uuid4())

    def write(tenant_id):
        return lambda s: record_event(
            s, action="hours.changed", entity_type="stylist", entity_id=scope.stylist_id,
            tenant_id=tenant_id, actor_user_id=scope.user_id, actor_role="STYLIST",
        )

    with api.transaction(DbRole.STYLIST, scope) as session:
        write(scope.tenant_id)(session)
    refused_call(api, DbRole.STYLIST, scope, write(uuid4()))
