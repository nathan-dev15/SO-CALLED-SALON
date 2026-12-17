"""Booking module pieces that need no database: schemas and the request hash."""

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.booking.schemas import HoldCreateRequest
from app.modules.booking.service import compute_request_hash

IST = timezone(timedelta(hours=5, minutes=30))
STARTS_AT = datetime(2027, 1, 4, 11, 0, tzinfo=IST)


def _hold_body(**overrides):
    body = {
        "salon_id": uuid4(),
        "service_ids": [uuid4()],
        "starts_at": STARTS_AT,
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


def test_a_hold_request_rejects_a_naive_starts_at():
    with pytest.raises(ValidationError):
        HoldCreateRequest(**_hold_body(starts_at=datetime(2027, 1, 4, 11, 0)))  # noqa: DTZ001


def test_a_hold_request_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        HoldCreateRequest(**_hold_body(reschedule_id=str(uuid4())))


def test_a_hold_request_accepts_no_stylist_for_any_available():
    body = HoldCreateRequest(**_hold_body())
    assert body.stylist_id is None


def test_the_request_hash_is_stable_for_the_same_fields():
    salon_id, service_id, stylist_id = uuid4(), uuid4(), uuid4()
    first = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=stylist_id, starts_at=STARTS_AT
    )
    second = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=stylist_id, starts_at=STARTS_AT
    )
    assert first == second
    assert len(first) == 64  # sha256 hex digest


def test_the_request_hash_ignores_service_id_order():
    salon_id, stylist_id = uuid4(), uuid4()
    a, b = uuid4(), uuid4()
    sorted_first = compute_request_hash(
        salon_id=salon_id, service_ids=[a, b], stylist_id=stylist_id, starts_at=STARTS_AT
    )
    sorted_second = compute_request_hash(
        salon_id=salon_id, service_ids=[b, a], stylist_id=stylist_id, starts_at=STARTS_AT
    )
    assert sorted_first == sorted_second


@pytest.mark.parametrize(
    ("field", "other"),
    [
        ("salon_id", uuid4()),
        ("service_ids", [uuid4()]),
        ("stylist_id", uuid4()),
        ("starts_at", STARTS_AT + timedelta(minutes=15)),
    ],
)
def test_the_request_hash_changes_with_any_field(field, other):
    base = {
        "salon_id": uuid4(),
        "service_ids": [uuid4()],
        "stylist_id": uuid4(),
        "starts_at": STARTS_AT,
    }
    changed = {**base, field: other}
    assert compute_request_hash(**base) != compute_request_hash(**changed)


def test_the_request_hash_distinguishes_no_stylist_from_any_stylist_value():
    salon_id, service_id = uuid4(), uuid4()
    any_available = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=None, starts_at=STARTS_AT
    )
    specific = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=uuid4(), starts_at=STARTS_AT
    )
    assert any_available != specific


def test_the_request_hash_is_timezone_independent():
    salon_id, service_id, stylist_id = uuid4(), uuid4(), uuid4()
    utc_value = STARTS_AT.astimezone(UTC)
    first = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=stylist_id, starts_at=STARTS_AT
    )
    second = compute_request_hash(
        salon_id=salon_id, service_ids=[service_id], stylist_id=stylist_id, starts_at=utc_value
    )
    assert first == second
