"""The salon count and the one-salon audit filter, run as `salon_platform`."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.admin import repository as admin_repository
from app.modules.tenants import repository

_only = repository.TenantFilters


def test_the_count_covers_every_page_of_the_same_filter(admin, data):
    with admin.transaction(DbRole.PLATFORM) as session:
        before = repository.count_tenants(session)
        pending_before = repository.count_tenants(session, _only(status=("pending",)))
    pending = data.tenant(approved=False)
    data.tenant()
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.count_tenants(session) == before + 2
        assert repository.count_tenants(session, _only(status=("pending",))) == pending_before + 1
        assert repository.count_tenants(session, _only(search=f"Salon {pending.hex[:8]}")) == 1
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


def test_the_platform_saves_a_salons_full_address(admin, su):
    with admin.transaction(DbRole.PLATFORM) as session:
        tenant_id = repository.add_tenant(session, name="Full", address="1 Main St", phone="98")
        repository.add_primary_branch(
            session, tenant_id, name="Full", city="Chennai", area="Adyar",
            state="Tamil Nadu", postal_code="600020",
        )
    with admin.transaction(DbRole.PLATFORM) as session:
        repository.update_primary_branch(session, tenant_id, postal_code="600041")
        repository.update_details(session, tenant_id, address="2 Main St")
    with admin.transaction(DbRole.PLATFORM) as session:
        found = repository.tenant(session, tenant_id)
    assert (found.address, found.phone, found.state, found.postal_code) == (
        "2 Main St", "98", "Tamil Nadu", "600041",
    )


def test_the_list_filters_sorts_and_counts_its_choices(admin, data):
    marker = uuid4().hex[:10]
    with admin.transaction(DbRole.PLATFORM) as session:
        for name, city, pin in (
            ("b", f"Chennai {marker}", "600020"),
            ("a", f"Kochi {marker}", ""),
            ("c", f"Chennai {marker}", ""),
        ):
            tenant_id = repository.add_tenant(session, name=f"{marker} {name}")
            repository.add_primary_branch(
                session, tenant_id, name=name, city=city, area="Adyar", postal_code=pin
            )
    mine = _only(search=marker)
    in_chennai = _only(search=marker, city=(f"Chennai {marker}",))
    with admin.transaction(DbRole.PLATFORM) as session:
        by_name = repository.tenants(session, limit=10, offset=0, filters=mine, sort="name")
        assert [row.name[-1] for row in by_name] == ["a", "b", "c"]
        for sort in ("recent", "email", "plan", "status", "id"):
            for desc in (False, True):
                found = repository.tenants(
                    session, limit=10, offset=0, filters=mine, sort=sort, desc=desc
                )
                assert len(found) == 3
        assert repository.count_tenants(session, in_chennai) == 2
        assert repository.count_tenants(session, _only(search=marker, pin="added")) == 1
        assert repository.count_tenants(session, _only(search=marker, invite="pending")) == 3
        assert repository.count_tenants(session, _only(search=marker, plan="")) == 3
        both = _only(search=marker, status=("pending", "closed"))
        assert repository.count_tenants(session, both) == 3
        assert repository.count_tenants(session, _only(search=str(by_name[0].id)[:8])) == 1
        choices = repository.facets(session, in_chennai)
    # A filter's own choice does not narrow its counts; the other filters do.
    assert dict(choices["city"])[f"Kochi {marker}"] == 1
    assert dict(choices["pin"]) == {"added": 1, "pending": 1}
    assert dict(choices["status"])["pending"] == 2
    assert dict(choices["plan"])[""] == 2
