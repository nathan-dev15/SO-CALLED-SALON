"""Stylist and owner invitations and salon onboarding, with fake tokens and repositories."""

from datetime import UTC, datetime
from types import SimpleNamespace as Found
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.api.services import Services
from app.core.errors import AppError
from app.core.paging import Page
from app.core.permissions import Role
from app.core.security import verify_password
from app.db.models.identity import TokenKind
from app.db.models.messaging import EmailKind
from app.db.roles import DbRole
from app.modules.identity import actor as actor_module
from app.modules.identity import invitations as invitations_module
from app.modules.identity.invitations import Invitations
from app.modules.identity.repository import Account
from app.modules.staff import service as staff
from app.modules.staff.schemas import NewStylist, ProfileChanges, StylistChanges
from app.modules.staff.service import StylistService
from app.modules.tenants import service as tenants
from app.modules.tenants.schemas import NewTenant, TenantChanges
from tests.unit.fakes import Limiter, Tokens, actor, switching

WHEN = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)


@pytest.fixture
def accounts(monkeypatch):
    """Accounts by email, the Super Admin ids and the queued emails."""
    state = Found(by_email={}, admins=set(), emails=[])
    repository = invitations_module.repository

    def add(session, *, email, name):
        assert session.role is DbRole.AUTH
        user_id = uuid4()
        state.by_email[email] = Account(user_id, "invited", False, None)
        return user_id

    monkeypatch.setattr(
        repository, "find_account", lambda s, email: state.by_email.get(email)
    )
    monkeypatch.setattr(repository, "add_invited_account", add)
    monkeypatch.setattr(
        invitations_module, "is_platform_admin", lambda s, user: user in state.admins
    )
    monkeypatch.setattr(
        invitations_module, "enqueue_email", lambda s, **mail: state.emails.append(mail)
    )
    return state


@pytest.fixture
def team(monkeypatch, accounts):
    """An in-memory version of the stylist tables of one salon with one branch."""
    locks = switching(monkeypatch, staff)
    primary = Found(id=uuid4(), name="Adyar")
    stylists: dict = {}
    memberships: dict = {}
    branch_of: dict = {}
    repository = staff.repository

    def add_membership(session, tenant_id, user_id, email):
        assert session.role is DbRole.TENANT
        membership_id = uuid4()
        memberships[membership_id] = Found(user_id=user_id, status="invited", email=email)
        return membership_id

    def held(session, tenant_id, user_id):
        for membership_id, row in memberships.items():
            if row.user_id == user_id:
                return Found(id=membership_id, status=row.status)
        return None

    def add_stylist(session, tenant_id, **values):
        stylist_id = uuid4()
        defaults = {"specialty": "", "bio": "", "phone": "", "active": True}
        stylists[stylist_id] = Found(id=stylist_id, **defaults | values)
        return stylist_id

    def update_stylist(session, tenant_id, stylist_id, **values):
        row = stylists[stylist_id]
        vars(row).update(values)
        if values.get("active") is False:  # what the database trigger does
            memberships[row.membership_id].status = "disabled"

    def get(session, tenant_id, stylist_id):
        row = stylists.get(stylist_id)
        if row is None:
            return None
        return Found(**vars(row), status=memberships[row.membership_id].status)

    monkeypatch.setattr(repository, "stylist_membership", held)
    monkeypatch.setattr(repository, "membership", lambda s, t, i: memberships[i])
    revoked, deleted = [], []
    monkeypatch.setattr(
        invitations_module.repository,
        "revoke_membership_sessions",
        lambda s, i: revoked.append((i, s.role)),
    )
    monkeypatch.setattr(
        invitations_module.repository,
        "delete_unused_invitations",
        lambda s, i: deleted.append(i),
    )
    monkeypatch.setattr(invitations_module, "advisory_lock", lambda s, n, k: None)
    monkeypatch.setattr(
        repository,
        "stylist_of_membership",
        lambda s, t, membership_id: next(
            (i for i, row in stylists.items() if row.membership_id == membership_id), None
        ),
    )
    monkeypatch.setattr(
        repository,
        "invite_again",
        lambda s, t, membership_id: setattr(memberships[membership_id], "status", "invited"),
    )
    monkeypatch.setattr(
        repository,
        "emails",
        lambda s, ids: {i: memberships[i].email for i in ids if i in memberships},
    )
    monkeypatch.setattr(repository, "add_invited_membership", add_membership)
    monkeypatch.setattr(repository, "add_stylist", add_stylist)
    monkeypatch.setattr(repository, "stylist", get)
    monkeypatch.setattr(repository, "profile", lambda s, t, i: stylists.get(i))
    monkeypatch.setattr(repository, "update_stylist", update_stylist)
    monkeypatch.setattr(
        repository,
        "activate_membership",
        lambda s, t, membership_id: setattr(memberships[membership_id], "status", "active"),
    )
    monkeypatch.setattr(
        repository,
        "set_branch",
        lambda s, t, stylist_id, branch_id: branch_of.update({stylist_id: branch_id}),
    )
    monkeypatch.setattr(
        repository,
        "branch_names",
        lambda s, t, ids: {i: primary.name for i in ids if i in branch_of},
    )
    monkeypatch.setattr(staff.branches, "primary_branch", lambda s, t: primary)
    monkeypatch.setattr(
        staff.branches, "branch_named", lambda s, t, name: primary if name == "Adyar" else None
    )

    tokens, limiter = Tokens(), Limiter()
    return Found(
        service=StylistService(Invitations(tokens), limiter),
        tokens=tokens,
        limiter=limiter,
        stylists=stylists,
        memberships=memberships,
        accounts=accounts,
        locks=locks,
        primary=primary,
        branch_of=branch_of,
        revoked=revoked,
        deleted=deleted,
    )


ASHA = NewStylist(name="Asha", email="Asha@Example.Test")


def test_a_new_stylist_is_invited_with_one_email_for_the_new_token(team):
    owner = actor()

    response = team.service.create(owner, ASHA)

    [row] = response.rows
    assert row.values == {
        "name": "Asha",
        "email": "asha@example.test",
        "branch": "Adyar",
        "specialty": "",
        "bio": "",
        "status": "invited",
    }
    [(membership_id, membership)] = team.memberships.items()
    [token] = team.tokens.issued
    assert token["kind"] is TokenKind.INVITATION
    assert (token["user_id"], token["membership_id"]) == (membership.user_id, membership_id)
    assert token["db_role"] is DbRole.AUTH
    assert team.accounts.emails == [
        {
            "kind": EmailKind.INVITATION,
            "event_id": token["id"],
            "user_id": membership.user_id,
            "tenant_id": owner.tenant_id,
            "token_id": token["id"],
        }
    ]
    assert team.limiter.counted == [("invitation.tenant", str(owner.tenant_id))]
    assert [e[0] for e in owner.events] == ["stylist.added"]
    assert owner.db.committed == 1  # one transaction, all or nothing


def test_an_owner_who_adds_themself_is_active_at_once_without_a_link(team):
    owner = actor()
    team.accounts.by_email["asha@example.test"] = Account(
        owner.principal.user_id, "active", True, "hash"
    )
    [row] = team.service.create(owner, ASHA).rows

    assert (row.values["status"], row.values["email"]) == ("active", "asha@example.test")
    assert team.tokens.issued == [] and team.accounts.emails == []


def test_a_super_admin_is_not_added_and_no_token_is_issued(team):
    user_id = uuid4()
    team.accounts.by_email["asha@example.test"] = Account(user_id, "active", True, "h")
    team.accounts.admins.add(user_id)
    owner = actor()

    with pytest.raises(AppError) as refused:
        team.service.create(owner, ASHA)

    assert refused.value.status_code == 422
    assert team.stylists == {} and team.memberships == {} and team.tokens.issued == []
    assert owner.db.rolled_back == 1


def test_a_disabled_stylist_is_invited_again_on_the_same_membership(team):
    owner = actor()
    [first] = team.service.create(owner, ASHA).rows
    [(membership_id, membership)] = team.memberships.items()
    [stylist] = team.stylists.values()
    membership.status, stylist.active = "disabled", False

    [again] = team.service.create(
        owner, NewStylist(name="Asha R", email="asha@example.test")
    ).rows

    assert again.id == first.id
    assert (again.values["name"], again.values["status"]) == ("Asha R", "invited")
    assert list(team.memberships) == [membership_id] and len(team.stylists) == 1
    assert [t["membership_id"] for t in team.tokens.issued] == [membership_id] * 2
    assert len(team.accounts.emails) == 2
    assert team.accounts.emails[1]["tenant_id"] == owner.tenant_id
    assert [e[0] for e in owner.events] == ["stylist.added", "stylist.invited_again"]
    assert owner.db.committed == 2


def test_the_same_person_twice_is_409_and_sends_one_email(team):
    owner = actor()
    team.service.create(owner, ASHA)
    with pytest.raises(AppError) as refused:
        team.service.create(owner, ASHA)
    assert refused.value.status_code == 409
    assert len(team.accounts.emails) == 1


def test_an_unknown_branch_is_422(team):
    with pytest.raises(AppError) as refused:
        team.service.create(actor(), ASHA.model_copy(update={"branch": "Nowhere"}))
    assert refused.value.status_code == 422


def test_an_unchanged_email_is_accepted_and_a_changed_one_is_not(team):
    owner = actor()
    [row] = team.service.create(owner, ASHA).rows
    [membership] = team.memberships.values()
    membership.status = "active"
    stylist_id = next(iter(team.stylists))

    [updated] = team.service.update(
        owner,
        stylist_id,
        StylistChanges(name="Asha R", email="ASHA@example.test", bio="Colour"),
    ).rows
    assert (updated.values["name"], updated.values["bio"]) == ("Asha R", "Colour")

    with pytest.raises(AppError) as refused:
        team.service.update(owner, stylist_id, StylistChanges(email="other@example.test"))
    assert (refused.value.status_code, refused.value.code) == (422, "email_locked")
    assert len(team.accounts.emails) == 1
    assert updated.id == row.id


def test_an_unknown_stylist_is_404(team):
    with pytest.raises(AppError) as refused:
        team.service.update(actor(), uuid4(), StylistChanges(name="X"))
    assert refused.value.status_code == 404


def test_the_list_shows_a_deactivated_stylist_as_disabled(team, monkeypatch):
    owner = actor()
    team.service.create(owner, ASHA)
    [stylist] = team.stylists.values()
    stylist.active = False
    listed = Found(**vars(stylist), status="active")
    monkeypatch.setattr(
        staff.repository, "stylists", lambda s, t, **options: [listed]
    )

    data = team.service.list_stylists(owner, Page())

    assert data.rows[0].values["status"] == "disabled"
    assert data.next_cursor is None


def test_a_stylist_edits_only_their_own_profile(team):
    owner = actor()
    team.service.create(owner, ASHA)
    stylist_id = next(iter(team.stylists))
    me = actor(Role.STYLIST, tenant_id=owner.tenant_id, stylist_id=stylist_id)

    [row] = staff.update_profile(me, stylist_id, ProfileChanges(name="Ash", phone="98")).rows

    assert row.values == {"name": "Ash", "phone": "98"}
    with pytest.raises(AppError) as refused:
        staff.update_profile(me, uuid4(), ProfileChanges(name="x"))
    assert refused.value.status_code == 404


@pytest.mark.parametrize("status", ["invited", "active"])
def test_deactivating_disables_the_stylist_and_ends_their_sessions(team, monkeypatch, status):
    owner = actor()
    [row] = team.service.create(owner, ASHA).rows
    [(membership_id, membership)] = team.memberships.items()
    membership.status = status
    stylist_id = next(iter(team.stylists))
    delete = invitations_module.repository.delete_unused_invitations

    def withdraw(session, target):
        assert session.role is DbRole.AUTH
        assert membership.status == status
        delete(session, target)

    monkeypatch.setattr(invitations_module.repository, "delete_unused_invitations", withdraw)

    for _ in range(2):  # the second time changes nothing
        [updated] = team.service.update(
            owner, stylist_id, StylistChanges(status="disabled")
        ).rows

    assert (updated.id, updated.values["status"]) == (row.id, "disabled")
    assert membership.status == "disabled"
    assert team.revoked == [(membership_id, DbRole.AUTH)]
    assert team.deleted == [membership_id]
    assert [e[0] for e in owner.events] == ["stylist.added", "stylist.deactivated"]


def test_resending_gives_an_invited_stylist_a_new_link(team):
    owner = actor()
    team.service.create(owner, ASHA)
    [membership_id] = team.memberships
    stylist_id = next(iter(team.stylists))

    team.service.resend_invitation(owner, stylist_id)

    assert [t["membership_id"] for t in team.tokens.issued] == [membership_id] * 2
    assert team.accounts.emails[1]["tenant_id"] == owner.tenant_id
    assert team.limiter.counted[-1] == ("invitation.tenant", str(owner.tenant_id))
    assert owner.events[-1][0] == "stylist.invitation_resent"


@pytest.mark.parametrize(
    ("case", "status"), [("unknown", 404), ("accepted", 409), ("disabled", 409)]
)
def test_a_refused_stylist_resend_issues_no_token(team, case, status):
    owner = actor()
    team.service.create(owner, ASHA)
    [membership] = team.memberships.values()
    stylist_id = next(iter(team.stylists))
    if case == "accepted":
        membership.status = "active"
    elif case == "disabled":
        team.service.update(owner, stylist_id, StylistChanges(status="disabled"))

    with pytest.raises(AppError) as refused:
        team.service.resend_invitation(owner, uuid4() if case == "unknown" else stylist_id)

    assert refused.value.status_code == status
    assert len(team.tokens.issued) == 1


# Salons, as the Super Admin


@pytest.fixture
def salons(monkeypatch, accounts):
    locks = switching(monkeypatch, tenants)
    state = Found(
        tenants={},
        branches={},
        owners={},
        memberships={},
        history=[],
        deleted=[],
        accounts=accounts,
        locks=locks,
        names={},
    )
    repository = tenants.repository

    def add_tenant(session, *, name, address="", phone="", category_id=None):
        assert session.role is DbRole.PLATFORM
        tenant_id = uuid4()
        state.tenants[tenant_id] = {
            "name": name, "address": address, "phone": phone,
            "approved_at": None, "created_at": WHEN,
        }
        return tenant_id

    def add_owner(session, tenant_id, user_id, email):
        state.owners[tenant_id] = user_id
        state.memberships[tenant_id] = Found(
            id=uuid4(), user_id=user_id, status="invited", accepted_at=None, email=email
        )
        state.history.append((tenant_id, state.memberships[tenant_id]))
        return state.memberships[tenant_id].id

    def by_id(membership_id):
        return next(m for _, m in state.history if m.id == membership_id)

    def held_by(session, tenant_id, user_id):
        return next(
            (m.id for t, m in state.history if t == tenant_id and m.user_id == user_id), None
        )

    def invite_again(session, membership_id):
        by_id(membership_id).status = "invited"
        tenant_id = next(t for t, m in state.history if m.id == membership_id)
        state.memberships[tenant_id] = by_id(membership_id)

    def disable_owner(session, membership_id):
        assert session.role is DbRole.PLATFORM
        membership = by_id(membership_id)
        if membership.accepted_at is not None or membership.status == "active":
            return False
        membership.status = "disabled"
        return True

    def get(session, tenant_id):
        if tenant_id not in state.tenants:
            return None
        branch = state.branches.get(tenant_id, {"city": None, "area": None})
        owner = state.memberships.get(tenant_id)
        return Found(
            id=tenant_id,
            owner_name="Priya",
            owner_email=owner.email if owner else "priya@example.test",
            owner_status="invited",
            plan_name=None,
            **state.tenants[tenant_id],
            city=branch["city"],
            area=branch["area"],
            state=branch.get("state"),
            postal_code=branch.get("postal_code"),
        )

    def activate(session, membership_id):
        assert session.role is DbRole.AUTH
        membership = by_id(membership_id)
        membership.status, membership.accepted_at = "active", "now"
        return True

    identity = tenants.identity
    monkeypatch.setattr(identity, "set_temporary_password", lambda s, u, h, t: None)
    monkeypatch.setattr(identity, "set_name", lambda s, u, name: state.names.update({u: name}))
    monkeypatch.setattr(identity, "revoke_all_sessions", lambda s, u: None)
    monkeypatch.setattr(identity, "mark_email_verified", lambda s, u: None)
    monkeypatch.setattr(identity, "activate_account", lambda s, u: None)
    monkeypatch.setattr(identity, "activate_new_owner", activate)
    monkeypatch.setattr(repository, "category_is_active", lambda s, c: c == NEW.category_id)

    monkeypatch.setattr(
        repository,
        "works_at_a_business",
        lambda s, u: any(m.user_id == u and m.status != "disabled" for _, m in state.history),
    )
    monkeypatch.setattr(repository, "owner_membership_of", held_by)
    monkeypatch.setattr(repository, "disable_owner", disable_owner)
    monkeypatch.setattr(
        invitations_module.repository,
        "delete_unused_invitations",
        lambda s, i: state.deleted.append(i),
    )
    monkeypatch.setattr(invitations_module, "advisory_lock", lambda s, n, k: None)
    monkeypatch.setattr(repository, "add_tenant", add_tenant)
    monkeypatch.setattr(
        repository,
        "add_primary_branch",
        lambda s, t, **v: state.branches.update({t: v}),
    )
    monkeypatch.setattr(repository, "add_owner_membership", add_owner)
    monkeypatch.setattr(
        repository, "owner_membership", lambda s, t: state.memberships.get(t)
    )
    monkeypatch.setattr(repository, "invite_owner_again", invite_again)
    monkeypatch.setattr(repository, "tenant", get)
    monkeypatch.setattr(
        repository, "update_details", lambda s, t, **v: state.tenants[t].update(v)
    )
    monkeypatch.setattr(
        repository,
        "set_approved",
        lambda s, t, yes: state.tenants[t].update(approved_at="now" if yes else None),
    )
    monkeypatch.setattr(repository, "has_primary_branch", lambda s, t: t in state.branches)
    monkeypatch.setattr(
        repository, "update_primary_branch", lambda s, t, **v: state.branches[t].update(v)
    )
    return state


class Codes:
    """In place of `EmailCodes`: the address counts as verified when its account exists."""

    def __init__(self, accounts):
        self.accounts = accounts

    def verified_account(self, session, *, code_id, email, requested_by):
        assert session.role is DbRole.AUTH
        if email not in self.accounts.by_email:
            user_id = uuid4()
            self.accounts.by_email[email] = Account(user_id, "invited", False, None)
        return self.accounts.by_email[email].id


def _onboarding(salons, tokens=None, limiter=None):
    return tenants.Onboarding(
        Invitations(tokens or Tokens()),
        limiter or Limiter(),
        Codes(salons.accounts),
        "https://salon.example/",
    )


def _create(service, admin, salons, new=None):
    """A tenant whose owner is still invited, as those made before release 1 are."""
    access = service.create_tenant(admin, new or NEW)
    tenant_id = UUID(access.id)
    membership = salons.memberships[tenant_id]
    membership.status, membership.accepted_at = "invited", None
    return tenant_id


NEW = NewTenant(
    name="Studio",
    owner_name="Priya",
    owner_email="priya@example.test",
    city="Chennai",
    category_id=uuid4(),
    email_code_id=uuid4(),
)


def test_creating_a_salon_hands_its_owner_a_temporary_password(salons, monkeypatch):
    admin = actor(Role.SUPER_ADMIN)
    tokens = Tokens()
    stored = []
    monkeypatch.setattr(
        tenants.identity, "set_temporary_password", lambda s, u, h, t: stored.append((u, h, t))
    )

    access = _onboarding(salons, tokens).create_tenant(admin, NEW)

    tenant_id = UUID(access.id)
    assert salons.tenants[tenant_id] == {
        "name": "Studio", "address": "", "phone": "", "approved_at": None, "created_at": WHEN
    }
    assert salons.branches[tenant_id] == {
        "name": "Studio", "city": "Chennai", "area": "", "state": "", "postal_code": "",
    }
    assert access.login_url == "https://salon.example/partner/login"
    [(user_id, hashed, lifetime)] = stored
    assert user_id == salons.owners[tenant_id] and lifetime.total_seconds() == 72 * 3600
    assert verify_password(access.temporary_password, hashed)
    assert len(access.temporary_password) == 16
    assert not set("0O1lI") & set(access.temporary_password)
    assert salons.memberships[tenant_id].status == "active"
    assert tokens.issued == [] and salons.accounts.emails == []
    assert salons.names == {user_id: NEW.owner_name}  # not proven before, so the form wins
    assert [(e[0], e[2]) for e in admin.events] == [("tenant.created", tenant_id)]
    assert access.temporary_password not in repr(admin.events)
    assert admin.db.committed == 1


def test_an_owner_with_a_proven_password_keeps_it(salons, monkeypatch):
    salons.accounts.by_email["priya@example.test"] = Account(uuid4(), "active", True, "h")
    monkeypatch.setattr(
        tenants.identity, "set_temporary_password", lambda *a: pytest.fail("password replaced")
    )
    access = _onboarding(salons).create_tenant(actor(Role.SUPER_ADMIN), NEW)
    assert access.temporary_password is None
    assert salons.names == {}  # an account already in use keeps its name


def test_a_password_set_before_the_address_was_proven_is_replaced(salons, monkeypatch):
    salons.accounts.by_email["priya@example.test"] = Account(uuid4(), "active", False, "h")
    replaced = []
    monkeypatch.setattr(
        tenants.identity, "set_temporary_password", lambda s, u, h, t: replaced.append(u)
    )
    access = _onboarding(salons).create_tenant(actor(Role.SUPER_ADMIN), NEW)
    assert access.temporary_password and len(replaced) == 1


def test_an_unknown_or_inactive_category_is_refused(salons):
    new = NEW.model_copy(update={"category_id": uuid4()})
    with pytest.raises(AppError) as refused:
        _onboarding(salons).create_tenant(actor(Role.SUPER_ADMIN), new)
    assert refused.value.status_code == 422 and salons.tenants == {}


@pytest.mark.parametrize("has_temporary", [True, False])
def test_a_new_temporary_password_only_before_the_owner_set_one(
    salons, monkeypatch, has_temporary
):
    admin, limiter = actor(Role.SUPER_ADMIN), Limiter()
    service = _onboarding(salons, limiter=limiter)
    tenant_id = UUID(service.create_tenant(admin, NEW).id)
    monkeypatch.setattr(
        tenants.identity, "has_temporary_password", lambda s, u: has_temporary
    )
    if not has_temporary:
        with pytest.raises(AppError) as refused:
            service.new_temporary_password(admin, tenant_id)
        assert refused.value.status_code == 409
        return
    access = service.new_temporary_password(admin, tenant_id)
    assert len(access.temporary_password) == 16
    assert limiter.counted == [("invitation.tenant", str(tenant_id))]
    assert admin.events[-1][0] == "tenant.temporary_password_issued"
    with pytest.raises(AppError) as unknown:
        service.new_temporary_password(admin, uuid4())
    assert unknown.value.status_code == 404


@pytest.mark.parametrize("case", ["already at a business", "super admin"])
def test_an_email_that_cannot_own_a_new_salon_is_409(salons, case):
    service = _onboarding(salons)
    if case == "super admin":
        user_id = uuid4()
        salons.accounts.by_email["priya@example.test"] = Account(user_id, "active", True, "h")
        salons.accounts.admins.add(user_id)
    else:
        service.create_tenant(actor(Role.SUPER_ADMIN), NEW)
    before = len(salons.tenants)

    with pytest.raises(AppError) as refused:
        service.create_tenant(actor(Role.SUPER_ADMIN), NEW)

    assert refused.value.status_code == 409
    assert len(salons.tenants) == before


def test_resending_replaces_the_owner_link(salons):
    admin, tokens, limiter = actor(Role.SUPER_ADMIN), Tokens(), Limiter()
    service = _onboarding(salons, tokens, limiter)
    tenant_id = _create(service, admin, salons)

    service.resend_invitation(admin, tenant_id)

    membership = salons.memberships[tenant_id]
    assert [t["membership_id"] for t in tokens.issued] == [membership.id]
    assert [m["tenant_id"] for m in salons.accounts.emails] == [tenant_id]
    assert limiter.counted == [("invitation.tenant", str(tenant_id))]
    assert admin.events[-1][:3] == ("tenant.invitation_resent", tenant_id, tenant_id)
    assert admin.db.committed == 2


def test_resending_to_a_disabled_owner_who_never_accepted_invites_them_again(salons):
    admin = actor(Role.SUPER_ADMIN)
    service = _onboarding(salons)
    tenant_id = _create(service, admin, salons)
    salons.memberships[tenant_id].status = "disabled"

    service.resend_invitation(admin, tenant_id)

    assert salons.memberships[tenant_id].status == "invited"


@pytest.mark.parametrize(
    ("case", "status"),
    [("unknown", 404), ("active", 409), ("accepted then disabled", 409), ("super admin", 422)],
)
def test_a_refused_resend_issues_no_token(salons, case, status):
    admin, tokens = actor(Role.SUPER_ADMIN), Tokens()
    service = _onboarding(salons, tokens)
    tenant_id = _create(service, admin, salons)
    membership = salons.memberships[tenant_id]
    if case == "active":
        membership.status, membership.accepted_at = "active", "then"
    elif case == "accepted then disabled":
        membership.status, membership.accepted_at = "disabled", "then"
    elif case == "super admin":
        salons.accounts.admins.add(membership.user_id)

    with pytest.raises(AppError) as refused:
        service.resend_invitation(admin, uuid4() if case == "unknown" else tenant_id)

    assert refused.value.status_code == status
    assert tokens.issued == []
    assert admin.db.rolled_back == 1


def test_a_full_invitation_limit_stops_a_resend(salons):
    admin = actor(Role.SUPER_ADMIN)
    with pytest.raises(AppError) as refused:
        _onboarding(salons, limiter=Limiter(refuse="invitation.tenant")).resend_invitation(
            admin, uuid4()
        )
    assert refused.value.status_code == 429
    assert admin.db.opened == []


def test_approval_and_withdrawal_change_only_what_was_sent(salons):
    admin = actor(Role.SUPER_ADMIN)
    tenant_id = _create(_onboarding(salons), admin, salons)

    approve = TenantChanges(status="approved")
    [row] = _onboarding(salons).update_tenant(admin, tenant_id, approve).rows
    assert row.values == {
        "name": "Studio",
        "owner_name": "Priya",
        "owner_email": "priya@example.test",
        "city": "Chennai",
        "area": "",
        "address": "",
        "phone": "",
        "state": "",
        "postal_code": "",
        "status": "approved",
        "owner_status": "invited",
        "plan": "",
        "category_id": "",
        "category": "",
        "created_at": WHEN.isoformat(),
    }
    assert admin.events[-1] == ("tenant.updated", tenant_id, tenant_id, {"status": "approved"})

    [row] = _onboarding(salons).update_tenant(
        admin, tenant_id, TenantChanges(status="pending", area="Adyar")
    ).rows
    assert (row.values["status"], row.values["area"], row.values["city"]) == (
        "pending",
        "Adyar",
        "Chennai",
    )


def test_an_unknown_salon_is_404(salons):
    with pytest.raises(AppError) as refused:
        _onboarding(salons).update_tenant(actor(Role.SUPER_ADMIN), uuid4(), TenantChanges(name="X"))
    assert refused.value.status_code == 404


def test_changing_the_owner_email_replaces_the_membership_and_the_link(salons, monkeypatch):
    admin, tokens, limiter = actor(Role.SUPER_ADMIN), Tokens(), Limiter()
    service = _onboarding(salons, tokens, limiter)
    tenant_id = _create(service, admin, salons)
    old = salons.memberships[tenant_id]
    delete = invitations_module.repository.delete_unused_invitations

    def withdraw(session, membership_id):
        assert session.role is DbRole.AUTH
        assert salons.memberships[tenant_id].id == membership_id
        assert salons.memberships[tenant_id].status == "invited"
        delete(session, membership_id)

    monkeypatch.setattr(invitations_module.repository, "delete_unused_invitations", withdraw)

    [row] = service.update_tenant(
        admin, tenant_id, TenantChanges(owner_email="Right@Example.Test")
    ).rows

    new = salons.memberships[tenant_id]
    assert row.values["owner_email"] == "right@example.test"
    assert (old.status, new.status) == ("disabled", "invited")
    assert new.user_id != old.user_id
    assert [t["membership_id"] for t in tokens.issued] == [new.id]
    assert salons.deleted == [old.id]
    assert limiter.counted == [("invitation.tenant", str(tenant_id))]
    assert "tenant.owner_changed" in [e[0] for e in admin.events]

    # Back again: the earlier membership is reused.
    service.update_tenant(admin, tenant_id, TenantChanges(owner_email="priya@example.test"))
    assert salons.memberships[tenant_id] is old and new.status == "disabled"
    assert len(salons.history) == 2


def test_an_owner_accepting_during_email_correction_keeps_their_membership(salons, monkeypatch):
    admin, tokens = actor(Role.SUPER_ADMIN), Tokens()
    service = _onboarding(salons, tokens)
    tenant_id = _create(service, admin, salons)
    old = salons.memberships[tenant_id]

    def accepted_before_withdrawal(session, membership_id):
        assert session.role is DbRole.AUTH
        assert membership_id == old.id and old.status == "invited"
        old.status, old.accepted_at = "active", "now"

    monkeypatch.setattr(
        invitations_module.repository, "delete_unused_invitations", accepted_before_withdrawal
    )

    with pytest.raises(AppError) as refused:
        service.update_tenant(admin, tenant_id, TenantChanges(owner_email="other@example.test"))

    assert refused.value.status_code == 409
    assert salons.memberships[tenant_id] is old and old.status == "active"
    assert len(salons.history) == 1 and tokens.issued == []
    assert [e[0] for e in admin.events] == ["tenant.created"]
    assert admin.db.rolled_back == 1


def test_an_unchanged_owner_email_sends_nothing_even_after_acceptance(salons):
    admin, tokens = actor(Role.SUPER_ADMIN), Tokens()
    service = _onboarding(salons, tokens)
    tenant_id = _create(service, admin, salons)
    membership = salons.memberships[tenant_id]
    membership.status, membership.accepted_at = "active", "then"

    service.update_tenant(
        admin, tenant_id, TenantChanges(owner_email="PRIYA@example.test", name="New name")
    )

    assert tokens.issued == [] and membership.status == "active"


@pytest.mark.parametrize(
    ("case", "status"), [("accepted", 409), ("works elsewhere", 409), ("super admin", 422)]
)
def test_a_refused_owner_change_keeps_the_old_link(salons, case, status):
    admin, tokens = actor(Role.SUPER_ADMIN), Tokens()
    service = _onboarding(salons, tokens)
    tenant_id = _create(service, admin, salons)
    membership = salons.memberships[tenant_id]
    email = "other@example.test"
    if case == "accepted":
        membership.status, membership.accepted_at = "active", "then"
    elif case == "works elsewhere":
        other = NEW.model_copy(update={"owner_email": email})
        _create(service, admin, salons, other)
    else:
        user_id = uuid4()
        salons.accounts.by_email[email] = Account(user_id, "active", True, "h")
        salons.accounts.admins.add(user_id)
    issued = len(tokens.issued)

    with pytest.raises(AppError) as refused:
        service.update_tenant(admin, tenant_id, TenantChanges(owner_email=email))

    assert refused.value.status_code == status
    assert membership.status != "disabled"
    assert len(tokens.issued) == issued and salons.deleted == []
    assert admin.db.rolled_back == 1


# Routes


@pytest.fixture
def audit_log(monkeypatch):
    """Routes build their own `Actor`, so audit events are caught one level lower."""
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )
    return events


def _client(app, who, **services):
    app.state.services = Services(app.state.settings, **services)
    app.dependency_overrides[current_principal] = lambda: who.principal
    app.dependency_overrides[caller_database] = lambda: who.db
    return TestClient(app)


def test_the_admin_route_answers_201_with_the_new_id(app, salons, audit_log):
    admin = actor(Role.SUPER_ADMIN)
    client = _client(app, admin, onboarding=_onboarding(salons))
    values = NEW.model_dump(exclude_unset=True, mode="json")

    response = client.post("/api/v1/admin/tenants", json={"values": values})

    assert response.status_code == 201
    [tenant_id] = salons.tenants
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"id", "login_url", "temporary_password"}
    salons.memberships[tenant_id].status = "invited"  # one made before release 1
    salons.memberships[tenant_id].accepted_at = None
    for bad in ({"owner_email": "nobody"}, {"city": ""}, {"status": "suspended"}):
        refused = client.post("/api/v1/admin/tenants", json={"values": values | bad})
        assert refused.status_code == 422
    missing = client.patch(
        "/api/v1/admin/tenants", json={"id": str(uuid4()), "values": {"status": "gone"}}
    )
    assert missing.status_code == 422
    resent = client.post(f"/api/v1/admin/tenants/{tenant_id}/invite")
    assert (resent.status_code, resent.json()) == (202, {"accepted": True})
    assert client.post(f"/api/v1/admin/tenants/{uuid4()}/invite").status_code == 404
    assert client.post("/api/v1/admin/tenants/nonsense/invite").status_code == 422
    moved = client.patch(
        "/api/v1/admin/tenants",
        json={"id": str(tenant_id), "values": {"owner_email": "new@example.test"}},
    )
    assert moved.status_code == 200
    assert moved.json()["rows"][0]["values"]["owner_email"] == "new@example.test"


def test_the_stylist_route_takes_the_two_fields_the_frontend_sends(app, team, audit_log):
    client = _client(app, actor(), stylists=team.service)

    created = client.post(
        "/api/v1/partner/stylists",
        json={"values": {"name": "Asha", "email": "asha@example.test"}},
    )

    assert created.status_code == 201
    [row] = created.json()["rows"]
    unchanged = client.patch(
        "/api/v1/partner/stylists",
        json={"id": row["id"], "values": {"name": "Asha", "email": "asha@example.test"}},
    )
    assert unchanged.status_code == 200
    changed = client.patch(
        "/api/v1/partner/stylists",
        json={"id": row["id"], "values": {"email": "new@example.test"}},
    )
    assert changed.json()["error"]["code"] == "email_locked"
    invite = f"/api/v1/partner/stylists/{row['id']}/invite"
    resent = client.post(invite)
    assert (resent.status_code, resent.json()) == (202, {"accepted": True})
    assert client.post(f"/api/v1/partner/stylists/{uuid4()}/invite").status_code == 404
    bad = {"id": row["id"], "values": {"status": "active"}}
    assert client.patch("/api/v1/partner/stylists", json=bad).status_code == 422
    off = client.patch(
        "/api/v1/partner/stylists", json={"id": row["id"], "values": {"status": "disabled"}}
    )
    assert (off.status_code, off.json()["rows"][0]["values"]["status"]) == (200, "disabled")
    assert client.post(invite).status_code == 409


def test_stylist_rows_have_every_field_and_empty_lists_have_rows(app, team, monkeypatch):
    client = _client(app, actor(), stylists=team.service)
    monkeypatch.setattr(
        staff.repository, "stylists", lambda s, t, **options: []
    )
    assert client.get("/api/v1/partner/stylists").json() == {"rows": []}

    bare = Found(
        id=uuid4(),
        membership_id=uuid4(),
        display_name="Asha",
        specialty="",
        bio="",
        active=True,
        status="invited",
    )
    monkeypatch.setattr(staff.repository, "stylists", lambda s, t, limit, offset, **options: [bare])
    [row] = client.get("/api/v1/partner/stylists").json()["rows"]
    assert row["values"] == {
        "name": "Asha",
        "email": "",
        "branch": "",
        "specialty": "",
        "bio": "",
        "status": "invited",
    }
