"""Membership plans: the versioning of `app.modules.rewards.service`. Nothing is sold."""

from app.db.models.commercial import MembershipPlan
from app.modules.rewards.service import Kind

MEMBERSHIP_PLAN = Kind(
    MembershipPlan,
    "membership_plan",
    lambda p: {
        "price": f"{p.price:.2f}",
        "credit_value": f"{p.credit_value:.2f}",
        "duration_months": p.duration_months,
    },
)
