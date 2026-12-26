"""The salon count and the one-salon audit filter, run as `salon_platform`."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.admin import repository as admin_repository
from app.modules.tenants import repository


def test_the_count_covers_every_page_of_the_same_filter(admin, data):
    with admin.transaction(DbRole.PLATFORM) as session:
        before = repository.count_tenants(session)
        pending_before = repository.count_tenants(session, status="pending")
    pending = data.tenant(approved=False)
    data.tenant()
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.count_tenants(session) == before + 2
        assert repository.count_tenants(session, status="pending") == pending_before + 1
        assert repository.count_tenants(session, search=f"Salon {pending.hex[:8]}") == 1
        assert len(repository.tenants(session, limit=1, offset=0)) == 1


def test_the_audit_can_be_narrowed_to_one_salon(admin, data, su):
    mine, other = data.tenant(), data.tenant()
    for tenant_id in (mine, other):
        su.execute(
            "INSERT INTO audit.events (tenant_id, action, entity_type, entity_id)"
            " VALUES (%s, 'tenant.updated', 'tenant', %s)",
            (tenant_id, tenant_id),
        )
    with admin.transaction(DbRole.PLATFORM) as session:
        found = admin_repository.audit_events(session, limit=10, offset=0, salon_id=mine)
        nothing = admin_repository.audit_events(session, limit=10, offset=0, salon_id=uuid4())
    assert [event.entity_id for event in found] == [mine]
    assert nothing == []
