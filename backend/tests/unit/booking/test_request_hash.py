"""S4-T10 Bug 2: `request_hash` must fit `holds_request_hash CHECK (length BETWEEN 1 AND 128)`
(migration 0007) for every real input, not only short ones. See docs/DECISION_LOG.md G8.
"""

import re
from uuid import uuid4

from app.modules.booking.repository import request_hash

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def test_the_hash_is_a_fixed_length_hex_digest():
    value = request_hash(uuid4(), [uuid4()], uuid4(), "2027-03-10T09:00", uuid4())
    assert HEX64.match(value)
    assert 1 <= len(value) <= 128  # the exact CHECK constraint


def test_the_worst_case_input_still_fits():
    """Stylist, reschedule and several services: raw UUID text alone would already be
    well over 128 characters (two 36-char UUIDs plus a list of service UUIDs); the real
    422 was a stylist_id + reschedule_id + one service on a first booking.
    """
    salon_id, stylist_id, reschedule_id = uuid4(), uuid4(), uuid4()
    services = [uuid4() for _ in range(5)]
    slot_id = "2027-03-10T09:00:00+05:30"  # longer than a bare slot index
    value = request_hash(salon_id, services, stylist_id, slot_id, reschedule_id)
    assert HEX64.match(value)


def test_no_stylist_or_reschedule_still_matches_the_shape():
    value = request_hash(uuid4(), [uuid4()], None, "slot-1", None)
    assert HEX64.match(value)


def test_it_is_deterministic_and_order_independent_in_services():
    salon_id, stylist_id, reschedule_id = uuid4(), uuid4(), uuid4()
    a, b = uuid4(), uuid4()
    first = request_hash(salon_id, [a, b], stylist_id, "slot-1", reschedule_id)
    second = request_hash(salon_id, [b, a], stylist_id, "slot-1", reschedule_id)
    again = request_hash(salon_id, [a, b], stylist_id, "slot-1", reschedule_id)
    assert first == second == again


def test_changing_any_field_changes_the_hash():
    salon_id, stylist_id, reschedule_id, service = uuid4(), uuid4(), uuid4(), uuid4()
    base = request_hash(salon_id, [service], stylist_id, "slot-1", reschedule_id)
    assert base != request_hash(uuid4(), [service], stylist_id, "slot-1", reschedule_id)
    assert base != request_hash(salon_id, [uuid4()], stylist_id, "slot-1", reschedule_id)
    assert base != request_hash(salon_id, [service], None, "slot-1", reschedule_id)
    assert base != request_hash(salon_id, [service], stylist_id, "slot-2", reschedule_id)
    assert base != request_hash(salon_id, [service], stylist_id, "slot-1", None)
