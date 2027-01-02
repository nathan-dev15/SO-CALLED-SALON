"""Every repository function builds valid PostgreSQL, and tenant data is filtered by tenant.

No database: statements are captured and compiled.
"""

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.modules.admin import repository as admin
from app.modules.availability import repository as availability
from app.modules.billing import repository as billing
from app.modules.branches import repository as branches
from app.modules.catalog import repository as catalog
from app.modules.identity import repository as identity
from app.modules.salons import repository as salons
from app.modules.staff import repository as staff
from app.modules.tenant_categories import repository as tenant_categories
from app.modules.tenants import repository as tenants
from app.modules.uploads import repository as uploads

T, S, ID = uuid4(), uuid4(), uuid4()
DAY = date(2026, 12, 20)
PAGE = {"limit": 5, "offset": 0}
HOURS = {"weekday": 1, "start_minute": 0, "end_minute": 60}


class _Result:
    def all(self):
        return []

    def first(self):
        return None

    def scalar_one_or_none(self):
        return None


class _Session:
    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return _Result()

    def scalar(self, statement):
        self.statements.append(statement)


def sql(call) -> list[str]:
    session = _Session()
    call(session)
    return [str(s.compile(dialect=postgresql.dialect())) for s in session.statements]


TENANT_SCOPED = [
    lambda s: catalog.services(s, T, **PAGE),
    lambda s: catalog.service(s, T, ID),
    lambda s: catalog.name_holder(s, T, "a", except_id=ID),
    lambda s: catalog.add_service(s, T, name="a", price=1, duration_minutes=1),
    lambda s: catalog.update_service(s, T, ID, name="a"),
    lambda s: branches.branches(s, T, **PAGE),
    lambda s: branches.count(s, T, search="a", city="b", status="active"),
    lambda s: branches.cities(s, T),
    lambda s: branches.branch(s, T, ID),
    lambda s: branches.stylist_counts(s, T, [ID]),
    lambda s: branches.upcoming_bookings(s, T, ID),
    lambda s: branches.add_branch(s, T, name="a"),
    lambda s: branches.update_branch(s, T, ID, name="a"),
    lambda s: branches.login(s, T, ID),
    lambda s: branches.add_login(s, T, ID, S, active=True),
    lambda s: branches.set_login_status(s, T, ID, active=False),
    lambda s: staff.branch_of(s, T, S),
    lambda s: salons.primary_branch(s, T),
    lambda s: salons.branch_named(s, T, "a"),
    lambda s: salons.add_branch(s, T, is_primary=True, name="a"),
    lambda s: salons.update_branch(s, T, ID, name="a"),
    lambda s: availability.hours(s, T, None, **PAGE),
    lambda s: availability.hours(s, T, S, **PAGE),
    lambda s: availability.period(s, T, S, ID),
    lambda s: availability.add_period(s, T, None, **HOURS),
    lambda s: availability.add_period(s, T, S, **HOURS),
    lambda s: availability.update_period(s, T, S, ID, **HOURS),
    lambda s: availability.closures(s, T, **PAGE),
    lambda s: availability.closure(s, T, ID),
    lambda s: availability.add_closure(s, T, name="a", on_date=date(2027, 1, 1)),
    lambda s: availability.update_closure(s, T, ID, name="a"),
    lambda s: staff.stylists(s, T, **PAGE),
    lambda s: staff.stylist(s, T, ID),
    lambda s: staff.branch_names(s, T, [ID]),
    lambda s: staff.profile(s, T, ID),
    lambda s: staff.membership(s, T, ID),
    lambda s: staff.stylist_membership(s, T, ID),
    lambda s: staff.stylist_of_membership(s, T, ID),
    lambda s: staff.add_invited_membership(s, T, ID, "a@b.co"),
    lambda s: staff.invite_again(s, T, ID),
    lambda s: staff.activate_membership(s, T, ID),
    lambda s: staff.add_stylist(s, T, membership_id=ID, display_name="a"),
    lambda s: staff.update_stylist(s, T, ID, bio="a"),
    lambda s: staff.set_branch(s, T, S, ID),
]

OTHERS = [
    lambda s: catalog.categories(s, **PAGE),
    lambda s: catalog.category(s, "Hair"),
    # Super Admin reads, as `salon_platform` (S09-02)
    lambda s: admin.users(s, **PAGE),
    lambda s: admin.users(
        s, **PAGE, filters=admin.UserFilters("as%ha", "CUSTOMER", "active"), sort="role"
    ),
    lambda s: admin.user_counts(s, admin.UserFilters("a")),
    lambda s: admin.audit_events(s, **PAGE),
    lambda s: admin.audit_events(
        s, **PAGE, action="tenant.", actor="Root", since=DAY, until=DAY
    ),
    lambda s: admin.categories(s, **PAGE),
    lambda s: admin.categories(
        s,
        **PAGE,
        filters=admin.CategoryFilters("a", "active", "unused"),
        sort="services",
    ),
    lambda s: admin.category_counts(s, admin.CategoryFilters("a")),
    lambda s: admin.category(s, ID),
    lambda s: admin.category_name_taken(s, "Hair"),
    lambda s: admin.category_name_taken(s, "Hair", except_id=ID),
    lambda s: admin.stylists(s, **PAGE),
    lambda s: admin.stylists(
        s, **PAGE, filters=admin.StylistFilters("a", "active", "b"), sort="branches"
    ),
    lambda s: admin.stylist_counts(s, admin.StylistFilters("a")),
    lambda s: admin.appointments(s, **PAGE),
    lambda s: admin.appointments(
        s, **PAGE, since=DAY, until=DAY, salon_id=T, status="completed"
    ),
    lambda s: admin.uploads(s, **PAGE),
    lambda s: admin.login_sessions(s, **PAGE),
    lambda s: admin.tenant_state(s, T),
    lambda s: admin.approve_tenant(s, T),
    lambda s: admin.reject_tenant(s, T),
    lambda s: admin.set_subscription_status(s, T, "suspended"),
    lambda s: billing.list_plans(s),
    lambda s: billing.list_plans(s, include_inactive=True),
    lambda s: billing.plan_row(s, ID),
    lambda s: billing.list_subscriptions(s),
    lambda s: billing.tenant_subscription(s, T),
    lambda s: tenants.tenants(s, **PAGE, filters=tenants.TenantFilters(search="stu%dio")),
    lambda s: tenants.facets(s, tenants.TenantFilters(status=("pending",), plan="")),
    lambda s: salons.tenant(s, T),
    lambda s: salons.update_tenant(s, T, name="a"),
    lambda s: tenant_categories.active(s),
    lambda s: uploads.find_ready(s, [ID]),
    lambda s: staff.emails(s, [ID]),
    lambda s: identity.activate_account(s, ID),
    lambda s: identity.revoke_membership_sessions(s, ID),
    lambda s: identity.delete_unused_invitations(s, ID),
    lambda s: identity.membership_tenant(s, ID),
    lambda s: identity.add_invited_account(s, email="a@b.co", name="a"),
    lambda s: identity.find_user_status(s, ID),
    lambda s: identity.replace_password(s, ID, "hash"),
    lambda s: identity.mark_email_verified(s, ID),
    lambda s: identity.revoke_all_sessions(s, ID),
    lambda s: tenants.tenants(s, **PAGE),
    lambda s: tenants.tenant(s, T),
    lambda s: tenants.works_at_a_business(s, ID),
    lambda s: tenants.add_tenant(s, name="a"),
    lambda s: tenants.add_primary_branch(s, T, name="a", city="b", area=""),
    lambda s: tenants.add_owner_membership(s, T, ID, "a@b.co"),
    lambda s: tenants.owner_membership(s, T),
    lambda s: tenants.invite_owner_again(s, ID),
    lambda s: tenants.owner_membership_of(s, T, ID),
    lambda s: tenants.disable_owner(s, ID),
    lambda s: tenants.update_details(s, T, name="a", address="b", phone="1"),
    lambda s: tenants.set_approved(s, T, True),
    lambda s: tenants.set_approved(s, T, False),
    lambda s: tenants.has_primary_branch(s, T),
    lambda s: tenants.update_primary_branch(s, T, city="a"),
]


@pytest.mark.parametrize("call", TENANT_SCOPED)
def test_tenant_data_is_always_written_or_read_with_the_tenant_id(call):
    statements = sql(call)
    assert statements
    for statement in statements:
        assert "tenant_id" in statement


@pytest.mark.parametrize("call", OTHERS)
def test_other_statements_compile(call):
    assert sql(call)


def test_updates_and_deletes_are_never_unfiltered():
    for call in TENANT_SCOPED + OTHERS:
        for statement in sql(call):
            if statement.startswith(("UPDATE", "DELETE")):
                assert "WHERE" in statement, statement


def test_an_image_is_looked_up_among_ready_files_of_its_owner_only():
    [owned] = sql(lambda s: uploads.find_ready(s, [ID], owner_id=ID))
    [public] = sql(lambda s: uploads.find_ready(s, [ID]))
    for statement in (owned, public):
        assert "files.uploads.status = " in statement
        assert "files.uploads.id IN " in statement
    assert "files.uploads.user_id = " in owned
    assert "files.uploads.user_id = " not in public


def test_the_owner_reads_only_the_granted_category_columns():
    [choices] = sql(tenant_categories.active)
    assert "WHERE platform.tenant_categories.active" in choices
    assert "ORDER BY platform.tenant_categories.position" in choices
    [salon] = sql(lambda s: salons.tenant(s, T))
    assert "LEFT OUTER JOIN platform.tenant_categories" in salon
    for statement in (choices, salon):
        for hidden in ("image_upload_id", "created_at", "updated_at"):
            assert f"tenant_categories.{hidden}" not in statement


def test_a_new_password_replaces_an_old_one():
    [statement] = sql(lambda s: identity.replace_password(s, ID, "hash"))
    assert "ON CONFLICT (user_id) DO UPDATE" in statement
