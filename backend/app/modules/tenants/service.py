"""Creating, listing and approving salons (design 8, F4). Resending an invitation is EM-05."""

from uuid import UUID

from app.core.errors import AppError
from app.core.paging import Page
from app.core.schemas import ModuleData, Row
from app.db.roles import DbRole
from app.db.session import advisory_lock, switch_role
from app.modules.identity.actor import Actor
from app.modules.identity.invitations import Invitations
from app.modules.tenants import repository
from app.modules.tenants.schemas import NewTenant, TenantChanges


def _row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "owner_name": found.owner_name or "",
            "owner_email": found.owner_email or "",
            "city": found.city or "",
            "area": found.area or "",
            "status": "approved" if found.approved_at else "pending",
            "owner_status": "active" if found.owner_status == "active" else "invited",
        },
    )


def list_tenants(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.tenants(session, limit=page.limit + 1, offset=page.offset)
    return ModuleData(
        rows=[_row(t) for t in found[: page.limit]], next_cursor=page.next_cursor(found)
    )


def update_tenant(actor: Actor, tenant_id: UUID, changes: TenantChanges) -> ModuleData:
    values = changes.given()
    place = {name: values[name] for name in ("city", "area") if name in values}
    with actor.db.transaction() as session:
        advisory_lock(session, "catalog", tenant_id)
        stored = repository.tenant(session, tenant_id)
        if stored is None:
            raise AppError(404)
        if "name" in values:
            repository.rename(session, tenant_id, values["name"])
        if "status" in values:
            repository.set_approved(session, tenant_id, values["status"] == "approved")
        if place:
            if repository.has_primary_branch(session, tenant_id):
                repository.update_primary_branch(session, tenant_id, **place)
            else:
                repository.add_primary_branch(
                    session, tenant_id, name=values.get("name", stored.name), **place
                )
        if values:
            status = {"status": values["status"]} if "status" in values else None
            actor.audit(
                session,
                "tenant.updated",
                "tenant",
                tenant_id,
                tenant_id=tenant_id,
                changes=status,
            )
        return ModuleData(rows=[_row(repository.tenant(session, tenant_id))])


class Onboarding:
    def __init__(self, invitations: Invitations) -> None:
        self._invitations = invitations

    def create_tenant(self, actor: Actor, new: NewTenant) -> UUID:
        """The business, its first branch, the invited owner and the invitation, or nothing."""
        self._invitations.require_available()
        with actor.db.transaction() as session:
            switch_role(session, DbRole.AUTH)
            user_id = self._invitations.account_for(
                session, email=new.owner_email, name=new.owner_name
            )
            if user_id is None:
                raise _owner_taken()
            switch_role(session, actor.db.role)
            # Two requests for one address must not both see it free.
            advisory_lock(session, "owner", user_id)
            if repository.works_at_a_business(session, user_id):
                raise _owner_taken()
            tenant_id = repository.add_tenant(session, name=new.name)
            repository.add_primary_branch(
                session, tenant_id, name=new.name, city=new.city, area=new.area
            )
            membership_id = repository.add_owner_membership(session, tenant_id, user_id)
            switch_role(session, DbRole.AUTH)
            self._invitations.send(
                session, user_id=user_id, membership_id=membership_id, tenant_id=tenant_id
            )
            switch_role(session, actor.db.role)
            actor.audit(session, "tenant.created", "tenant", tenant_id, tenant_id=tenant_id)
        return tenant_id


def _owner_taken() -> AppError:
    return AppError(409, message="This email address cannot be used for a new salon")
