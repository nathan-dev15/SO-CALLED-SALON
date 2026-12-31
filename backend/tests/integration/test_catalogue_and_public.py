"""Catalogue and public endpoints over real roles, grants and row security (S3-BE-01).

Invitations and salon creation are in `test_invitations.py`.
"""

from uuid import uuid4

from app.core.permissions import Role

from .conftest import bearer, token_for

PARTNER = "/api/v1/partner"


def _category(su) -> str:
    name = f"Test {uuid4().hex[:8]}"  # not one of the five seeded names
    su.execute("INSERT INTO platform.categories (name) VALUES (%s)", (name,))
    return name


def _set_up(client, su, tenant) -> dict:
    """What an owner does to get listed, through the API."""
    su.execute("UPDATE salon.tenants SET approved_at = now() WHERE id = %s", (tenant.id,))
    owner = bearer(tenant.owner_token)

    def post(path, values):
        response = client.post(f"{PARTNER}/{path}", json={"values": values}, headers=owner)
        assert response.status_code == 201, response.text
        return response.json()["rows"][0]

    branch = post("branches", {"name": "Main", "city": "Chennai"})
    service = post(
        "services",
        {"name": "Cut", "price": 250.5, "duration_minutes": 30, "category": _category(su)},
    )
    su.execute(
        "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
        " VALUES (%s, %s, %s)",
        (tenant.id, tenant.stylist_id, branch["id"]),
    )
    return {"branch": branch, "service": service}


def test_a_salon_set_up_through_the_api_is_listed(client, su, two_tenants):
    first, second = two_tenants
    made = _set_up(client, su, first)

    response = client.get("/public/salons")

    assert response.status_code == 200, response.text
    [salon] = [s for s in response.json() if s["id"] == made["branch"]["id"]]
    assert salon["rating"] is None
    assert salon["services"][0]["price"] == 250.5
    assert [s["id"] for s in salon["stylists"]] == [str(first.stylist_id)]
    assert str(second.id) not in response.text


def test_one_salon_is_served_on_its_own_and_an_unapproved_one_is_hidden(client, su, two_tenants):
    """The list is loaded on the first call, which is after the second business is unapproved."""
    first, second = two_tenants
    made = _set_up(client, su, first)
    withdrawn = _set_up(client, su, second)
    su.execute("UPDATE salon.tenants SET approved_at = NULL WHERE id = %s", (second.id,))

    one = client.get(f"/public/salons/{made['branch']['id']}")
    unapproved = client.get(f"/public/salons/{withdrawn['branch']['id']}")
    unknown = client.get(f"/public/salons/{uuid4()}")

    assert one.status_code == 200, one.text
    assert one.headers["Cache-Control"] == "public, max-age=60"
    [listed] = [s for s in client.get("/public/salons").json() if s["id"] == one.json()["id"]]
    assert one.json() == listed
    # Row security hides the withdrawn business, so it answers as an id nobody ever had.
    assert (unapproved.status_code, unknown.status_code) == (404, 404)
    assert unapproved.json()["error"]["code"] == unknown.json()["error"]["code"] == "not_found"
    assert withdrawn["branch"]["id"] not in unapproved.text


def test_one_owner_cannot_reach_another_business(client, su, two_tenants):
    first, second = two_tenants
    made = _set_up(client, su, first)
    other = bearer(second.owner_token)

    for path, row, values in (
        ("branches", made["branch"], {"city": "Madurai"}),
        ("services", made["service"], {"price": 1}),
    ):
        response = client.patch(
            f"{PARTNER}/{path}", json={"id": row["id"], "values": values}, headers=other
        )
        assert response.status_code == 404
        listed = client.get(f"{PARTNER}/{path}", headers=other).json()["rows"]
        assert row["id"] not in {r["id"] for r in listed}


def test_overlapping_hours_are_409_and_a_stylist_sees_only_their_own(client, two_tenants):
    first, _ = two_tenants
    owner, stylist = bearer(first.owner_token), bearer(first.stylist_token)
    monday = {"values": {"day": "Monday", "start": "09:00", "end": "17:00"}}

    assert client.post(f"{PARTNER}/working-hours", json=monday, headers=owner).status_code == 201
    later = {"values": {"day": "Monday", "start": "16:00", "end": "18:00"}}
    assert client.post(f"{PARTNER}/working-hours", json=later, headers=owner).status_code == 409
    assert (
        client.post("/api/v1/stylist/availability", json=monday, headers=stylist).status_code
        == 201
    )
    own = client.get("/api/v1/stylist/availability", headers=stylist).json()["rows"]
    assert [r["values"]["day"] for r in own] == ["Monday"]


def test_the_owner_lists_stylists_and_the_stylist_edits_their_profile(client, two_tenants):
    first, _ = two_tenants
    owner, stylist = bearer(first.owner_token), bearer(first.stylist_token)

    changed = client.patch(
        "/api/v1/stylist/profile",
        json={"id": str(first.stylist_id), "values": {"name": "Asha", "phone": "98"}},
        headers=stylist,
    )
    assert changed.status_code == 200, changed.text
    [profile] = client.get("/api/v1/stylist/profile", headers=stylist).json()["rows"]
    assert profile["values"] == {"name": "Asha", "phone": "98"}

    [row] = client.get(f"{PARTNER}/stylists", headers=owner).json()["rows"]
    assert row["values"]["name"] == "Asha"
    assert row["values"]["email"] == first.stylist.email


def test_an_owner_adds_themself_as_a_stylist_and_can_sign_in_as_one(client, two_tenants):
    first, _ = two_tenants
    response = client.post(
        f"{PARTNER}/stylists",
        json={"values": {"name": "Me", "email": first.owner.email}},
        headers=bearer(first.owner_token),
    )
    assert response.status_code == 201, response.text
    assert response.json()["rows"][0]["values"]["status"] == "active"
    token_for(client, first.owner.email, Role.STYLIST)
