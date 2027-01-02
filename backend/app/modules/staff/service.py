"""Stylists (design 7.4) and a stylist's own profile (design 7.5)."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.rate_limit import INVITATIONS, RateLimiter
from app.core.schemas import ModuleData, Row
from app.db.models.salon import MembershipStatus
from app.db.roles import DbRole
from app.db.session import advisory_lock, switch_role
from app.modules.identity import repository as accounts
from app.modules.identity.actor import Actor
from app.modules.identity.invitations import Invitations
from app.modules.salons import repository as branches
from app.modules.staff import repository
from app.modules.staff.schemas import NewStylist, ProfileChanges, StylistChanges

# Request field -> column of `salon.stylists`.
_COLUMNS = {"name": "display_name", "specialty": "specialty", "bio": "bio"}


class StylistService:
    def __init__(self, invitations: Invitations, limiter: RateLimiter) -> None:
        self._invitations = invitations
        self._limiter = limiter

    def list_stylists(
        self, actor: Actor, page: Page, branch_id: UUID | None = None
    ) -> ModuleData:
        """A branch login sees its own stylists only: row security hides the others."""
        with actor.db.transaction() as session:
            found = repository.stylists(
                session,
                actor.tenant_id,
                limit=page.limit + 1,
                offset=page.offset,
                branch_id=branch_id,
            )
            rows = self._rows(session, actor, found[: page.limit])
        return ModuleData(rows=rows, next_cursor=page.next_cursor(found))

    def create(self, actor: Actor, new: NewStylist) -> ModuleData:
        """Invites the person. An owner who adds themself is active at once, with no email.

        A deactivated stylist is invited again on the same membership, with a new link.
        """
        self._limiter.count([(INVITATIONS, str(actor.tenant_id))])
        try:
            return self._create(actor, new)
        except IntegrityError as error:
            # A branch login cannot see that another branch already has this person.
            constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint != "memberships_tenant_user_role_key":
                raise
            raise AppError(
                409, message="This person is already one of your stylists"
            ) from error

    def _create(self, actor: Actor, new: NewStylist) -> ModuleData:
        with actor.db.transaction() as session:
            switch_role(session, DbRole.AUTH)
            account = accounts.find_account(session, new.email)
            own = account is not None and account.id == actor.principal.user_id
            if own:
                user_id = account.id
            else:
                user_id = self._invitations.account_for(
                    session, email=new.email, name=new.name
                )
                if user_id is None:
                    raise AppError(422, message="This email address cannot be invited")
            switch_role(session, actor.db.role)

            advisory_lock(session, "catalog", actor.tenant_id)
            branch_id = self._branch_id(session, actor, new.branch)
            held = repository.stylist_membership(session, actor.tenant_id, user_id)
            values = {_COLUMNS[k]: v for k, v in new.given().items() if k in _COLUMNS}
            stylist_id = None
            if held is None:
                membership_id = repository.add_invited_membership(
                    session, actor.tenant_id, user_id, new.email
                )
            elif held.status == MembershipStatus.DISABLED:
                membership_id = held.id
                repository.invite_again(session, actor.tenant_id, membership_id)
                stylist_id = repository.stylist_of_membership(
                    session, actor.tenant_id, membership_id
                )
            else:
                raise AppError(409, message="This person is already one of your stylists")
            if stylist_id is None:
                stylist_id = repository.add_stylist(
                    session, actor.tenant_id, membership_id=membership_id, **values
                )
            else:
                repository.update_stylist(
                    session, actor.tenant_id, stylist_id, active=True, **values
                )
            if branch_id:
                repository.set_branch(session, actor.tenant_id, stylist_id, branch_id)
            if own:
                repository.activate_membership(session, actor.tenant_id, membership_id)
            else:
                switch_role(session, DbRole.AUTH)
                self._invitations.send(
                    session,
                    user_id=user_id,
                    membership_id=membership_id,
                    tenant_id=actor.tenant_id,
                )
                switch_role(session, actor.db.role)
            action = "stylist.added" if held is None else "stylist.invited_again"
            actor.audit(session, action, "stylist", stylist_id)
            return self._one(session, actor, stylist_id)

    def update(self, actor: Actor, stylist_id: UUID, changes: StylistChanges) -> ModuleData:
        given = changes.given()
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", actor.tenant_id)
            stored = repository.stylist(session, actor.tenant_id, stylist_id)
            if stored is None:
                raise AppError(404)
            if "email" in given:
                current = repository.emails(session, [stored.membership_id])
                if given["email"] != current.get(stored.membership_id, "").lower():
                    raise AppError(
                        422,
                        code="email_locked",
                        message="The email address of a stylist cannot be changed",
                    )
            values = {_COLUMNS[k]: v for k, v in given.items() if k in _COLUMNS}
            if values:
                repository.update_stylist(session, actor.tenant_id, stylist_id, **values)
            if "branch" in given:
                current = repository.branch_of(session, actor.tenant_id, stylist_id)
                branch_id = self._branch_id(session, actor, given["branch"], current=current)
                repository.set_branch(session, actor.tenant_id, stylist_id, branch_id)
            if values or "branch" in given:
                actor.audit(session, "stylist.updated", "stylist", stylist_id)
            if "status" in given and stored.active:
                self._deactivate(session, actor, stylist_id, stored.membership_id)
                actor.audit(session, "stylist.deactivated", "stylist", stylist_id)
            return self._one(session, actor, stylist_id)

    def resend_invitation(self, actor: Actor, stylist_id: UUID) -> None:
        """A new link for a stylist who is still invited; the earlier one stops working."""
        self._limiter.count([(INVITATIONS, str(actor.tenant_id))])
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", actor.tenant_id)
            stored = repository.stylist(session, actor.tenant_id, stylist_id)
            if stored is None:
                raise AppError(404)
            if not stored.active or stored.status != MembershipStatus.INVITED:
                raise AppError(409, message="This stylist is not waiting for an invitation")
            held = repository.membership(session, actor.tenant_id, stored.membership_id)
            switch_role(session, DbRole.AUTH)
            self._invitations.send(
                session,
                user_id=held.user_id,
                membership_id=stored.membership_id,
                tenant_id=actor.tenant_id,
            )
            switch_role(session, actor.db.role)
            actor.audit(session, "stylist.invitation_resent", "stylist", stylist_id)

    def _deactivate(
        self, session: Session, actor: Actor, stylist_id: UUID, membership_id: UUID
    ) -> None:
        """A trigger disables the stylist membership with the stylist. An owner keeps the
        owner membership and its sessions.
        """
        held = repository.membership(session, actor.tenant_id, membership_id)
        switch_role(session, DbRole.AUTH)
        # Acceptance locks the invitation before the membership. The trigger below
        # changes the membership, so withdraw the link first.
        self._invitations.withdraw(session, user_id=held.user_id, membership_id=membership_id)
        switch_role(session, actor.db.role)
        repository.update_stylist(session, actor.tenant_id, stylist_id, active=False)
        switch_role(session, DbRole.AUTH)
        accounts.revoke_membership_sessions(session, membership_id)
        switch_role(session, actor.db.role)

    def _branch_id(
        self, session: Session, actor: Actor, name: str | None, *, current: UUID | None = None
    ) -> UUID | None:
        """None only for a business without any branch. An inactive branch takes nobody new."""
        if name is None:
            if actor.principal.branch_id:
                return actor.principal.branch_id
            primary = branches.primary_branch(session, actor.tenant_id)
            return primary and primary.id
        branch = branches.branch_named(session, actor.tenant_id, name)
        if branch is None or (not branch.active and branch.id != current):
            raise AppError(422, message="Unknown branch")
        return branch.id

    def _rows(self, session: Session, actor: Actor, found) -> list[Row]:
        names = repository.branch_names(session, actor.tenant_id, [s.id for s in found])
        emails = repository.emails(session, [s.membership_id for s in found])
        return [
            Row(
                id=str(s.id),
                values={
                    "name": s.display_name,
                    "email": emails.get(s.membership_id, ""),
                    "branch": names.get(s.id, ""),
                    "specialty": s.specialty,
                    "bio": s.bio,
                    "status": s.status if s.active else "disabled",
                },
            )
            for s in found
        ]

    def _one(self, session: Session, actor: Actor, stylist_id: UUID) -> ModuleData:
        found = repository.stylist(session, actor.tenant_id, stylist_id)
        return ModuleData(rows=self._rows(session, actor, [found]))


def _profile(session: Session, actor: Actor) -> ModuleData:
    own = repository.profile(session, actor.tenant_id, actor.principal.stylist_id)
    if own is None:
        raise AppError(404)
    return ModuleData(
        rows=[Row(id=str(own.id), values={"name": own.display_name, "phone": own.phone})]
    )


def get_profile(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        return _profile(session, actor)


def update_profile(actor: Actor, profile_id: UUID, changes: ProfileChanges) -> ModuleData:
    """This salon's record of the stylist only; the account is not changed."""
    stylist_id = actor.principal.stylist_id
    if profile_id != stylist_id:
        raise AppError(404)
    values = changes.given()
    if "name" in values:
        values["display_name"] = values.pop("name")
    with actor.db.transaction() as session:
        if values:
            repository.update_stylist(session, actor.tenant_id, stylist_id, **values)
            actor.audit(session, "stylist.profile_updated", "stylist", stylist_id)
        return _profile(session, actor)
