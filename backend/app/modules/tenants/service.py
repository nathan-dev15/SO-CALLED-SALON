"""Creating, listing, approving and inviting salons (design 8, F4)."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.rate_limit import INVITATIONS, RateLimiter
from app.core.schemas import Choice, FilteredList, ModuleData, Row
from app.core.security import hash_password, temporary_password
from app.db.models.salon import MembershipStatus
from app.db.roles import DbRole
from app.db.session import advisory_lock, switch_role
from app.modules.billing import repository as billing
from app.modules.identity import repository as identity
from app.modules.identity.actor import Actor
from app.modules.identity.email_codes import EmailCodes
from app.modules.identity.invitations import Invitations
from app.modules.tenants import repository
from app.modules.tenants.schemas import NewTenant, TenantAccess, TenantChanges

TEMPORARY_PASSWORD_LIFETIME = timedelta(hours=72)
LOGIN_PATH = "/partner/login"


def _state(found) -> str:
    """Same order as the admin status endpoint: closed, rejected, suspended, then approval."""
    if getattr(found, "closed_at", None) is not None:
        return "closed"
    if getattr(found, "rejected_at", None) is not None:
        return "rejected"
    if getattr(found, "subscription_status", None) == "suspended":
        return "suspended"
    return "approved" if found.approved_at else "pending"


def _owner_status(found) -> str:
    if found.owner_status != "active":
        return "invited"
    return "temporary" if getattr(found, "owner_temporary", False) else "active"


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
            "category_id": str(getattr(found, "category_id", None) or ""),
            "category": getattr(found, "category_name", None) or "",
            "owner_status": _owner_status(found),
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
    def __init__(
        self,
        invitations: Invitations,
        limiter: RateLimiter,
        email_codes: EmailCodes,
        web_base_url: str | None,
    ) -> None:
        self._invitations = invitations
        self._limiter = limiter
        self._email_codes = email_codes
        self._web_base_url = web_base_url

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

    def create_tenant(self, actor: Actor, new: NewTenant) -> TenantAccess:
        """The business, its first branch and an owner who can sign in, or nothing.

        An owner who already has a password on a verified account keeps it. Anyone else gets a
        temporary one: a password set before the address was proven may be a stranger's.
        """
        login_url = self._login_url()
        password = temporary_password()
        password_hash = hash_password(password)  # outside the transaction: Argon2 is slow
        with actor.db.transaction() as session:
            if new.plan_id is not None:
                plan = billing.get_plan(session, new.plan_id)
                if plan is None or not plan.active:
                    raise AppError(422, message="Choose a plan from the list")
            if not repository.category_is_active(session, new.category_id):
                raise AppError(422, message="Choose a category from the list")
            switch_role(session, DbRole.AUTH)
            user_id = self._email_codes.verified_account(
                session,
                code_id=new.email_code_id,
                email=new.owner_email,
                requested_by=actor.principal.user_id,
            )
            account = identity.find_account(session, new.owner_email)
            if self._invitations.account_for(
                session, email=new.owner_email, name=new.owner_name
            ) != user_id:
                raise _owner_taken()
            if not account.verified:
                # The account was made when the code was asked for, with the name typed then.
                identity.set_name(session, user_id, new.owner_name)
            switch_role(session, actor.db.role)
            # Two requests for one address must not both see it free.
            advisory_lock(session, "owner", user_id)
            if repository.works_at_a_business(session, user_id):
                raise _owner_taken()
            tenant_id = repository.add_tenant(
                session,
                name=new.name,
                address=new.address,
                phone=new.phone,
                category_id=new.category_id,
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
            keeps = account.verified and account.password_hash is not None
            if not keeps:
                identity.set_temporary_password(
                    session, user_id, password_hash, TEMPORARY_PASSWORD_LIFETIME
                )
                identity.revoke_all_sessions(session, user_id)
            identity.mark_email_verified(session, user_id)
            identity.activate_account(session, user_id)
            if not identity.activate_new_owner(session, membership_id):
                raise _owner_taken()  # a disabled account
            switch_role(session, actor.db.role)
            actor.audit(session, "tenant.created", "tenant", tenant_id, tenant_id=tenant_id)
        return TenantAccess(
            id=str(tenant_id),
            login_url=login_url,
            temporary_password=None if keeps else password,
        )

    def new_temporary_password(self, actor: Actor, tenant_id: UUID) -> TenantAccess:
        """For an owner who has not set their own yet; the earlier one stops working."""
        login_url = self._login_url()
        self._limiter.count([(INVITATIONS, str(tenant_id))])
        password = temporary_password()
        password_hash = hash_password(password)
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", tenant_id)
            owner = repository.owner_membership(session, tenant_id)
            if owner is None:
                raise AppError(404)
            switch_role(session, DbRole.AUTH)
            if not identity.has_temporary_password(session, owner.user_id):
                raise AppError(409, message="The owner has their own password")
            identity.set_temporary_password(
                session, owner.user_id, password_hash, TEMPORARY_PASSWORD_LIFETIME
            )
            identity.revoke_all_sessions(session, owner.user_id)
            switch_role(session, actor.db.role)
            actor.audit(
                session,
                "tenant.temporary_password_issued",
                "tenant",
                tenant_id,
                tenant_id=tenant_id,
            )
        return TenantAccess(
            id=str(tenant_id), login_url=login_url, temporary_password=password
        )

    def _login_url(self) -> str:
        if not self._web_base_url:
            raise AppError(503)
        return self._web_base_url.rstrip("/") + LOGIN_PATH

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
            if "category_id" in values and str(values["category_id"]) != str(
                getattr(stored, "category_id", None)
            ):
                if not repository.category_is_active(session, values["category_id"]):
                    raise AppError(422, message="Choose a category from the list")
                repository.update_details(
                    session, tenant_id, category_id=values["category_id"]
                )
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
