"""The owner's branches and the branch login over real roles, grants and row security (0042)."""

from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.permissions import Role
from app.db.roles import DbRole
from app.db.session import Scope, api_database
from tests.db.booking_data import appointment
from tests.db.conftest import Data

from .conftest import bearer, log_in, token_for

PARTNER = "/api/v1/partner"
BRANCHES = f"{PARTNER}/branches"
STYLISTS = f"{PARTNER}/stylists"
SECRET = "branch pass"


@pytest.fixture
def settings(settings):
    # No storage is contacted: a public address is only text made from the key.
    return replace(
        settings,
        uploads_bucket="branch-test",
        uploads_region="ap-south-1",
        uploads_endpoint_url="http://127.0.0.1:9",
    )


def _login_id() -> str:
    return f"b-{uuid4().hex[:12]}"


def _add(client, tenant, name, **values) -> dict:
    response = client.post(
        BRANCHES, json={"values": {"name": name} | values}, headers=bearer(tenant.owner_token)
    )
    assert response.status_code == 201, response.text
    return response.json()["rows"][0]


def _refused(client, tenant, values, status, code, *, method="post"):
    response = client.request(
        method, BRANCHES, json=values, headers=bearer(tenant.owner_token)
    )
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text


def _change(client, tenant, branch_id, **values):
    return client.patch(
        BRANCHES, json={"id": branch_id, "values": values}, headers=bearer(tenant.owner_token)
    )


def _delete(client, tenant, branch_id):
    return client.delete(f"{BRANCHES}/{branch_id}", headers=bearer(tenant.owner_token))


def _listed(client, token, path=BRANCHES, **query) -> dict:
    response = client.get(path, params=query, headers=bearer(token))
    assert response.status_code == 200, response.text
    return response.json()


def _names(answer: dict) -> list[str]:
    return [row["values"]["name"] for row in answer["rows"]]


def _invite(client, token, **values):
    values = {"name": "New Person", "email": f"{uuid4().hex}@example.test"} | values
    return client.post(STYLISTS, json={"values": values}, headers=bearer(token))


def _branch_token(client, login_id, password=SECRET) -> str:
    return token_for(client, login_id, Role.BRANCH, password=password)


def _upload(su, person, *, size=10, content_type="image/png") -> str:
    upload_id = uuid4()
    su.execute(
        "INSERT INTO files.uploads (id, user_id, original_name, content_type, s3_key, size, status)"
        " VALUES (%s, %s, 'logo.png', %s, %s, %s, 'ready')",
        (upload_id, person.id, content_type, f"SCPRO/{person.id}/images/{upload_id}.png", size),
    )
    return str(upload_id)


@pytest.fixture
def shop(client, two_tenants):
    """The first business with a main branch and a second one that has a login."""
    owner, other = two_tenants
    main = _add(client, owner, "Main", city="Chennai")
    login_id = _login_id()
    second = _add(client, owner, "Adyar", city="Chennai", login_id=login_id, password=SECRET)
    return owner, other, main, second, login_id


def test_a_branch_is_added_and_its_password_is_only_kept_hashed(client, su, two_tenants):
    owner, _ = two_tenants
    _add(client, owner, "Main")
    login_id = _login_id()

    made = _add(
        client,
        owner,
        "Adyar",
        address="1 Road",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600020",
        phone="044",
        login_id=login_id.upper(),
        password=SECRET,
    )

    values = made["values"]
    assert (values["login_id"], values["status"], values["stylists"]) == (login_id, "active", 0)
    assert (values["state"], values["postal_code"], values["is_main"]) == (
        "Tamil Nadu",
        "600020",
        False,
    )
    assert "password" not in values and values["created_at"]
    stored = su.execute(
        "SELECT c.password_hash FROM identity.credentials c"
        " JOIN identity.users u ON u.id = c.user_id WHERE u.login_id = %s",
        (login_id,),
    ).fetchone()[0]
    assert stored.startswith("$argon2id$") and SECRET not in stored


@pytest.mark.parametrize(
    "values",
    [
        {"name": "B", "login_id": "has@sign", "password": SECRET},
        {"name": "B", "login_id": "abc", "password": SECRET},
        {"name": "B", "login_id": "good-id", "password": "seven77"},
        {"name": "B", "postal_code": "12"},
        {"name": " "},
        {"city": "Chennai"},
    ],
)
def test_a_branch_with_a_wrong_field_is_refused(client, two_tenants, values):
    owner, _ = two_tenants
    _refused(client, owner, {"values": values}, 422, "validation_error")


@pytest.mark.parametrize("given", [{"login_id": "only-the-id"}, {"password": SECRET}])
def test_a_user_id_and_a_password_come_together(client, two_tenants, given):
    owner, _ = two_tenants
    _refused(client, owner, {"values": {"name": "B"} | given}, 422, "login_incomplete")


def test_names_are_unique_in_a_salon_and_user_ids_everywhere(client, shop):
    owner, other, _, _, login_id = shop
    _refused(client, owner, {"values": {"name": "adyar"}}, 409, "branch_name_taken")
    _refused(
        client,
        other,
        {"values": {"name": "Adyar", "login_id": login_id, "password": SECRET}},
        409,
        "login_id_taken",
    )
    assert _listed(client, other.owner_token)["rows"] == []  # nothing half made


def test_search_city_and_status_work_together_and_the_list_has_pages(client, shop):
    owner, other, _, _, login_id = shop
    _add(client, owner, "Velachery", city="Chennai", status="inactive")
    _add(client, owner, "Koramangala", city="Bengaluru")

    everything = _listed(client, owner.owner_token)
    assert (everything["total"], everything["all_total"]) == (4, 4)
    assert everything["options"]["city"] == [
        {"value": "Bengaluru", "count": 1},
        {"value": "Chennai", "count": 3},
    ]
    assert _names(_listed(client, owner.owner_token, search="ady")) == ["Adyar"]
    assert _names(_listed(client, owner.owner_token, search=login_id)) == ["Adyar"]
    assert _names(
        _listed(client, owner.owner_token, city="chennai", status="inactive")
    ) == ["Velachery"]
    none = _listed(client, owner.owner_token, search="ady", city="Bengaluru")
    assert (none["rows"], none["total"], none["all_total"]) == ([], 0, 4)

    first = _listed(client, owner.owner_token, limit=3)
    rest = _listed(client, owner.owner_token, limit=3, cursor=first["next_cursor"])
    assert (len(first["rows"]), len(rest["rows"]), first["total"]) == (3, 1, 4)
    assert "next_cursor" not in rest
    assert _listed(client, other.owner_token)["all_total"] == 0


def test_a_logo_is_set_replaced_and_removed(client, su, shop):
    owner, other, _, second, _ = shop
    logo = _upload(su, owner.owner)

    changed = _change(client, owner, second["id"], logo_upload_id=logo)

    assert changed.status_code == 200, changed.text
    assert changed.json()["rows"][0]["values"]["logo_url"].endswith(f"{logo}.png")
    for upload_id, code in (
        (_upload(su, owner.owner, size=2 * 1024 * 1024 + 1), "image_too_large"),
        (_upload(su, other.owner), "image_not_available"),
        (_upload(su, owner.owner, content_type="application/pdf"), "image_not_available"),
    ):
        refused = _change(client, owner, second["id"], logo_upload_id=upload_id)
        assert (refused.status_code, refused.json()["error"]["code"]) == (422, code)
    removed = _change(client, owner, second["id"], logo_upload_id="")
    assert removed.json()["rows"][0]["values"]["logo_url"] == ""


def test_the_owner_resets_a_password_and_the_old_sessions_end(client, shop):
    owner, _, _, second, login_id = shop
    before = _branch_token(client, login_id)

    changed = _change(client, owner, second["id"], password="another pass")

    assert changed.status_code == 200, changed.text
    assert "another pass" not in changed.text
    assert client.get(BRANCHES, headers=bearer(before)).status_code == 401
    assert log_in(client, login_id, Role.BRANCH, password=SECRET).status_code == 401
    assert _branch_token(client, login_id, "another pass")


def test_a_branch_without_a_login_gets_one_and_a_user_id_can_change(client, shop):
    owner, _, main, _, login_id = shop
    assert main["values"]["login_id"] == ""
    needs = _change(client, owner, main["id"], login_id=_login_id())
    assert needs.json()["error"]["code"] == "password_required"

    new_id = _login_id()
    assert _change(client, owner, main["id"], login_id=new_id, password=SECRET).status_code == 200
    token = _branch_token(client, new_id)
    renamed = _login_id()
    assert _change(client, owner, main["id"], login_id=renamed).status_code == 200

    assert client.get(BRANCHES, headers=bearer(token)).status_code == 401
    assert _branch_token(client, renamed)
    taken = _change(client, owner, main["id"], login_id=login_id)
    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "login_id_taken")


def test_an_inactive_branch_cannot_sign_in_until_it_is_active_again(client, shop):
    owner, _, main, second, login_id = shop
    token = _branch_token(client, login_id)

    assert _change(client, owner, second["id"], status="inactive").status_code == 200

    assert client.get(BRANCHES, headers=bearer(token)).status_code == 401
    assert log_in(client, login_id, Role.BRANCH, password=SECRET).status_code == 401
    assert _invite(client, owner.owner_token, branch="Adyar").status_code == 422
    assert _change(client, owner, second["id"], status="active").status_code == 200
    assert _branch_token(client, login_id)
    stuck = _change(client, owner, main["id"], status="inactive")
    assert (stuck.status_code, stuck.json()["error"]["code"]) == (409, "main_branch")


def test_a_branch_is_deleted_only_when_nothing_depends_on_it(client, su, shop):
    owner, other, main, second, login_id = shop
    token = _branch_token(client, login_id)
    made = _invite(client, owner.owner_token, branch="Adyar")
    assert made.status_code == 201, made.text
    stylist_id = made.json()["rows"][0]["id"]

    for branch_id, code in ((main["id"], "main_branch"), (second["id"], "branch_has_stylists")):
        refused = _delete(client, owner, branch_id)
        assert (refused.status_code, refused.json()["error"]["code"]) == (409, code)
    moved = client.patch(
        STYLISTS,
        json={"id": stylist_id, "values": {"branch": "Main"}},
        headers=bearer(owner.owner_token),
    )
    assert moved.json()["rows"][0]["values"]["branch"] == "Main", moved.text
    assert _delete(client, other, second["id"]).status_code == 404

    assert _delete(client, owner, second["id"]).status_code == 204

    assert _names(_listed(client, owner.owner_token)) == ["Main"]
    assert client.get(BRANCHES, headers=bearer(token)).status_code == 401
    assert log_in(client, login_id, Role.BRANCH, password=SECRET).status_code == 401
    assert _delete(client, owner, second["id"]).status_code == 404
    kept = su.execute(
        "SELECT deleted_at IS NOT NULL, active FROM salon.branches WHERE id = %s",
        (second["id"],),
    ).fetchone()
    assert kept == (True, False)
    _add(client, owner, "Adyar")  # the name is free again


def test_a_branch_with_upcoming_bookings_is_not_deleted(client, su, shop, people):
    owner, _, _, second, _ = shop
    appointment(
        Data(su), None, people.add().id, 0, 30,
        tenant=owner.id, branch=second["id"], stylist=owner.stylist_id,
    )

    refused = _delete(client, owner, second["id"])

    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "branch_has_bookings")


def test_a_branch_login_sees_only_its_branch(client, shop):
    _, _, main, second, login_id = shop
    token = _branch_token(client, login_id)

    session = client.get("/api/v1/session", headers=bearer(token)).json()
    assert (session["role"], session["display_name"]) == ("BRANCH", "Adyar")
    assert session["permissions"] == [
        "tenant_admin.branches.read",
        "tenant_admin.stylists.read",
        "tenant_admin.stylists.write",
    ]
    listed = _listed(client, token)
    assert (_names(listed), listed["all_total"]) == (["Adyar"], 1)
    assert listed["rows"][0]["values"]["login_id"] == login_id
    assert client.get(f"{BRANCHES}/{second['id']}", headers=bearer(token)).status_code == 200
    assert client.get(f"{BRANCHES}/{main['id']}", headers=bearer(token)).status_code == 404


def test_a_branch_login_cannot_reach_the_owner_screens(client, shop):
    _, _, _, second, login_id = shop
    token = bearer(_branch_token(client, login_id))
    body = {"id": second["id"], "values": {"name": "Mine"}}

    assert client.post(BRANCHES, json={"values": {"name": "X"}}, headers=token).status_code == 403
    assert client.patch(BRANCHES, json=body, headers=token).status_code == 403
    assert client.delete(f"{BRANCHES}/{second['id']}", headers=token).status_code == 403
    for path in ("salon", "services", "working-hours", "holidays", "customers", "appointments"):
        assert client.get(f"{PARTNER}/{path}", headers=token).status_code == 403, path


def test_stylists_and_anonymous_callers_cannot_open_branches(client, shop):
    owner, *_ = shop
    assert client.get(BRANCHES, headers=bearer(owner.stylist_token)).status_code == 403
    assert client.get(BRANCHES).status_code == 401


def test_a_sign_in_names_the_right_kind_of_account(client, shop):
    owner, _, _, _, login_id = shop
    assert log_in(client, login_id, Role.TENANT_ADMIN, password=SECRET).status_code == 401
    assert log_in(client, login_id, Role.CUSTOMER, password=SECRET).status_code == 401
    assert log_in(client, owner.owner.email, Role.BRANCH).status_code == 401


def test_a_branch_login_manages_its_own_stylists_only(client, shop):
    owner, _, _, _, login_id = shop
    token = _branch_token(client, login_id)
    elsewhere = _invite(client, owner.owner_token, branch="Main", email="kept@example.test")
    assert elsewhere.status_code == 201, elsewhere.text
    foreign = elsewhere.json()["rows"][0]["id"]

    made = _invite(client, token)

    assert made.status_code == 201, made.text
    row = made.json()["rows"][0]
    assert row["values"]["branch"] == "Adyar"
    assert [r["id"] for r in _listed(client, token, STYLISTS)["rows"]] == [row["id"]]
    assert _invite(client, token, branch="Main").status_code == 422
    assert _invite(client, token, email="kept@example.test").status_code == 409

    def change(stylist_id, **values):
        return client.patch(
            STYLISTS, json={"id": stylist_id, "values": values}, headers=bearer(token)
        )

    assert change(foreign, specialty="x").status_code == 404
    assert change(row["id"], branch="Main").status_code == 422
    kept = change(row["id"], specialty="Colour", branch="Adyar")
    assert kept.json()["rows"][0]["values"]["specialty"] == "Colour", kept.text
    again = client.post(f"{STYLISTS}/{row['id']}/invite", headers=bearer(token))
    assert again.status_code == 202, again.text
    hidden = client.post(f"{STYLISTS}/{foreign}/invite", headers=bearer(token))
    assert hidden.status_code == 404
    off = change(row["id"], status="disabled")
    assert off.json()["rows"][0]["values"]["status"] == "disabled", off.text
    back = _invite(client, token, email=row["values"]["email"])
    assert back.json()["rows"][0]["id"] == row["id"], back.text


def test_the_owner_filters_stylists_by_branch(client, shop):
    owner, _, main, second, _ = shop
    _invite(client, owner.owner_token, branch="Adyar")
    _invite(client, owner.owner_token, branch="Main")

    at_adyar = _listed(client, owner.owner_token, STYLISTS, branch_id=second["id"])
    at_main = _listed(client, owner.owner_token, STYLISTS, branch_id=main["id"])

    assert [r["values"]["branch"] for r in at_adyar["rows"]] == ["Adyar"]
    assert [r["values"]["branch"] for r in at_main["rows"]] == ["Main"]
    assert _listed(client, owner.owner_token)["rows"][1]["values"]["stylists"] == 1


def test_the_database_itself_keeps_a_branch_to_its_own_rows(client, database, shop):
    owner, _, main, second, _ = shop
    _invite(client, owner.owner_token, branch="Main")
    api = api_database(database.url("DATABASE_URL"))
    scope = Scope(user_id=uuid4(), tenant_id=owner.id, branch_id=second["id"])

    def count(table):
        with api.transaction(DbRole.BRANCH, scope) as session:
            return session.scalar(text(f"SELECT count(*) FROM {table}"))

    try:
        assert count("salon.branches") == 1
        assert count("salon.stylists") == 0
        assert count("salon.memberships") == 0
        for table in ("salon.tenants", "salon.services", "booking.appointments",
                      "identity.credentials", "identity.sessions"):
            with pytest.raises(ProgrammingError):
                count(table)
        with pytest.raises(ProgrammingError), api.transaction(DbRole.BRANCH, scope) as session:
            session.execute(
                text(
                    "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
                    " VALUES (:tenant, :stylist, :branch)"
                ),
                {"tenant": owner.id, "stylist": owner.stylist_id, "branch": main["id"]},
            )
    finally:
        api.dispose()
