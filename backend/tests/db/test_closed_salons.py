"""Migrations 0015 and 0016: a closed salon stays closed, closing ends everyone's access, and the
anonymise policy only reaches the session's own non-admin person."""

import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.account import repository

from .salon_data import make_salon

ANONYMISE = (
    "UPDATE identity.users SET name = 'Deleted account', email = NULL, phone = '',"
    " status = 'anonymised', email_verified_at = NULL, anonymised_at = now() WHERE id = :id"
)


def _scalar(data, query, *parameters):
    return data.scalar(query, parameters)


def test_closing_a_salon_marks_it_and_ends_every_membership(api, data):
    salon = make_salon(data)
    with api.transaction(DbRole.TENANT, salon.owner_scope) as session:
        repository.close_own_salon(session)
    assert _scalar(data, "SELECT closed_at IS NOT NULL FROM salon.tenants WHERE id = %s",
                   salon.tenant)
    statuses = data.connection.execute(
        "SELECT DISTINCT status FROM salon.memberships WHERE tenant_id = %s", (salon.tenant,)
    ).fetchall()
    assert statuses == [("disabled",)]


def test_a_closed_salon_cannot_be_made_active_again(data):
    salon = make_salon(data)
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'suspended', closed_at = now()"
        " WHERE id = %s", (salon.tenant,)
    )
    with pytest.raises(CheckViolation):
        data.connection.execute(
            "UPDATE salon.tenants SET subscription_status = 'active' WHERE id = %s",
            (salon.tenant,),
        )


def test_an_admin_suspended_salon_can_still_be_reactivated(data):
    salon = make_salon(data)
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = %s", (salon.tenant,)
    )
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'active' WHERE id = %s", (salon.tenant,)
    )


def test_a_person_can_anonymise_only_themselves(api, data):
    me, someone_else = data.user(), data.user()
    # Refused outright, not skipped: the broad update policy still lets the row be selected,
    # so it is the anonymise policy's WITH CHECK (migration 0016) that has to refuse it.
    with pytest.raises(DBAPIError):
        with api.transaction(DbRole.AUTH, Scope(user_id=me)) as session:
            session.execute(text(ANONYMISE), {"id": someone_else})
    with api.transaction(DbRole.AUTH, Scope(user_id=me)) as session:
        assert session.execute(text(ANONYMISE), {"id": me}).rowcount == 1
    status = _scalar(data, "SELECT status FROM identity.users WHERE id = %s", someone_else)
    assert status == "active"


def test_a_platform_admin_cannot_be_anonymised_even_by_themselves(api, data):
    admin = data.user()
    data.connection.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (admin,))
    with api.transaction(DbRole.AUTH, Scope(user_id=admin)) as session:
        assert session.execute(text(ANONYMISE), {"id": admin}).rowcount == 0
    assert _scalar(data, "SELECT status FROM identity.users WHERE id = %s", admin) == "active"
