"""The email outbox (G13 to G15, M1, M2, M3, M7) and the worker's and cleanup rights."""

from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation, InsufficientPrivilege
from psycopg.types.json import Jsonb
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.security import hash_token, new_token
from app.db.models import EmailKind, EmailOutbox, EmailStatus, OneTimeToken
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


@pytest.fixture(autouse=True)
def empty_outbox(su):
    su.execute("DELETE FROM messaging.email_outbox")


def queue(
    api, data, user, tenant, *, event_id=None, kind=EmailKind.BOOKING_CONFIRMED, snapshot=None
):
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=user, tenant_id=tenant)) as session:
        enqueue_email(
            session, kind=kind, event_id=event_id or uuid4(), user_id=user, tenant_id=tenant,
            appointment_id=standalone_appointment(data, tenant, user),
            snapshot=SNAPSHOT if snapshot is None else snapshot,
        )


def count(data) -> int:
    return data.scalar("SELECT count(*) FROM messaging.email_outbox")


def test_one_row_per_event_and_none_after_a_rollback(api, data):
    user, tenant, event = data.user(), data.tenant(), uuid4()
    queue(api, data, user, tenant, event_id=event)
    queue(api, data, user, tenant, event_id=event)  # a replay
    assert count(data) == 1
    queue(api, data, user, tenant, event_id=event, kind=EmailKind.BOOKING_CANCELLED)
    queue(api, data, user, tenant)
    assert count(data) == 3
    with pytest.raises(RuntimeError):
        with api.transaction(DbRole.CUSTOMER, Scope(user_id=user, tenant_id=tenant)) as session:
            enqueue_email(
                session, kind=EmailKind.BOOKING_CONFIRMED, event_id=uuid4(), user_id=user,
                tenant_id=tenant, appointment_id=standalone_appointment(data, tenant, user),
                snapshot=SNAPSHOT,
            )
            raise RuntimeError
    assert count(data) == 3


@pytest.mark.parametrize(
    "snapshot",
    [
        {},
        {key: value for key, value in SNAPSHOT.items() if key != "total"},
        {**SNAPSHOT, "email": "person@example.test"},
        {**SNAPSHOT, "stylist_name": "Someone"},
    ],
)
def test_booking_rows_hold_exactly_the_agreed_non_personal_values(api, data, snapshot):
    with pytest.raises(DBAPIError) as caught:
        queue(api, data, data.user(), data.tenant(), snapshot=snapshot)
    assert isinstance(caught.value.orig, CheckViolation)


def test_a_reschedule_can_state_the_old_time(api, data):
    queue(
        api, data, data.user(), data.tenant(), kind=EmailKind.BOOKING_RESCHEDULED,
        snapshot={**SNAPSHOT, "previous_starts_at": "2027-01-04T09:00:00+05:30"},
    )
    assert count(data) == 1


@pytest.mark.parametrize(
    "columns, values",
    [
        ("kind", "'newsletter'"),
        ("kind", "'password_reset'"),  # a link email without a token
        ("kind", "'booking_cancelled'"),  # no appointment
        ("kind, appointment_id, snapshot", "'booking_cancelled', gen_random_uuid(), %(s)s"),
        ("kind, appointment_id", "'account_exists', gen_random_uuid()"),
        ("kind, snapshot", "'account_exists', %(s)s"),
        ("kind, status", "'account_exists', 'cancelled'"),
        ("kind, status", "'account_exists', 'sent'"),  # sent without a time
        ("kind, attempts", "'account_exists', 6"),
        ("kind, appointment_id", "'salon_rejected', gen_random_uuid()"),  # 0018: no appointment
        ("kind, snapshot", "'salon_rejected', %(s)s"),  # and an empty snapshot
        ("kind, appointment_id", "'salon_approved', gen_random_uuid()"),  # 0019, the same
        ("kind, snapshot", "'salon_approved', %(s)s"),
    ],
)
def test_inconsistent_rows_are_refused(su, data, columns, values):
    with pytest.raises(CheckViolation):
        su.execute(
            f"INSERT INTO messaging.email_outbox (user_id, event_id, {columns})"
            f" VALUES (%(user)s, gen_random_uuid(), {values})",
            {"user": data.user(), "s": Jsonb(SNAPSHOT)},
        )


def test_the_worker_records_attempts_and_outcome_only(api, worker, data):
    queue(api, data, data.user(), data.tenant())
    with worker.transaction() as session:
        row = session.scalar(select(EmailOutbox).with_for_update(skip_locked=True))
        row.attempts = 5
        row.status = "failed"
    assert data.scalar("SELECT status FROM messaging.email_outbox") == "failed"
    for statement in (
        "UPDATE messaging.email_outbox SET snapshot = '{}'",
        "UPDATE messaging.email_outbox SET user_id = gen_random_uuid()",
        "INSERT INTO messaging.email_outbox (user_id, kind, event_id)"
        " VALUES (gen_random_uuid(), 'account_exists', gen_random_uuid())",
    ):
        with pytest.raises(DBAPIError) as caught, worker.transaction() as session:
            session.execute(text(statement))
        assert isinstance(caught.value.orig, InsufficientPrivilege)
    # 0010: the worker may DELETE, but only a 'sent' row (cleanup_worker.py's purge). This
    # row is 'failed', so the grant exists but row security silently keeps it out of reach --
    # no privilege error, just nothing deleted.
    with worker.transaction() as session:
        result = session.execute(text("DELETE FROM messaging.email_outbox"))
    assert result.rowcount == 0
    assert count(data) == 1


def test_the_worker_may_delete_only_a_sent_row(api, worker, data):
    queue(api, data, data.user(), data.tenant())
    data.connection.execute("UPDATE messaging.email_outbox SET status = 'sent', sent_at = now()")
    with worker.transaction() as session:
        result = session.execute(text("DELETE FROM messaging.email_outbox"))
    assert result.rowcount == 1
    assert count(data) == 0


def test_two_workers_do_not_take_the_same_row(api, worker, data):
    queue(api, data, data.user(), data.tenant())
    take = text("SELECT id FROM messaging.email_outbox FOR UPDATE SKIP LOCKED")
    with worker.transaction() as first:
        assert len(first.execute(take).all()) == 1
        with worker.transaction() as second:
            assert second.execute(take).all() == []


def test_the_worker_reads_only_recipients_of_pending_mail_in_the_context(api, worker, data):
    tenant_a, tenant_b = data.tenant(), data.tenant()
    customer_a, customer_b, bystander = data.user(), data.user(), data.user()
    queue(api, data, customer_a, tenant_a)
    queue(api, data, customer_b, tenant_b)
    recipients = text("SELECT id FROM identity.users")

    def visible(tenant):
        with worker.transaction(scope=Scope(tenant_id=tenant)) as session:
            return session.execute(recipients).scalars().all()

    assert visible(tenant_a) == [customer_a]
    assert visible(tenant_b) == [customer_b]
    assert visible(None) == []
    assert bystander not in visible(tenant_a)
    with worker.transaction() as session:
        session.execute(
            text("UPDATE messaging.email_outbox SET status = 'sent', sent_at = now()")
        )
    assert visible(tenant_a) == []
    with pytest.raises(DBAPIError) as caught, worker.transaction() as session:
        session.execute(text("SELECT phone FROM identity.users"))
    assert isinstance(caught.value.orig, InsufficientPrivilege)


def test_the_worker_sets_the_link_hash_only_while_the_mail_is_pending(api, worker, data):
    user = data.user()
    with api.transaction(DbRole.AUTH) as session:
        token = OneTimeToken(user_id=user, kind="email_verification")
        session.add(token)
        session.flush()
        enqueue_email(
            session, kind=EmailKind.EMAIL_VERIFICATION, event_id=token.id, user_id=user,
            token_id=token.id,
        )
    unrelated = data.token(data.user())  # no pending mail

    set_hash = text(
        "UPDATE identity.one_time_tokens SET token_hash = :hash,"
        " expires_at = clock_timestamp() + interval '24 hours' WHERE id = :id"
    )
    with worker.transaction() as session:
        assert session.execute(
            set_hash, {"hash": hash_token(new_token()), "id": unrelated}
        ).rowcount == 0
        assert session.execute(
            set_hash, {"hash": hash_token(new_token()), "id": token.id}
        ).rowcount == 1
        session.execute(
            text("UPDATE messaging.email_outbox SET status = 'sent', sent_at = now()")
        )
    with worker.transaction() as session:
        assert session.execute(
            set_hash, {"hash": hash_token(new_token()), "id": token.id}
        ).rowcount == 0


def test_cleanup_removes_expired_sessions_and_tokens_only(worker, data):
    user = data.user()
    live_session, old_session = data.session(user), data.session(user, expires="-1 second")
    live_token = data.token(data.user(), token_hash=hash_token("live" + str(uuid4())),
                            expires="1 hour")
    old_token = data.token(data.user(), token_hash=hash_token("old" + str(uuid4())),
                           expires="-1 second")
    with worker.transaction() as session:
        session.execute(text("DELETE FROM identity.sessions"))
        session.execute(text("DELETE FROM identity.one_time_tokens"))
    exists = "SELECT count(*) FROM identity.{} WHERE id = %s"
    assert data.scalar(exists.format("sessions"), (live_session,)) == 1
    assert data.scalar(exists.format("sessions"), (old_session,)) == 0
    assert data.scalar(exists.format("one_time_tokens"), (live_token,)) == 1
    assert data.scalar(exists.format("one_time_tokens"), (old_token,)) == 0


def test_a_skipped_row_is_finished_and_exposes_no_recipient(api, worker, data):
    """M11 superseded message, M12 anonymised recipient: not sent and not retried."""
    tenant = data.tenant()
    queue(api, data, data.user(), tenant)
    with worker.transaction(scope=Scope(tenant_id=tenant)) as session:
        row = session.scalar(select(EmailOutbox).with_for_update(skip_locked=True))
        row.status = EmailStatus.SKIPPED
    assert data.scalar("SELECT status FROM messaging.email_outbox") == "skipped"
    assert data.scalar("SELECT sent_at FROM messaging.email_outbox") is None
    with worker.transaction(scope=Scope(tenant_id=tenant)) as session:
        due = select(EmailOutbox).where(EmailOutbox.status == EmailStatus.PENDING)
        assert session.scalars(due).all() == []
        assert session.execute(text("SELECT id FROM identity.users")).all() == []


def test_the_platform_may_queue_a_rejection_but_no_other_kind_than_an_invitation(
    admin, api, data
):
    """0018: the Super Admin's salon decision may queue `salon_rejected`; nothing else new."""
    user, tenant = data.user(), data.tenant()
    scope = Scope(user_id=data.user(), tenant_id=tenant)
    with admin.transaction(DbRole.PLATFORM, scope) as session:
        enqueue_email(
            session, kind=EmailKind.SALON_REJECTED, event_id=tenant, user_id=user, tenant_id=tenant
        )
    assert count(data) == 1
    with admin.transaction(DbRole.PLATFORM, scope) as session:  # the same event again
        enqueue_email(
            session, kind=EmailKind.SALON_REJECTED, event_id=tenant, user_id=user, tenant_id=tenant
        )
    assert count(data) == 1
    with admin.transaction(DbRole.PLATFORM, scope) as session:  # 0019: and an approval
        enqueue_email(
            session, kind=EmailKind.SALON_APPROVED, event_id=tenant, user_id=user, tenant_id=tenant
        )
    assert count(data) == 2  # a different kind for the same salon is a different event
    for kind in (EmailKind.ACCOUNT_EXISTS, EmailKind.PASSWORD_RESET):
        with pytest.raises(DBAPIError) as caught, admin.transaction(
            DbRole.PLATFORM, scope
        ) as session:
            enqueue_email(session, kind=kind, event_id=uuid4(), user_id=user, tenant_id=tenant)
        assert isinstance(caught.value.orig, InsufficientPrivilege)
