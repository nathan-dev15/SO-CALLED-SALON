"""The shop profile over real roles, grants and row security (0041)."""

from dataclasses import replace
from uuid import uuid4

import pytest

from .conftest import bearer
from .test_catalogue_and_public import _set_up

SALON = "/api/v1/partner/salon"


@pytest.fixture
def settings(settings):
    # No storage is contacted: a public address is only text made from the key.
    return replace(
        settings,
        uploads_bucket="shop-test",
        uploads_region="ap-south-1",
        uploads_endpoint_url="http://127.0.0.1:9",
    )


def _upload(su, person, *, content_type="image/png", status="ready"):
    upload_id = uuid4()
    key = f"SCPRO/{person.id}/images/{upload_id}.png"
    su.execute(
        "INSERT INTO files.uploads (id, user_id, original_name, content_type, s3_key, size, status)"
        " VALUES (%s, %s, 'shop.png', %s, %s, 10, %s)",
        (upload_id, person.id, content_type, key, status),
    )
    return str(upload_id), f"http://127.0.0.1:9/shop-test/{key}"


@pytest.fixture
def categories(su):
    """An active and a retired business category."""
    made = [
        su.execute(
            "INSERT INTO platform.tenant_categories (name, position, active)"
            " VALUES (%s, 9999, %s) RETURNING id",
            (f"Shop test {uuid4().hex[:8]}", active),
        ).fetchone()[0]
        for active in (True, False)
    ]
    yield [str(category) for category in made]
    su.execute(
        "UPDATE salon.tenants SET category_id = NULL WHERE category_id = ANY(%s)", (made,)
    )
    su.execute("DELETE FROM platform.tenant_categories WHERE id = ANY(%s)", (made,))


def _save(client, tenant, **values):
    return client.patch(
        SALON,
        json={"id": str(tenant.id), "values": values},
        headers=bearer(tenant.owner_token),
    )


def _profile(client, tenant) -> dict:
    response = client.get(SALON, headers=bearer(tenant.owner_token))
    assert response.status_code == 200, response.text
    return response.json()["rows"][0]["values"]


def test_an_owner_saves_the_whole_profile_and_customers_see_the_images(
    client, su, two_tenants, categories
):
    first, second = two_tenants
    made = _set_up(client, su, first)
    untouched = _profile(client, second)
    logo, logo_url = _upload(su, first.owner)
    banner, banner_url = _upload(su, first.owner)
    values = {
        "name": "Shan Salon",
        "address": "1 Main Road",
        "phone": "9876543210",
        "city": "Chennai",
        "area": "Adyar",
        "state": "Tamil Nadu",
        "postal_code": "600020",
        "description": "Hair and skin",
        "chairs": 6,
        "category_id": categories[0],
        "logo_upload_id": logo,
        "banner_upload_id": banner,
    }

    response = _save(client, first, **values)

    assert response.status_code == 200, response.text
    saved = _profile(client, first)
    assert {name: saved[name] for name in values} == values
    assert saved["listing_id"] == made["branch"]["id"]
    assert saved["category"].startswith("Shop test ")
    assert _profile(client, second) == untouched
    listed = client.get(f"/public/salons/{saved['listing_id']}").json()
    assert (listed["logo_url"], listed["banner_url"]) == (logo_url, banner_url)


def test_an_image_is_removed(client, su, two_tenants):
    first, _ = two_tenants
    logo, _ = _upload(su, first.owner)
    assert _save(client, first, logo_upload_id=logo).status_code == 200

    assert _save(client, first, logo_upload_id="").status_code == 200

    assert _profile(client, first)["logo_upload_id"] == ""


@pytest.mark.parametrize("reason", ["another owner's", "unknown", "pending", "not an image"])
def test_an_image_that_may_not_be_used_is_refused_and_nothing_is_saved(
    client, su, two_tenants, reason
):
    first, second = two_tenants
    before = _profile(client, first)
    upload_id = {
        "another owner's": lambda: _upload(su, second.owner)[0],
        "unknown": lambda: str(uuid4()),
        "pending": lambda: _upload(su, first.owner, status="pending")[0],
        "not an image": lambda: _upload(su, first.owner, content_type="application/pdf")[0],
    }[reason]()

    response = _save(client, first, name="Changed", city="Madurai", banner_upload_id=upload_id)

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "image_not_available"
    assert _profile(client, first) == before


def test_only_active_categories_are_offered_but_a_retired_one_is_kept(
    client, su, two_tenants, categories
):
    first, _ = two_tenants
    active, retired = categories

    offered = client.get(f"{SALON}/categories", headers=bearer(first.owner_token))
    assert offered.status_code == 200, offered.text
    ids = {row["id"] for row in offered.json()["rows"]}
    assert active in ids and retired not in ids

    refused = _save(client, first, category_id=retired)
    assert (refused.status_code, refused.json()["error"]["code"]) == (
        422,
        "category_not_available",
    )
    su.execute("UPDATE salon.tenants SET category_id = %s WHERE id = %s", (retired, first.id))
    assert _save(client, first, category_id=retired, chairs=3).status_code == 200
    assert _profile(client, first)["chairs"] == 3


def test_another_salon_and_another_role_are_refused(client, two_tenants):
    first, second = two_tenants
    body = {"id": str(second.id), "values": {"name": "Taken"}}

    assert client.patch(SALON, json=body, headers=bearer(first.owner_token)).status_code == 404
    for path in (SALON, f"{SALON}/categories"):
        assert client.get(path, headers=bearer(first.stylist_token)).status_code == 403
        assert client.get(path).status_code == 401
    assert _profile(client, second)["name"] != "Taken"
