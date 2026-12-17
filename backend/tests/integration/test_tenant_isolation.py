"""Two tenants: each session reaches only its own scope (design 6, T1, T4, T5).

No salon tables exist yet, so isolation is shown on the context every future query runs
under and on the tenant-scoped table that already exists (`audit.events`). New tenant routes
add their cross-tenant cases to the `two_tenants` harness.
"""

from uuid import uuid4

import pytest
from fastapi import APIRouter, Depends
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database, scope_of
from app.core.caller import Caller
from app.core.permissions import Role
from app.db.audit import record_event
from app.db.roles import DbRole

from .conftest import bearer

CONTEXT = text(
    "SELECT current_user, app.current_user_id()::text, app.current_tenant_id()::text,"
    " app.current_stylist_id()::text"
)


@pytest.fixture
def probe(app, client):
    """Routes as later modules will write them, returning what the database sees."""
    router = APIRouter(prefix="/probe")

    def context(db: CallerDatabase = Depends(caller_database)) -> list:
        with db.transaction() as session:
            return list(session.execute(CONTEXT).one())

    router.get("/owner", dependencies=[Depends(allow(Role.TENANT_ADMIN))])(context)
    router.post("/owner", dependencies=[Depends(allow(Role.TENANT_ADMIN))])(context)
    router.get("/stylist", dependencies=[Depends(allow(Role.STYLIST))])(context)
    app.include_router(router)
    return client


def test_each_session_runs_in_its_own_tenant(probe, two_tenants):
    for tenant in two_tenants:
        owner = probe.get("/probe/owner", headers=bearer(tenant.owner_token)).json()
        assert owner == ["salon_tenant", str(tenant.owner.id), str(tenant.id), None]
        stylist = probe.get("/probe/stylist", headers=bearer(tenant.stylist_token)).json()
        assert stylist == [
            "salon_stylist",
            str(tenant.stylist.id),
            str(tenant.id),
            str(tenant.stylist_id),
        ]


def test_nothing_in_the_request_can_select_a_tenant(probe, two_tenants):
    first, second = two_tenants
    headers = bearer(first.owner_token) | {"X-Tenant-ID": str(second.id)}
    for response in (
        probe.get(f"/probe/owner?tenant_id={second.id}", headers=headers),
        probe.post("/probe/owner", json={"tenant_id": str(second.id)}, headers=headers),
    ):
        assert response.json()[2] == str(first.id)


def test_a_stylist_cannot_use_owner_routes_or_the_reverse(probe, two_tenants):
    first, _ = two_tenants
    assert probe.get("/probe/owner", headers=bearer(first.stylist_token)).status_code == 403
    assert probe.get("/probe/stylist", headers=bearer(first.owner_token)).status_code == 403
    assert probe.get("/probe/owner").status_code == 401


def test_row_security_refuses_a_write_into_the_other_tenant(app, two_tenants, su):
    first, second = two_tenants
    services = app.state.services
    for own, other in ((first, second), (second, first)):
        principal = services.identity.authenticate(own.owner_token, Caller())
        entity = uuid4()

        def write(tenant_id, principal=principal, entity=entity):
            with services.api.transaction(DbRole.TENANT, scope_of(principal)) as session:
                record_event(
                    session,
                    action="probe.write",
                    entity_type="probe",
                    entity_id=entity,
                    tenant_id=tenant_id,
                    actor_user_id=principal.user_id,
                    actor_role=principal.role,
                )

        write(own.id)
        with pytest.raises(DBAPIError) as caught:
            write(other.id)
        assert isinstance(caught.value.orig, InsufficientPrivilege)
        rows = su.execute(
            "SELECT tenant_id FROM audit.events WHERE entity_id = %s", (entity,)
        ).fetchall()
        assert rows == [(own.id,)]


def test_one_tenants_owner_cannot_see_the_others_accounts(app, two_tenants):
    first, second = two_tenants
    services = app.state.services
    principal = services.identity.authenticate(first.owner_token, Caller())
    with services.api.transaction(DbRole.TENANT, scope_of(principal)) as session:
        visible = {row[0] for row in session.execute(text("SELECT id FROM identity.users"))}
    assert visible == {first.owner.id, first.stylist.id}  # their own members (design 3.2)
    assert not visible & {second.owner.id, second.stylist.id}
