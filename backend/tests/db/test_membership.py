"""`find_active_membership`, and what `salon_auth` may read to answer it."""

from uuid import uuid4

import pytest
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.permissions import Role
from app.db.membership import ActiveMembership, find_active_membership
from app.db.roles import DbRole

from .salon_data import make_salon


@pytest.fixture
def salon(data):
    return make_salon(data)


def find(database, user, role, membership_id=None):
    with database.transaction(DbRole.AUTH) as session:
        return find_active_membership(session, user, role, membership_id)


def test_owner_and_stylist_are_found(api, salon):
    owner = ActiveMembership(salon.owner_membership, salon.tenant, None)
    stylist = ActiveMembership(salon.stylist_membership, salon.tenant, salon.stylist)
    assert find(api, salon.owner, Role.TENANT_ADMIN) == owner
    assert find(api, salon.owner, Role.TENANT_ADMIN, salon.owner_membership) == owner
    assert find(api, salon.stylist_user, Role.STYLIST) == stylist
    assert find(api, salon.stylist_user, Role.STYLIST, salon.stylist_membership) == stylist


def test_the_wrong_role_person_or_membership_finds_nothing(api, salon):
    assert find(api, salon.owner, Role.STYLIST) is None
    assert find(api, salon.stylist_user, Role.TENANT_ADMIN) is None
    assert find(api, salon.stylist_user, Role.CUSTOMER) is None
    assert find(api, salon.stylist_user, Role.SUPER_ADMIN) is None
    assert find(api, uuid4(), Role.STYLIST) is None
    assert find(api, salon.stylist_user, Role.STYLIST, salon.colleague_membership) is None
    assert find(api, salon.stylist_user, Role.STYLIST, uuid4()) is None


@pytest.mark.parametrize("status", ["invited", "disabled"])
def test_only_an_active_membership_counts(api, su, salon, status):
    su.execute(
        "UPDATE salon.memberships SET status = %s WHERE id = %s",
        (status, salon.stylist_membership),
    )
    assert find(api, salon.stylist_user, Role.STYLIST) is None
    assert find(api, salon.stylist_user, Role.STYLIST, salon.stylist_membership) is None


def test_a_stylist_membership_without_a_record_has_no_stylist_id(api, data):
    person, tenant = data.user(), data.tenant()
    membership = data.membership(tenant, user=person)
    assert find(api, person, Role.STYLIST) == ActiveMembership(membership, tenant, None)


def test_an_owner_who_is_also_a_stylist_gets_the_right_one(api, data, salon):
    membership = data.membership(salon.tenant, user=salon.owner, role="stylist")
    stylist = data.stylist(salon.tenant, membership)
    assert find(api, salon.owner, Role.STYLIST) == ActiveMembership(
        membership, salon.tenant, stylist
    )
    assert find(api, salon.owner, Role.TENANT_ADMIN).membership_id == salon.owner_membership


def test_an_unapproved_or_suspended_business_still_signs_in(api, data):
    salon = make_salon(data, approved=False, status="suspended")
    assert find(api, salon.owner, Role.TENANT_ADMIN).tenant_id == salon.tenant


def test_it_works_on_the_admin_pool_and_leaves_role_and_context_alone(admin, salon):
    with admin.transaction(DbRole.AUTH) as session:
        assert find_active_membership(session, salon.owner, Role.TENANT_ADMIN)
        assert session.execute(
            text("SELECT current_user, app.current_tenant_id()")
        ).one() == ("salon_auth", None)


def test_the_sign_in_role_sees_active_memberships_and_stylist_ids_only(api, su, salon):
    su.execute(
        "UPDATE salon.memberships SET status = 'disabled' WHERE id = %s",
        (salon.colleague_membership,),
    )
    with api.transaction(DbRole.AUTH) as session:
        memberships = set(session.execute(text("SELECT id FROM salon.memberships")).scalars())
        stylists = set(session.execute(text("SELECT id FROM salon.stylists")).scalars())
    assert salon.stylist_membership in memberships
    assert salon.colleague_membership not in memberships
    assert salon.stylist in stylists
    assert salon.colleague not in stylists


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT display_name FROM salon.stylists",
        "SELECT phone FROM salon.stylists",
        "SELECT 1 FROM salon.tenants",
        "SELECT 1 FROM salon.branches",
        "SELECT 1 FROM salon.services",
        "UPDATE salon.memberships SET status = 'active'",
        "DELETE FROM salon.memberships",
    ],
)
def test_the_sign_in_role_reads_nothing_else(api, salon, statement):
    with pytest.raises(DBAPIError) as caught, api.transaction(DbRole.AUTH) as session:
        session.execute(text(statement))
    assert isinstance(caught.value.orig, InsufficientPrivilege), caught.value.orig
