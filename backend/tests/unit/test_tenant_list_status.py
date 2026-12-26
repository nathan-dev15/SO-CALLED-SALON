"""The salon list shows rejected and suspended salons, not just approved and pending."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.modules.tenants import service

NOW = datetime(2026, 12, 20, tzinfo=UTC)


def _found(*, approved=None, rejected=None, closed=None, subscription="trial"):
    return SimpleNamespace(
        id=uuid4(), name="Studio", approved_at=approved, rejected_at=rejected, closed_at=closed,
        subscription_status=subscription, owner_name="Asha", owner_email="a@example.test",
        owner_status="active", city="Chennai", area="Adyar", created_at=NOW, plan_name=None,
        address="", phone="", state="", postal_code="",
    )


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, "pending"),
        ({"approved": NOW}, "approved"),
        ({"approved": NOW, "subscription": "active"}, "approved"),
        ({"approved": NOW, "subscription": "suspended"}, "suspended"),
        ({"rejected": NOW}, "rejected"),
        ({"approved": NOW, "closed": NOW, "subscription": "suspended"}, "closed"),
        # Rejection wins if a salon somehow carries both marks.
        ({"approved": NOW, "rejected": NOW, "subscription": "suspended"}, "rejected"),
    ],
)
def test_the_list_reports_the_salons_real_state(kwargs, expected):
    assert service._row(_found(**kwargs)).values["status"] == expected


def test_a_closed_salon_has_no_way_back_in_the_admin_status_machine():
    from app.modules.admin import service as admin_service

    found = _found(approved=NOW, closed=NOW, subscription="suspended")
    assert admin_service._state(found) == "closed"
    assert not [t for t in admin_service._TRANSITIONS if t[0] == "closed"]
