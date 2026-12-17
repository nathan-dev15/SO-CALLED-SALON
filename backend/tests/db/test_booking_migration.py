"""Integrity and RLS of migration 0005's booking tables (S4-DB-01).

The upgrade/downgrade round trip and privilege matrix are covered generically by
`test_migrations.py` (0005 is in its revision list and privilege table). This file covers what
is specific to booking: the two exclusion constraints, the partial/plain uniques, the two
deferred constraint triggers that keep a confirmed appointment and its claim in sync, the
appointment status-transition trigger, and row security across tenants and customers.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation, ExclusionViolation, ForeignKeyViolation, UniqueViolation

from app.db.roles import DbRole
from app.db.session import Scope

from .booking_data import insert_appointment, insert_claim, insert_hold
from .salon_data import make_salon


@pytest.fixture
def salon(data):
    return make_salon(data)


def _slot(hour: int = 10, minutes: int = 30, day: int = 4):
    """A Monday slot in 2027, clear of the fixture's working/stylist hours edge cases."""
    start = datetime(2027, 1, day, hour, 0, tzinfo=timezone.utc)
    return start, start + timedelta(minutes=minutes)


# --- appointments: independent exclusion guard (design 4.1) ------------------------------


def test_overlapping_appointments_for_one_stylist_are_refused(su, data, salon):
    starts, ends = _slot(10)
    customer = data.user()
    insert_appointment(data, salon, customer=customer, starts=starts, ends=ends)
    adjacent = _slot(10, 30)[1], _slot(11)[1]
    insert_appointment(data, salon, customer=customer, starts=adjacent[0], ends=adjacent[1])
    for start, end in ((starts, ends), (starts + timedelta(minutes=15), ends)):
        with pytest.raises(ExclusionViolation):
            insert_appointment(data, salon, customer=customer, starts=start, ends=end)


def test_a_cancelled_appointment_does_not_block_the_slot(data, salon):
    starts, ends = _slot(10)
    customer = data.user()
    insert_appointment(data, salon, customer=customer, starts=starts, ends=ends, status="cancelled")
    assert insert_appointment(data, salon, customer=customer, starts=starts, ends=ends)


def test_another_stylist_may_use_the_same_time(data, salon):
    starts, ends = _slot(10)
    customer = data.user()
    insert_appointment(data, salon, customer=customer, starts=starts, ends=ends, stylist=salon.stylist)
    assert insert_appointment(
        data, salon, customer=customer, starts=starts, ends=ends, stylist=salon.colleague
    )


# --- stylist_claims: the single occupied-time guard (design 4.1) -------------------------


def _hold_claim(data, salon, *, customer, starts, ends, stylist=None):
    """A hold and its own claim: the ordinary shape for a claim with exactly one owner."""
    hold = insert_hold(data, salon, customer=customer, starts=starts, ends=ends, stylist=stylist)
    insert_claim(
        data, salon, stylist=stylist or salon.stylist, starts=starts, ends=ends,
        booking_key=hold, hold_id=hold, expires_at=ends,
    )
    return hold


def test_overlapping_claims_with_different_booking_keys_are_refused(data, salon):
    starts, ends = _slot(10)
    _hold_claim(data, salon, customer=data.user(), starts=starts, ends=ends)
    with pytest.raises(ExclusionViolation):
        _hold_claim(data, salon, customer=data.user(), starts=starts, ends=ends)


def test_adjacent_claims_do_not_conflict(data, salon):
    starts, mid = _slot(10)
    ends = mid + timedelta(minutes=30)
    _hold_claim(data, salon, customer=data.user(), starts=starts, ends=mid)
    assert _hold_claim(data, salon, customer=data.user(), starts=mid, ends=ends)


def test_a_reschedule_hold_may_overlap_the_appointment_it_replaces(data, salon):
    """Reschedule hold: booking_key is the id of the appointment being moved (design 4.1)."""
    starts, ends = _slot(10)
    customer = data.user()
    # insert_appointment creates the appointment's own claim (booking_key = appointment id).
    appointment = insert_appointment(data, salon, customer=customer, starts=starts, ends=ends)
    new_starts, new_ends = _slot(10, 45)
    reschedule_hold = insert_hold(data, salon, customer=customer, starts=new_starts, ends=new_ends)
    # Same booking_key as the appointment it is replacing: overlapping the old slot is fine.
    assert insert_claim(
        data, salon, stylist=salon.stylist, starts=starts, ends=new_ends,
        booking_key=appointment, hold_id=reschedule_hold, expires_at=new_ends,
    )
    # A third, unrelated claim with its own key still conflicts with either of the above.
    with pytest.raises(ExclusionViolation):
        _hold_claim(data, salon, customer=data.user(), starts=starts, ends=ends)


@pytest.mark.parametrize(
    "during_sql",
    [
        "tstzrange(null, '2027-01-04 11:00+00')",  # unbounded start
        "tstzrange('2027-01-04 10:00+00', null)",  # unbounded end
        "tstzrange('2027-01-04 10:00+00', '2027-01-04 10:00+00')",  # empty
        "tstzrange('2027-01-04 10:00+00', '2027-01-04 11:00+00', '(]')",  # wrong bounds
    ],
)
def test_claim_range_must_be_bounded_half_open_and_nonempty(su, salon, during_sql):
    with pytest.raises(CheckViolation):
        su.execute(
            f"INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key)"
            f" VALUES (%s, %s, {during_sql}, %s)",
            (salon.tenant, salon.stylist, uuid4()),
        )


def test_claim_needs_exactly_one_owner(su, salon):
    starts, ends = _slot(10)
    with pytest.raises(CheckViolation):
        su.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s)",
            (salon.tenant, salon.stylist, starts, ends, uuid4()),
        )
    with pytest.raises(CheckViolation):
        su.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, hold_id, appointment_id)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s, %s)",
            (salon.tenant, salon.stylist, starts, ends, uuid4(), uuid4(), uuid4()),
        )


def test_claim_expiry_matches_hold_ownership(data, salon):
    starts, ends = _slot(10)
    customer = data.user()
    hold = insert_hold(data, salon, customer=customer, starts=starts, ends=ends)
    with pytest.raises(CheckViolation):
        insert_claim(
            data, salon, stylist=salon.stylist, starts=starts, ends=ends, booking_key=hold,
            hold_id=hold, expires_at=None,
        )
    # status="completed" so insert_appointment does not also create this appointment's own
    # claim (which would otherwise collide on the appointment_id uniqueness below).
    appointment = insert_appointment(
        data, salon, customer=customer, starts=starts, ends=ends, status="completed"
    )
    with pytest.raises(CheckViolation):
        insert_claim(
            data, salon, stylist=salon.stylist, starts=starts, ends=ends,
            booking_key=appointment, appointment_id=appointment, expires_at=ends,
        )


def test_only_one_live_hold_owned_claim_per_booking_key(data, salon):
    starts, ends = _slot(10)
    customer = data.user()
    hold = insert_hold(data, salon, customer=customer, starts=starts, ends=ends)
    insert_claim(data, salon, stylist=salon.stylist, starts=starts, ends=ends, booking_key=hold,
                  hold_id=hold, expires_at=ends)
    other_starts, other_ends = _slot(14)
    with pytest.raises(UniqueViolation):
        insert_claim(
            data, salon, stylist=salon.colleague, starts=other_starts, ends=other_ends,
            booking_key=hold, hold_id=hold, expires_at=other_ends,
        )


def test_only_one_claim_per_appointment(data, salon):
    starts, ends = _slot(10)
    customer = data.user()
    # insert_appointment already creates this appointment's own claim.
    appointment = insert_appointment(data, salon, customer=customer, starts=starts, ends=ends)
    other_starts, other_ends = _slot(14)
    with pytest.raises(UniqueViolation):
        insert_claim(
            data, salon, stylist=salon.colleague, starts=other_starts, ends=other_ends,
            booking_key=appointment, appointment_id=appointment,
        )


# --- holds: idempotency keys and one active hold per customer ----------------------------


def test_one_active_hold_per_customer(data, salon):
    customer = data.user()
    starts, ends = _slot(10)
    insert_hold(data, salon, customer=customer, starts=starts, ends=ends)
    other_starts, other_ends = _slot(14)
    with pytest.raises(UniqueViolation):
        insert_hold(data, salon, customer=customer, starts=other_starts, ends=other_ends)
    # A different customer, or a non-active status for the same one, is unaffected.
    assert insert_hold(data, salon, customer=data.user(), starts=other_starts, ends=other_ends)
    assert insert_hold(
        data, salon, customer=customer, starts=other_starts, ends=other_ends, status="released"
    )


def test_request_id_is_unique_per_customer_not_globally(data, salon):
    request_id = uuid4()
    customer_a, customer_b = data.user(), data.user()
    starts, ends = _slot(10)
    insert_hold(data, salon, customer=customer_a, starts=starts, ends=ends, request_id=request_id,
                status="released")
    other_starts, other_ends = _slot(14)
    with pytest.raises(UniqueViolation):
        insert_hold(
            data, salon, customer=customer_a, starts=other_starts, ends=other_ends,
            request_id=request_id, status="released",
        )
    assert insert_hold(
        data, salon, customer=customer_b, starts=other_starts, ends=other_ends,
        request_id=request_id,
    )


# --- appointments: status transition trigger (design 4.5) --------------------------------


@pytest.mark.parametrize("final", ["completed", "cancelled", "no_show"])
def test_confirmed_appointment_may_move_to_a_terminal_status(su, data, salon, final):
    starts, ends = _slot(10)
    appointment = insert_appointment(data, salon, customer=data.user(), starts=starts, ends=ends)
    extra = ", cancelled_at = clock_timestamp()" if final == "cancelled" else ""
    su.execute(f"UPDATE booking.appointments SET status = %s{extra} WHERE id = %s",
               (final, appointment))


@pytest.mark.parametrize("final", ["cancelled", "no_show", "confirmed"])
def test_a_terminal_appointment_cannot_change_status_again(su, data, salon, final):
    starts, ends = _slot(10)
    appointment = insert_appointment(data, salon, customer=data.user(), starts=starts, ends=ends)
    su.execute("UPDATE booking.appointments SET status = 'completed' WHERE id = %s", (appointment,))
    with pytest.raises(CheckViolation):
        su.execute(
            "UPDATE booking.appointments SET status = %s WHERE id = %s", (final, appointment)
        )


# --- deferred constraint triggers: a confirmed appointment keeps its claim (design 4.1) --


def test_a_confirmed_appointment_without_a_matching_claim_fails_at_commit(db, data, salon):
    starts, ends = _slot(10)
    with db.superuser() as connection:
        connection.autocommit = False
        connection.execute(
            "INSERT INTO booking.appointments"
            " (tenant_id, customer_id, branch_id, stylist_id, starts_at, ends_at, total)"
            " VALUES (%s, %s, %s, %s, %s, %s, 100)",
            (salon.tenant, data.user(), salon.branch, salon.stylist, starts, ends),
        )
        with pytest.raises(ForeignKeyViolation):
            connection.commit()


def test_a_confirmed_appointment_with_its_matching_claim_commits(db, data, salon):
    starts, ends = _slot(10)
    with db.superuser() as connection:
        connection.autocommit = False
        appointment = connection.execute(
            "INSERT INTO booking.appointments"
            " (tenant_id, customer_id, branch_id, stylist_id, starts_at, ends_at, total)"
            " VALUES (%s, %s, %s, %s, %s, %s, 100) RETURNING id",
            (salon.tenant, data.user(), salon.branch, salon.stylist, starts, ends),
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, appointment_id)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, salon.stylist, starts, ends, appointment, appointment),
        )
        connection.commit()  # must not raise


def test_removing_the_claim_of_a_confirmed_appointment_fails_at_commit(data, salon, db):
    starts, ends = _slot(10)
    # insert_appointment already creates this appointment's own matching claim.
    appointment = insert_appointment(data, salon, customer=data.user(), starts=starts, ends=ends)
    claim = data.scalar(
        "SELECT id FROM booking.stylist_claims WHERE appointment_id = %s", (appointment,)
    )
    with db.superuser() as connection:
        connection.autocommit = False
        connection.execute("DELETE FROM booking.stylist_claims WHERE id = %s", (claim,))
        with pytest.raises(ForeignKeyViolation):
            connection.commit()


def test_removing_the_claim_of_a_cancelled_appointment_is_fine(su, data, salon):
    starts, ends = _slot(10)
    appointment = insert_appointment(data, salon, customer=data.user(), starts=starts, ends=ends)
    claim = data.scalar(
        "SELECT id FROM booking.stylist_claims WHERE appointment_id = %s", (appointment,)
    )
    su.execute("UPDATE booking.appointments SET status = 'cancelled', cancelled_at = clock_timestamp()"
               " WHERE id = %s", (appointment,))
    su.execute("DELETE FROM booking.stylist_claims WHERE id = %s", (claim,))  # must not raise


def test_releasing_a_hold_and_deleting_its_claim_is_unaffected_by_appointment_sync(su, data, salon):
    starts, ends = _slot(10)
    hold = insert_hold(data, salon, customer=data.user(), starts=starts, ends=ends)
    claim = insert_claim(data, salon, stylist=salon.stylist, starts=starts, ends=ends,
                          booking_key=hold, hold_id=hold, expires_at=ends)
    su.execute("UPDATE booking.holds SET status = 'released' WHERE id = %s", (hold,))
    su.execute("DELETE FROM booking.stylist_claims WHERE id = %s", (claim,))  # must not raise


# --- row security: tenant isolation and customer scoping ---------------------------------


def test_customer_sees_and_writes_only_their_own_holds(api, data, salon):
    mine, other_customer = data.user(), data.user()
    starts, ends = _slot(10)
    mine_hold = insert_hold(data, salon, customer=mine, starts=starts, ends=ends)
    other_starts, other_ends = _slot(14)
    insert_hold(data, salon, customer=other_customer, starts=other_starts, ends=other_ends)

    scope = Scope(user_id=mine, tenant_id=salon.tenant)
    with api.transaction(DbRole.CUSTOMER, scope) as session:
        rows = session.connection().exec_driver_sql(
            "SELECT id FROM booking.holds"
        ).scalars().all()
    assert rows == [mine_hold]


def test_a_tenant_cannot_see_another_tenants_holds(api, data, salon):
    other = make_salon(data)
    starts, ends = _slot(10)
    insert_hold(data, salon, customer=data.user(), starts=starts, ends=ends)
    insert_hold(data, other, customer=data.user(), starts=starts, ends=ends)

    with api.transaction(DbRole.TENANT, Scope(tenant_id=salon.tenant)) as session:
        tenants = session.connection().exec_driver_sql(
            "SELECT DISTINCT tenant_id FROM booking.holds"
        ).scalars().all()
    assert tenants == [salon.tenant]


def test_customer_can_insert_a_hold_only_for_themself(api, salon, data):
    customer = data.user()
    starts, ends = _slot(10)
    scope = Scope(user_id=customer, tenant_id=salon.tenant)
    with api.transaction(DbRole.CUSTOMER, scope) as session:
        with pytest.raises(Exception):  # WITH CHECK failure surfaces as a generic DB error
            session.connection().exec_driver_sql(
                "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id,"
                " starts_at, ends_at, expires_at, total, request_id, request_hash)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, 100, %s, 'h')",
                (salon.tenant, data.user(), salon.branch, salon.stylist, starts, ends, ends,
                 uuid4()),
            )
