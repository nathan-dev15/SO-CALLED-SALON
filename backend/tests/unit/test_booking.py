"""Booking module pieces that need no database: schemas, slot id, and the request hash."""

import base64
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.booking.schemas import HoldCreateRequest
from app.modules.booking.service import (
    compute_request_hash,
    decode_slot_id,
    encode_slot_id,
)

IST = timezone(timedelta(hours=5, minutes=30))
STARTS_AT = datetime(2027, 1, 4, 11, 0, tzinfo=IST)
SLOT_ID = encode_slot_id(STARTS_AT)


def _hold_body(**overrides):
    body = {
        "salon_id": uuid4(),
        "service_ids": [uuid4()],
        "date": STARTS_AT.date(),
        "slot_id": SLOT_ID,
        "request_id": uuid4(),
    }
    body.update(overrides)
    return body


def test_a_hold_request_needs_at_least_one_service():
    with pytest.raises(ValidationError):
        HoldCreateRequest(**_hold_body(service_ids=[]))


def test_a_hold_request_rejects_duplicate_services():
    service = uuid4()
    with pytest.raises(ValidationError):
        HoldCreateRequest(**_hold_body(service_ids=[service, service]))


def test_a_hold_request_rejects_more_than_twenty_services():
    with pytest.raises(ValidationError):
        HoldCreateRequest(**_hold_body(service_ids=[uuid4() for _ in range(21)]))


def test_a_hold_request_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        HoldCreateRequest(**_hold_body(not_a_real_field="x"))


def test_a_hold_request_accepts_an_optional_reschedule_id():
    # API_CONTRACT.md's hold request is `Selection + slot_id, request_id, reschedule_id?`; the
    # field has no effect yet (sprint-04 S4-05 doesn't exist), but it must be accepted, not
    # rejected as unknown, since `extra="forbid"` would otherwise break every real request a
    # reschedule flow sends once S4-05 ships.
    reschedule_id = uuid4()
    body = HoldCreateRequest(**_hold_body(reschedule_id=str(reschedule_id)))
    assert body.reschedule_id == reschedule_id


def test_a_hold_request_omits_reschedule_id_by_default():
    body = HoldCreateRequest(**_hold_body())
    assert body.reschedule_id is None


def test_a_hold_request_accepts_no_stylist_for_any_available():
    body = HoldCreateRequest(**_hold_body())
    assert body.stylist_id is None


def test_a_hold_request_requires_a_slot_id():
    with pytest.raises(ValidationError):
        HoldCreateRequest(**{k: v for k, v in _hold_body().items() if k != "slot_id"})


def test_encode_slot_id_round_trips_through_decode():
    assert decode_slot_id(encode_slot_id(STARTS_AT)) == STARTS_AT.astimezone(timezone.utc)


def test_encode_slot_id_is_timezone_independent():
    utc_value = STARTS_AT.astimezone(timezone.utc)
    assert encode_slot_id(STARTS_AT) == encode_slot_id(utc_value)


def test_decode_slot_id_rejects_garbage():
    assert decode_slot_id("not valid base64url !!") is None
    assert decode_slot_id("") is None


def test_decode_slot_id_rejects_a_decodable_non_timestamp():
    # Valid base64url, but the decoded bytes are not an ISO datetime -- BOOKING_SCENARIOS.md
    # I7: unreadable is 404, not a 500 from an uncaught ValueError.
    garbage = base64.urlsafe_b64encode(b"not-a-timestamp").decode("ascii").rstrip("=")
    assert decode_slot_id(garbage) is None


def test_the_request_hash_is_stable_for_the_same_fields():
    salon_id, service_id, stylist_id = uuid4(), uuid4(), uuid4()
    first = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=stylist_id, slot_id=SLOT_ID
    )
    second = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=stylist_id, slot_id=SLOT_ID
    )
    assert first == second
    assert len(first) == 64  # sha256 hex digest


def test_the_request_hash_ignores_service_id_order():
    salon_id, stylist_id = uuid4(), uuid4()
    a, b = uuid4(), uuid4()
    sorted_first = compute_request_hash(
        salon_id=salon_id, service_ids=[a, b], stylist_id=stylist_id, slot_id=SLOT_ID
    )
    sorted_second = compute_request_hash(
        salon_id=salon_id, service_ids=[b, a], stylist_id=stylist_id, slot_id=SLOT_ID
    )
    assert sorted_first == sorted_second


@pytest.mark.parametrize(
    ("field", "other"),
    [
        ("salon_id", uuid4()),
        ("service_ids", [uuid4()]),
        ("stylist_id", uuid4()),
        ("slot_id", encode_slot_id(STARTS_AT + timedelta(minutes=15))),
    ],
)
def test_the_request_hash_changes_with_any_field(field, other):
    base = {
        "salon_id": uuid4(),
        "service_ids": [uuid4()],
        "stylist_id": uuid4(),
        "slot_id": SLOT_ID,
    }
    changed = {**base, field: other}
    assert compute_request_hash(**base) != compute_request_hash(**changed)


def test_the_request_hash_distinguishes_no_stylist_from_any_stylist_value():
    salon_id, service_id = uuid4(), uuid4()
    any_available = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=None, slot_id=SLOT_ID
    )
    specific = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=uuid4(), slot_id=SLOT_ID
    )
    assert any_available != specific
