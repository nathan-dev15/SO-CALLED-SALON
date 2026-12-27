"""Activating and deleting reward policies and membership plans as `salon_platform`."""

from decimal import Decimal

import pytest

from app.db.models.commercial import MembershipPlan, RewardPolicy
from app.db.roles import DbRole
from app.modules.rewards import versions

VALUES = {
    RewardPolicy: {
        "joining_points": 300, "max_redemption": 20, "point_value": Decimal("1.50"),
        "validity_days": 30,
    },
    MembershipPlan: {
        "price": Decimal("449"), "credit_value": Decimal("600"), "duration_months": 6,
    },
}


@pytest.mark.parametrize("model", [RewardPolicy, MembershipPlan])
def test_the_platform_saves_edits_activates_and_deletes(admin, model):
    with admin.transaction(DbRole.PLATFORM) as session:
        versions.lock(session, model)
        first = versions.add(session, model, VALUES[model]).id
        second = versions.add(session, model, VALUES[model]).id
        spare = versions.add(session, model, VALUES[model]).id

    for version_id in (first, second):
        with admin.transaction(DbRole.PLATFORM) as session:
            versions.lock(session, model)
            row = versions.get(session, model, version_id)
            versions.retire_active(session, model)
            row.status = "active"
            versions.save(session)

    with admin.transaction(DbRole.PLATFORM) as session:
        versions.delete(session, versions.get(session, model, spare))

    with admin.transaction(DbRole.PLATFORM) as session:
        rows = {row.id: row.status for row in versions.list_all(session, model)}
    assert rows[first] == "retired"
    assert rows[second] == "active"
    assert spare not in rows
    assert list(rows.values()).count("active") == 1
