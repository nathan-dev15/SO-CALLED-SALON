"""Two complete businesses for the isolation and integrity tests of the salon tables."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.db.session import Scope


@dataclass(frozen=True)
class Salon:
    tenant: UUID
    owner: UUID
    owner_membership: UUID
    stylist_user: UUID
    stylist_membership: UUID
    stylist: UUID
    colleague_user: UUID
    colleague_membership: UUID
    colleague: UUID
    branch: UUID
    service: UUID
    working_hours: UUID
    stylist_hours: UUID
    colleague_hours: UUID
    closure: UUID
    plan: UUID
    category: UUID

    @property
    def owner_scope(self) -> Scope:
        return Scope(user_id=self.owner, tenant_id=self.tenant)

    @property
    def stylist_scope(self) -> Scope:
        return Scope(user_id=self.stylist_user, tenant_id=self.tenant, stylist_id=self.stylist)


def make_salon(data, *, approved: bool = True, status: str = "trial") -> Salon:
    """A tenant with an owner, two stylists, a primary branch, a service and schedules."""
    run = data.connection.execute
    insert = data.scalar
    plan = insert(
        "INSERT INTO platform.plans (name, price, billing_interval)"
        " VALUES ('Basic', 100, 'monthly') RETURNING id"
    )
    category = insert(
        "INSERT INTO platform.categories (name) VALUES (%s) RETURNING id", (f"C {uuid4().hex}",)
    )
    tenant = data.tenant(approved=approved, status=status, plan_id=plan)
    owner, stylist_user, colleague_user = data.user(), data.user(), data.user()
    owner_membership = data.membership(tenant, user=owner, role="owner")
    stylist_membership = data.membership(tenant, user=stylist_user)
    colleague_membership = data.membership(tenant, user=colleague_user)
    stylist = data.stylist(tenant, stylist_membership)
    colleague = data.stylist(tenant, colleague_membership)
    branch = insert(
        "INSERT INTO salon.branches (tenant_id, name, city, is_primary)"
        " VALUES (%s, 'Main', 'Chennai', true) RETURNING id",
        (tenant,),
    )
    for member in (stylist, colleague):
        run(
            "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
            " VALUES (%s, %s, %s)",
            (tenant, member, branch),
        )
    service = insert(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " VALUES (%s, %s, 'Haircut', 300, 30) RETURNING id",
        (tenant, category),
    )
    working_hours = insert(
        "INSERT INTO salon.working_hours (tenant_id, weekday, start_minute, end_minute)"
        " VALUES (%s, 1, 540, 1080) RETURNING id",
        (tenant,),
    )
    hours = (
        "INSERT INTO salon.stylist_hours"
        " (tenant_id, stylist_id, weekday, start_minute, end_minute)"
        " VALUES (%s, %s, 1, 600, 900) RETURNING id"
    )
    stylist_hours = insert(hours, (tenant, stylist))
    colleague_hours = insert(hours, (tenant, colleague))
    closure = insert(
        "INSERT INTO salon.closures (tenant_id, on_date, name)"
        " VALUES (%s, '2027-01-26', 'Holiday') RETURNING id",
        (tenant,),
    )
    return Salon(
        tenant, owner, owner_membership, stylist_user, stylist_membership, stylist,
        colleague_user, colleague_membership, colleague, branch, service, working_hours,
        stylist_hours, colleague_hours, closure, plan, category,
    )
