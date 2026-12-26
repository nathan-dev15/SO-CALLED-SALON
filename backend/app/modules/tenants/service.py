"""Creating, listing, approving and inviting salons (design 8, F4)."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.rate_limit import INVITATIONS, RateLimiter
from app.core.schemas import Choice, FilteredList, ModuleData, Row
from app.db.models.salon import MembershipStatus
from app.db.roles import DbRole
from app.db.session import advisory_lock, switch_role
from app.modules.billing import repository as billing
from app.modules.identity.actor import Actor
from app.modules.identity.invitations import Invitations
from app.modules.tenants import repository
from app.modules.tenants.schemas import NewTenant, TenantChanges


def _state(found) -> str:
    """Same order as the admin status endpoint: closed, rejected, suspended, then approval."""
    if getattr(found, "closed_at", None) is not None:
        return "closed"
    if getattr(found, "rejected_at", None) is not None:
        return "rejected"
    if getattr(found, "subscription_status", None) == "suspended":
        return "suspended"
    return "approved" if found.approved_at else "pending"


def _row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "owner_name": found.owner_name or "",
            "owner_email": found.owner_email or "",
            "city": found.city or "",
            "area": found.area or "",
            "address": found.address or "",
            "phone": found.phone or "",
            "state": found.state or "",
            "postal_code": found.postal_code or "",
            "status": _state(found),
            "plan": found.plan_name or "",
            "owner_status": "active" if found.owner_status == "active" else "invited",
            # The list is ordered by it, so the screen can show what it is sorted on.
            "created_at": found.created_at.isoformat(),
        },
    )


def list_tenants(
    actor: Actor,
    page: Page,
    filters: repository.TenantFilters = repository.NO_FILTERS,
    sort: str = "recent",
    desc: bool = False,
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.tenants(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        total = repository.count_tenants(session, filters)
        all_total = repository.count_tenants(session)
        facets = repository.facets(session, filters)
    return FilteredList(
        rows=[_row(t) for t in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options={
            name: [Choice(value=value, count=count) for value, count in choices]
            for name, choices in facets.items()
        },
    )


class Onboarding:
    def __init__(self, invitations: Invitations, limiter: RateLimiter) -> None:
        self._invitations = invitations
        self._limiter = limiter

    def resend_invitation(self, actor: Actor, tenant_id: UUID) -> None:
        """A new owner link; the earlier one stops working. 409 once accepted."""
        self._limiter.count([(INVITATIONS, str(tenant_id))])
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", tenant_id)
            owner = repository.owner_membership(session, tenant_id)
            if owner is None:
                raise AppError(404)
            if owner.accepted_at is not None or owner.status == MembershipStatus.ACTIVE:
                raise AppError(409, message="The owner has already accepted the invitation")
            if owner.status == MembershipStatus.DISABLED:
                repository.invite_owner_again(session, owner.id)
            switch_role(session, DbRole.AUTH)
            self._invitations.send(
                session, user_id=owner.user_id, membership_id=owner.id, tenant_id=tenant_id
            )
            switch_role(session, actor.db.role)
            actor.audit(
                session, "tenant.invitation_resent", "tenant", tenant_id, tenant_id=tenant_id
            )

    def create_tenant(self, actor: Actor, new: NewTenant) -> UUID:
        """The business, its first branch, the invited owner and the invitation, or nothing."""
        with actor.db.transaction() as session:
            if new.plan_id is not None:
                plan = billing.get_plan(session, new.plan_id)
                if plan is None or not plan.active:
                    raise AppError(422, message="Choose a plan from the list")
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
            tenant_id = repository.add_tenant(
                session, name=new.name, address=new.address, phone=new.phone
            )
            repository.add_primary_branch(
                session,
                tenant_id,
                name=new.name,
                city=new.city,
                area=new.area,
                state=new.state,
                postal_code=new.postal_code,
            )
            if new.plan_id is not None:
                billing.assign_plan(session, tenant_id, new.plan_id)
            if new.status == "approved":
                repository.set_approved(session, tenant_id, True)
            membership_id = repository.add_owner_membership(
                session, tenant_id, user_id, new.owner_email
            )
            switch_role(session, DbRole.AUTH)
            self._invitations.send(
                session, user_id=user_id, membership_id=membership_id, tenant_id=tenant_id
            )
            switch_role(session, actor.db.role)
            actor.audit(session, "tenant.created", "tenant", tenant_id, tenant_id=tenant_id)
        return tenant_id

    def update_tenant(
        self, actor: Actor, tenant_id: UUID, changes: TenantChanges
    ) -> ModuleData:
        values = changes.given()
        place = {
            name: values[name]
            for name in ("city", "area", "state", "postal_code")
            if name in values
        }
        details = {name: values[name] for name in ("name", "address", "phone") if name in values}
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", tenant_id)
            stored = repository.tenant(session, tenant_id)
            if stored is None:
                raise AppError(404)
            if details:
                repository.update_details(session, tenant_id, **details)
            if "status" in values:
                repository.set_approved(session, tenant_id, values["status"] == "approved")
            if place:
                if repository.has_primary_branch(session, tenant_id):
                    repository.update_primary_branch(session, tenant_id, **place)
                else:
                    repository.add_primary_branch(
                        session, tenant_id, name=values.get("name", stored.name), **place
                    )
            if "owner_email" in values and values["owner_email"] != (
                stored.owner_email or ""
            ).lower():
                self._change_owner(session, actor, stored, values["owner_email"])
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

    def _change_owner(self, session: Session, actor: Actor, stored, email: str) -> None:
        """Before acceptance only. The old link stops working and a new one is sent."""
        tenant_id = stored.id
        old = repository.owner_membership(session, tenant_id)
        if old is not None and (
            old.accepted_at is not None or old.status == MembershipStatus.ACTIVE
        ):
            raise AppError(409, message="The owner has already accepted the invitation")
        self._limiter.count([(INVITATIONS, str(tenant_id))])
        switch_role(session, DbRole.AUTH)
        user_id = self._invitations.account_for(
            session, email=email, name=stored.owner_name or stored.name
        )
        if user_id is None:
            raise AppError(422, message="This email address cannot be invited")
        switch_role(session, actor.db.role)
        advisory_lock(session, "owner", user_id)
        if repository.works_at_a_business(session, user_id):
            raise AppError(409, message="This email address already works at a business")
        if old is not None:
            # Match acceptance's invitation-before-membership lock order. If
            # acceptance finished while we waited, refuse the correction.
            switch_role(session, DbRole.AUTH)
            self._invitations.withdraw(session, user_id=old.user_id, membership_id=old.id)
            switch_role(session, actor.db.role)
            if not repository.disable_owner(session, old.id):
                raise AppError(409, message="The owner has already accepted the invitation")
        membership_id = repository.owner_membership_of(session, tenant_id, user_id)
        if membership_id is None:
            membership_id = repository.add_owner_membership(session, tenant_id, user_id, email)
        else:
            repository.invite_owner_again(session, membership_id)
        switch_role(session, DbRole.AUTH)
        self._invitations.send(
            session, user_id=user_id, membership_id=membership_id, tenant_id=tenant_id
        )
        switch_role(session, actor.db.role)
        actor.audit(
            session, "tenant.owner_changed", "tenant", tenant_id, tenant_id=tenant_id
        )


def _owner_taken() -> AppError:
    return AppError(409, message="This email address cannot be used for a new salon")
