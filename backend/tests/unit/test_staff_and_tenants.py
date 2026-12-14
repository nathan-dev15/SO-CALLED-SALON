"""Stylist invitations and salon onboarding, with a fake token store and repositories."""

from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.api.services import Services
from app.core.errors import AppError
from app.core.paging import Page
from app.core.permissions import Role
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


class Emails:
    def __init__(self):
        self.stored: dict = {}

    def record(self, session, membership_id, email):
        assert session.role is DbRole.TENANT
        self.stored[membership_id] = email

    def find(self, session, membership_ids):
        return {m: self.stored[m] for m in membership_ids if m in self.stored}


@pytest.fixture
def team(monkeypatch, accounts):
    """An in-memory version of the stylist tables of one salon with one branch."""
    locks = switching(monkeypatch, staff)
    primary = Found(id=uuid4(), name="Adyar")
    stylists: dict = {}
    memberships: dict = {}
    branch_of: dict = {}
    repository = staff.repository

    def add_membership(session, tenant_id, user_id):
        assert session.role is DbRole.TENANT
        membership_id = uuid4()
        memberships[membership_id] = Found(user_id=user_id, status="invited")
        return membership_id

    def add_stylist(session, tenant_id, **values):
        stylist_id = uuid4()
        defaults = {"specialty": "", "bio": "", "phone": "", "active": True}
        stylists[stylist_id] = Found(id=stylist_id, **defaults | values)
        return stylist_id

    def get(session, tenant_id, stylist_id):
        row = stylists.get(stylist_id)
        if row is None:
            return None
        return Found(**vars(row), status=memberships[row.membership_id].status)

    monkeypatch.setattr(
        repository,
        "has_stylist_membership",
        lambda s, t, user: any(m.user_id == user for m in memberships.values()),
    )
    monkeypatch.setattr(repository, "add_invited_membership", add_membership)
    monkeypatch.setattr(repository, "add_stylist", add_stylist)
    monkeypatch.setattr(repository, "stylist", get)
    monkeypatch.setattr(repository, "profile", lambda s, t, i: stylists.get(i))
    monkeypatch.setattr(
        repository,
        "update_stylist",
        lambda s, t, stylist_id, **v: vars(stylists[stylist_id]).update(v),
    )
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

    tokens, limiter, emails = Tokens(), Limiter(), Emails()
    return Found(
        service=StylistService(Invitations(tokens), emails, limiter),
        tokens=tokens,
        limiter=limiter,
        stylists=stylists,
        memberships=memberships,
        accounts=accounts,
        locks=locks,
        emails=emails,
        primary=primary,
        branch_of=branch_of,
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
    service = StylistService(Invitations(None), team.emails, team.limiter)  # no tokens

    [row] = service.create(owner, ASHA).rows

    assert row.values["status"] == "active"
    assert team.accounts.emails == []


@pytest.mark.parametrize(("admin", "tokens", "status"), [(True, True, 422), (False, False, 503)])
def test_nobody_is_added_when_no_link_can_be_sent(team, admin, tokens, status):
    if admin:
        user_id = uuid4()
        team.accounts.by_email["asha@example.test"] = Account(user_id, "active", True, "h")
        team.accounts.admins.add(user_id)
    service = StylistService(
        Invitations(Tokens() if tokens else None), team.emails, team.limiter
    )
    owner = actor()

    with pytest.raises(AppError) as refused:
        service.create(owner, ASHA)

    assert refused.value.status_code == status
    assert team.stylists == {} and team.memberships == {}
    assert owner.db.rolled_back == 1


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
    monkeypatch.setattr(staff.repository, "stylists", lambda s, t, limit, offset: [listed])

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


# Salons, as the Super Admin


@pytest.fixture
def salons(monkeypatch, accounts):
    locks = switching(monkeypatch, tenants)
    state = Found(tenants={}, branches={}, owners={}, accounts=accounts, locks=locks)
    repository = tenants.repository

    def add_tenant(session, *, name):
        assert session.role is DbRole.PLATFORM
        tenant_id = uuid4()
        state.tenants[tenant_id] = {"name": name, "approved_at": None}
        return tenant_id

    def add_owner(session, tenant_id, user_id):
        state.owners[tenant_id] = user_id
        return uuid4()

    def get(session, tenant_id):
        if tenant_id not in state.tenants:
            return None
        branch = state.branches.get(tenant_id, {"city": None, "area": None})
        return Found(
            id=tenant_id,
            owner_name="Priya",
            owner_email="priya@example.test",
            owner_status="invited",
            **state.tenants[tenant_id],
            city=branch["city"],
            area=branch["area"],
        )

    monkeypatch.setattr(
        repository, "works_at_a_business", lambda s, u: u in state.owners.values()
    )
    monkeypatch.setattr(repository, "add_tenant", add_tenant)
    monkeypatch.setattr(
        repository,
        "add_primary_branch",
        lambda s, t, **v: state.branches.update({t: v}),
    )
    monkeypatch.setattr(repository, "add_owner_membership", add_owner)
    monkeypatch.setattr(repository, "tenant", get)
    monkeypatch.setattr(
        repository, "rename", lambda s, t, name: state.tenants[t].update(name=name)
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


NEW = NewTenant(
    name="Studio", owner_name="Priya", owner_email="priya@example.test", city="Chennai"
)


def test_creating_a_salon_invites_its_owner_in_one_transaction(salons):
    admin = actor(Role.SUPER_ADMIN)
    tokens = Tokens()

    tenant_id = tenants.Onboarding(Invitations(tokens)).create_tenant(admin, NEW)

    assert salons.tenants[tenant_id] == {"name": "Studio", "approved_at": None}
    assert salons.branches[tenant_id] == {"name": "Studio", "city": "Chennai", "area": ""}
    [token] = tokens.issued
    assert token["user_id"] == salons.owners[tenant_id]
    assert salons.accounts.emails[0]["tenant_id"] == tenant_id
    assert [(e[0], e[2]) for e in admin.events] == [("tenant.created", tenant_id)]
    assert admin.db.committed == 1


@pytest.mark.parametrize("case", ["already at a business", "super admin"])
def test_an_email_that_cannot_own_a_new_salon_is_409(salons, case):
    service = tenants.Onboarding(Invitations(Tokens()))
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


def test_without_token_storage_no_salon_is_created(salons):
    admin = actor(Role.SUPER_ADMIN)
    with pytest.raises(AppError) as refused:
        tenants.Onboarding(Invitations(None)).create_tenant(admin, NEW)
    assert refused.value.status_code == 503
    assert admin.db.opened == [] and salons.tenants == {}


def test_approval_and_withdrawal_change_only_what_was_sent(salons):
    admin = actor(Role.SUPER_ADMIN)
    tenant_id = tenants.Onboarding(Invitations(Tokens())).create_tenant(admin, NEW)

    [row] = tenants.update_tenant(admin, tenant_id, TenantChanges(status="approved")).rows
    assert row.values == {
        "name": "Studio",
        "owner_name": "Priya",
        "owner_email": "priya@example.test",
        "city": "Chennai",
        "area": "",
        "status": "approved",
        "owner_status": "invited",
    }
    assert admin.events[-1] == ("tenant.updated", tenant_id, tenant_id, {"status": "approved"})

    [row] = tenants.update_tenant(
        admin, tenant_id, TenantChanges(status="pending", area="Adyar")
    ).rows
    assert (row.values["status"], row.values["area"], row.values["city"]) == (
        "pending",
        "Adyar",
        "Chennai",
    )


def test_an_unknown_salon_is_404(salons):
    with pytest.raises(AppError) as refused:
        tenants.update_tenant(actor(Role.SUPER_ADMIN), uuid4(), TenantChanges(name="X"))
    assert refused.value.status_code == 404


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
    client = _client(app, admin, onboarding=tenants.Onboarding(Invitations(Tokens())))
    values = NEW.model_dump()

    response = client.post("/api/v1/admin/tenants", json={"values": values})

    assert response.status_code == 201
    [tenant_id] = salons.tenants
    assert response.json() == {"id": str(tenant_id)}
    for bad in ({"owner_email": "nobody"}, {"city": ""}, {"status": "approved"}):
        refused = client.post("/api/v1/admin/tenants", json={"values": values | bad})
        assert refused.status_code == 422
    missing = client.patch(
        "/api/v1/admin/tenants", json={"id": str(uuid4()), "values": {"status": "gone"}}
    )
    assert missing.status_code == 422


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


def test_stylist_rows_have_every_field_and_empty_lists_have_rows(app, team, monkeypatch):
    client = _client(app, actor(), stylists=team.service)
    monkeypatch.setattr(staff.repository, "stylists", lambda s, t, limit, offset: [])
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
    monkeypatch.setattr(staff.repository, "stylists", lambda s, t, limit, offset: [bare])
    [row] = client.get("/api/v1/partner/stylists").json()["rows"]
    assert row["values"] == {
        "name": "Asha",
        "email": "",
        "branch": "",
        "specialty": "",
        "bio": "",
        "status": "invited",
    }
