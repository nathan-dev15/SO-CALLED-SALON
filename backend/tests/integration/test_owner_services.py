"""The owner's services: list, choices, who performs them, and activation, over real roles."""

from uuid import uuid4

import pytest

from app.core.permissions import Role

from .conftest import bearer

SERVICES = "/api/v1/partner/services"


@pytest.fixture
def salon(client, su, two_tenants, people, memberships):
    """The first business with a second stylist, two categories and a way to call the API."""
    first, second = two_tenants
    joined = people.add(name="Kumar")
    kumar = str(memberships.add(joined.id, Role.STYLIST, first.id).stylist_id)
    made = [f"{kind} {uuid4().hex[:8]}" for kind in ("Haircut", "Spa")]
    for name in made:
        su.execute("INSERT INTO platform.categories (name) VALUES (%s)", (name,))
    owner = bearer(first.owner_token)

    class Salon:
        id = first.id
        haircut, spa = made
        stylist, other_stylist = str(first.stylist_id), kumar
        stranger = second

        def add(self, name="Classic", expect=201, **values):
            body = {"name": name, "price": 200, "duration_minutes": 25, "category": made[0]}
            sent = client.post(SERVICES, json={"values": body | values}, headers=owner)
            assert sent.status_code == expect, sent.text
            return sent.json()["rows"][0] if expect == 201 else sent.json()["error"]

        def change(self, row, expect=200, **values):
            sent = client.patch(SERVICES, json={"id": row["id"], "values": values}, headers=owner)
            assert sent.status_code == expect, sent.text
            return sent.json()["rows"][0] if expect == 200 else sent.json()["error"]

        def list(self, expect=200, **params):
            got = client.get(SERVICES, params=params, headers=owner)
            assert got.status_code == expect, got.text
            return got.json()

        def names(self, **params):
            return [r["values"]["name"] for r in self.list(**params)["rows"]]

        def choices(self):
            return client.get(f"{SERVICES}/choices", headers=owner).json()

        def events(self):
            return su.execute(
                "SELECT action, changes FROM audit.events WHERE tenant_id = %s"
                " AND entity_type = 'service' ORDER BY id",
                (first.id,),
            ).fetchall()

    return Salon()


def ids(row) -> set[str]:
    return {part for part in row["values"]["stylist_ids"].split(",") if part}


def test_a_new_service_is_for_everyone_and_performed_by_every_stylist(salon):
    row = salon.add()
    assert row["values"]["customer_group"] == "everyone"
    assert row["values"]["active"] is True
    assert ids(row) == {salon.stylist, salon.other_stylist}
    names = [stylist["name"] for stylist in salon.choices()["stylists"]]
    assert row["values"]["stylists"] == ", ".join(names)


def test_the_chosen_stylists_are_stored_and_changed(salon, su):
    row = salon.add(stylist_ids=[salon.other_stylist], customer_group="men")
    assert (ids(row), row["values"]["customer_group"]) == ({salon.other_stylist}, "men")
    assert ids(salon.change(row, stylist_ids=[salon.stylist])) == {salon.stylist}
    assert ids(salon.change(row, price=250)) == {salon.stylist}  # left out: stays
    nobody = salon.change(row, stylist_ids=[])
    assert (ids(nobody), nobody["values"]["stylists"]) == (set(), "")
    everyone = salon.change(row, stylist_ids=[salon.stylist, salon.other_stylist])
    assert ids(everyone) == {salon.stylist, salon.other_stylist}
    left = su.execute(
        "SELECT count(*) FROM salon.stylist_service_exclusions WHERE service_id = %s", (row["id"],)
    ).fetchone()
    assert left[0] == 0


def test_an_unknown_repeated_or_foreign_stylist_is_422_and_nothing_is_stored(salon):
    for wrong in (
        [str(uuid4())],
        [str(salon.stranger.stylist_id)],
        [salon.stylist, salon.stylist],
        ["x"],
    ):
        salon.add(expect=422, stylist_ids=wrong)
    assert salon.names() == []


def test_an_inactive_stylist_is_not_offered_and_keeps_what_is_stored(salon, su):
    row = salon.add(stylist_ids=[salon.stylist])
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.other_stylist,))
    assert [s["id"] for s in salon.choices()["stylists"]] == [salon.stylist]
    salon.change(row, stylist_ids=[salon.stylist], price=300)
    salon.change(row, expect=422, stylist_ids=[salon.other_stylist])
    su.execute("UPDATE salon.stylists SET active = true WHERE id = %s", (salon.other_stylist,))
    assert ids(salon.list()["rows"][0]) == {salon.stylist}


def test_a_deactivated_service_stays_listed_and_can_come_back(salon):
    row = salon.add()
    salon.add("Beard trim")
    assert salon.change(row, active=False)["values"]["active"] is False
    assert salon.names() == ["Beard trim", "Classic"]
    assert salon.names(status="active") == ["Beard trim"]
    assert salon.names(status="inactive") == ["Classic"]
    assert salon.change(row, active=True)["values"]["active"] is True


def test_a_name_is_taken_even_by_a_deactivated_service(salon):
    row = salon.add()
    assert salon.add("CLASSIC", expect=409)["code"] == "service_name_taken"
    salon.change(row, active=False)
    assert salon.add("classic", expect=409)["code"] == "service_name_inactive"
    other = salon.add("Beard trim")
    assert salon.change(other, expect=409, name="Classic")["code"] == "service_name_inactive"
    assert salon.change(row, name="classic")["values"]["name"] == "classic"  # its own name


def test_search_filters_sorting_and_counts(salon):
    salon.add("Classic", price=200, duration_minutes=25, customer_group="men")
    salon.add("Beard trim", price=100, duration_minutes=15, customer_group="men")
    salon.add("Head spa", price=450, duration_minutes=45, category=salon.spa)
    assert salon.names(search="bEARD") == ["Beard trim"]
    assert salon.names(search=salon.spa) == ["Head spa"]
    assert salon.names(search="%") == []
    assert salon.names(category=salon.haircut) == ["Beard trim", "Classic"]
    assert salon.names(customer_group="men", sort="price", desc=True) == ["Classic", "Beard trim"]
    assert salon.names(sort="duration") == ["Beard trim", "Classic", "Head spa"]
    assert salon.names(sort="recent")[0] == "Head spa"
    for sort in ("name", "category", "customer_group", "stylists", "status"):
        assert len(salon.names(sort=sort)) == 3
    found = salon.list(customer_group="men", limit=1)
    assert (found["total"], found["all_total"], len(found["rows"])) == (2, 3, 1)
    assert "next_cursor" in found
    assert {o["value"]: o["count"] for o in found["options"]["customer_group"]} == {
        "everyone": 1, "men": 2, "women": 0, "kids": 0,
    }
    assert {o["value"]: o["count"] for o in found["options"]["category"]} == {
        salon.haircut: 2, salon.spa: 0,
    }
    for wrong in ({"status": "x"}, {"sort": "x"}, {"customer_group": "x"}):
        salon.list(expect=422, **wrong)


def test_the_form_offers_every_active_category_and_this_salons_stylists(salon, su):
    su.execute("UPDATE platform.categories SET active = false WHERE name = %s", (salon.spa,))
    choices = salon.choices()
    assert salon.haircut in choices["categories"]
    assert salon.spa not in choices["categories"]
    assert {s["id"] for s in choices["stylists"]} == {salon.stylist, salon.other_stylist}


def test_a_retired_category_may_stay_but_not_be_chosen(salon, su):
    row = salon.add(category=salon.spa)
    su.execute("UPDATE platform.categories SET active = false WHERE name = %s", (salon.spa,))
    assert salon.change(row, category=salon.spa, price=1)["values"]["price"] == 1
    salon.add("Other", expect=422, category=salon.spa)


def test_each_real_change_is_logged_once(salon):
    row = salon.add(stylist_ids=[salon.stylist])
    salon.change(row, price=250, stylist_ids=[salon.stylist])
    salon.change(row, price=250, stylist_ids=[salon.stylist], name="Classic")  # nothing new
    salon.change(row, stylist_ids=[salon.other_stylist])
    salon.change(row, active=False)
    events = salon.events()
    assert [e[0] for e in events] == ["service.created"] + ["service.updated"] * 3
    assert events[1][1] == {"price": "250"}
    assert events[2][1] == {
        "stylists_added": [salon.other_stylist],
        "stylists_removed": [salon.stylist],
    }
    assert events[3][1] == {"active": False}


def test_another_salons_service_is_404(client, salon):
    row = salon.add()
    sent = client.patch(
        SERVICES,
        json={"id": row["id"], "values": {"active": False, "stylist_ids": []}},
        headers=bearer(salon.stranger.owner_token),
    )
    assert sent.status_code == 404
    assert salon.list()["rows"][0]["values"]["active"] is True


def test_bad_values_are_422(salon):
    for wrong in (
        {"customer_group": "pets"},
        {"price": -1},
        {"price": 1.005},
        {"duration_minutes": 0},
        {"name": " "},
        {"stylist_ids": None},
        {"active": False},  # a new service is always active
    ):
        salon.add(expect=422, **wrong)
