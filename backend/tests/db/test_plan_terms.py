"""Plan terms and descriptions, written as `salon_platform` (migration 0028)."""

from decimal import Decimal

from app.db.roles import DbRole
from app.modules.billing import repository


def test_the_platform_adds_and_edits_a_three_month_plan(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        plan = repository.add_plan(
            session, name="Quarter", price=Decimal("0"), billing_interval="quarterly",
            description="One-time trial",
        )
        repository.update_plan(session, plan, billing_interval="half_yearly", description="")
    with admin.transaction(DbRole.PLATFORM) as session:
        row = repository.plan_row(session, plan)
    assert (row.billing_interval, row.description, row.active) == ("half_yearly", "", True)
