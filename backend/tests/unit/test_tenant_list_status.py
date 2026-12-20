"""The salon list shows rejected and suspended salons, not just approved and pending."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.modules.tenants import service

NOW = datetime(2026, 12, 20, tzinfo=UTC)


def _found(*, approved=None, rejected=None, subscription="trial"):
    return SimpleNamespace(
        id=uuid4(), name="Studio", approved_at=approved, rejected_at=rejected,
        subscription_status=subscription, owner_name="Asha", owner_email="a@example.test",
        owner_status="active", city="Chennai", area="Adyar",
    )


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, "pending"),
        ({"approved": NOW}, "approved"),
        ({"approved": NOW, "subscription": "active"}, "approved"),
        ({"approved": NOW, "subscription": "suspended"}, "suspended"),
        ({"rejected": NOW}, "rejected"),
        # Rejection wins if a salon somehow carries both marks.
        ({"approved": NOW, "rejected": NOW, "subscription": "suspended"}, "rejected"),
    ],
)
def test_the_list_reports_the_salons_real_state(kwargs, expected):
    assert service._row(_found(**kwargs)).values["status"] == expected
