"""A stylist's own price, duration, buffer and daily limit, and the public price."""

import threading
import time
from uuid import uuid4

import pytest

from app.core.permissions import Role

from .conftest import bearer

PRICING = "/api/v1/partner/stylist-pricing"


@pytest.fixture
def salon(client, su, two_tenants, people, memberships):
    """The first business with stylists Asha and Kumar and services Cut and Spa; the second with
    one service of its own."""
    first, second = two_tenants
    joined = people.add(name="Kumar")
    kumar = str(memberships.add(joined.id, Role.STYLIST, first.id).stylist_id)
    asha = str(first.stylist_id)
    for stylist, name in ((asha, "Asha"), (kumar, "Kumar")):
        su.execute("UPDATE salon.stylists SET display_name = %s WHERE id = %s", (name, stylist))
    category = su.execute(
        "INSERT INTO platform.categories (name) VALUES (%s) RETURNING id", (f"C {uuid4().hex}",)
    ).fetchone()[0]

    def service(tenant, name, price, minutes) -> str:
        return str(su.execute(
            "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
            " VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (tenant, category, name, price, minutes),
        ).fetchone()[0])

    owner = bearer(first.owner_token)

    class Salon:
        id = first.id
        other = second
        stylist_token = first.stylist_token

    Salon.asha, Salon.kumar = asha, kumar
    Salon.cut = service(first.id, "Cut", 200, 30)
    Salon.spa = service(first.id, "Spa", 500, 60)
    Salon.foreign = service(second.id, "Cut", 900, 30)

    def rows(self, **params):
        got = client.get(PRICING, params=params, headers=owner)
        assert got.status_code == 200, got.text
        return got.json()

    def row(self, stylist, service_id):
        [found] = [r for r in self.rows(limit=100)["rows"] if r["id"] == f"{stylist}:{service_id}"]
        return found["values"]

    def put(self, stylist, service_id, expect=200, version=None, **change):
        body = {"price": None, "duration_minutes": None, "buffer_minutes": 0} | change
        body["version"] = version or self.row(stylist, service_id)["version"]
        sent = client.put(f"{PRICING}/{stylist}/{service_id}", json=body, headers=owner)
        assert sent.status_code == expect, sent.text
        return sent.json()["rows"][0]["values"] if expect == 200 else sent.json()["error"]

    def reset(self, stylist, service_id, version, expect=200):
        sent = client.delete(
            f"{PRICING}/{stylist}/{service_id}", params={"version": version}, headers=owner
        )
        assert sent.status_code == expect, sent.text
        return sent.json()["rows"][0]["values"] if expect == 200 else sent.json()["error"]

    def capacity(self):
        return client.get(f"{PRICING}/capacity", headers=owner).json()["stylists"]

    def limit(self, stylist, daily_limit, previous, expect=200):
        sent = client.put(
            f"{PRICING}/capacity/{stylist}",
            json={"daily_limit": daily_limit, "previous": previous},
            headers=owner,
        )
        assert sent.status_code == expect, sent.text
        return sent.json()

    def events(self):
        return su.execute(
            "SELECT action, changes FROM audit.events WHERE tenant_id = %s"
            " AND action LIKE 'stylist%%' ORDER BY id",
            (first.id,),
        ).fetchall()

    for function in (rows, row, put, reset, capacity, limit, events):
        setattr(Salon, function.__name__, function)
    return Salon()


def names(answer) -> list[tuple[str, str]]:
    return [(r["values"]["stylist"], r["values"]["service"]) for r in answer["rows"]]


ALL = [("Asha", "Cut"), ("Asha", "Spa"), ("Kumar", "Cut"), ("Kumar", "Spa")]


def test_with_nothing_saved_every_row_follows_the_service(salon):
    answer = salon.rows()
    assert names(answer) == ALL
    assert (answer["total"], answer["all_total"]) == (4, 4)
    values = answer["rows"][0]["values"]
    assert values == {
        "stylist_id": salon.asha, "service_id": salon.cut, "stylist": "Asha", "service": "Cut",
        "price": 200.0, "duration_minutes": 30, "buffer_minutes": 0, "service_price": 200.0,
        "service_duration_minutes": 30, "own_price": False, "own_duration": False,
        "version": values["version"],
    }
    assert answer["rows"][0]["id"] == f"{salon.asha}:{salon.cut}"


def test_left_out_and_inactive_rows_are_not_listed(salon, su):
    su.execute(
        "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
        " VALUES (%s, %s, %s)",
        (salon.id, salon.kumar, salon.spa),
    )
    assert names(salon.rows()) == ALL[:3]
    su.execute("UPDATE salon.services SET active = false WHERE id = %s", (salon.cut,))
    assert names(salon.rows()) == [("Asha", "Spa")]
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.asha,))
    assert salon.rows()["all_total"] == 0


def test_search_filter_sort_and_pages(salon):
    salon.put(salon.kumar, salon.cut, price=900, duration_minutes=10, buffer_minutes=5)
    assert names(salon.rows(search="kum")) == ALL[2:]
    assert names(salon.rows(search="spa")) == [("Asha", "Spa"), ("Kumar", "Spa")]
    filtered = salon.rows(stylist_id=salon.kumar, search="Cut")
    assert (names(filtered), filtered["total"], filtered["all_total"]) == ([("Kumar", "Cut")], 1, 4)
    counts = {c["value"]: c["count"] for c in filtered["options"]["stylist_id"]}
    assert counts == {salon.asha: 1, salon.kumar: 1}
    for sort in ("price", "duration", "buffer"):
        ordered = names(salon.rows(sort=sort, desc=sort != "duration"))
        assert ordered[0] == ("Kumar", "Cut"), sort
    assert names(salon.rows(sort="service")) == [ALL[0], ALL[2], ALL[1], ALL[3]]
    first = salon.rows(limit=3)
    assert names(first) == ALL[:3]
    assert names(salon.rows(limit=3, cursor=first["next_cursor"])) == ALL[3:]


def test_terms_are_saved_changed_and_reset(salon):
    saved = salon.put(salon.asha, salon.cut, price=250.5, buffer_minutes=10)
    assert (saved["price"], saved["duration_minutes"], saved["buffer_minutes"]) == (250.5, 30, 10)
    assert (saved["own_price"], saved["own_duration"]) == (True, False)
    assert salon.row(salon.kumar, salon.cut)["price"] == 200.0

    back = salon.reset(salon.asha, salon.cut, saved["version"])
    assert (back["price"], back["buffer_minutes"], back["own_price"]) == (200.0, 0, False)

    [updated, reset] = salon.events()
    assert updated[0] == "stylist_terms.updated"
    assert updated[1]["before"] == {
        "service_id": salon.cut, "price": None, "duration_minutes": None, "buffer_minutes": 0,
    }
    assert updated[1]["after"]["price"] == 250.5
    assert reset[0] == "stylist_terms.reset"


def test_saving_what_is_stored_succeeds_and_logs_nothing(salon):
    old = salon.row(salon.asha, salon.cut)["version"]
    salon.put(salon.asha, salon.cut)
    salon.reset(salon.asha, salon.cut, "anything")
    assert salon.events() == []
    salon.put(salon.asha, salon.cut, version=old, price=250)
    # A second click of the same Save carries the old version and changes nothing.
    again = salon.put(salon.asha, salon.cut, version=old, price="250.00")
    assert again["price"] == 250.0
    assert len(salon.events()) == 1


def test_a_change_against_an_older_answer_is_409(salon, su):
    old = salon.row(salon.asha, salon.cut)["version"]
    salon.put(salon.asha, salon.cut, price=250)
    assert salon.put(salon.asha, salon.cut, 409, old, price=300)["code"] == "stale_version"
    assert salon.reset(salon.asha, salon.cut, old, 409)["code"] == "stale_version"
    current = salon.row(salon.asha, salon.cut)["version"]
    su.execute("UPDATE salon.services SET duration_minutes = 40 WHERE id = %s", (salon.cut,))
    salon.put(salon.asha, salon.cut, 409, current, price=300)  # the service changed under the form
    assert salon.row(salon.asha, salon.cut)["price"] == 250.0
    assert len(salon.events()) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"price": -1}, {"price": 1.005}, {"duration_minutes": 0}, {"duration_minutes": 1441},
        {"buffer_minutes": -1}, {"buffer_minutes": 121}, {"buffer_minutes": None},
        {"colour": "red"},
    ],
)
def test_bad_terms_are_422(salon, change):
    salon.put(salon.asha, salon.cut, 422, **change)
    assert salon.events() == []


def test_every_field_of_the_form_is_required(client, salon, two_tenants):
    owner = bearer(two_tenants[0].owner_token)
    version = salon.row(salon.asha, salon.cut)["version"]
    body = {"version": version, "price": None, "duration_minutes": None, "buffer_minutes": 0}
    for missing in body:
        partial = {key: value for key, value in body.items() if key != missing}
        sent = client.put(
            f"{PRICING}/{salon.asha}/{salon.cut}", json=partial, headers=owner
        )
        assert sent.status_code == 422, missing
    path = f"{PRICING}/capacity/{salon.asha}"
    assert client.put(path, json={"daily_limit": 3}, headers=owner).status_code == 422
    assert client.put(path, json={"previous": None}, headers=owner).status_code == 422
    deleted = client.delete(f"{PRICING}/{salon.asha}/{salon.cut}", headers=owner)
    assert deleted.status_code == 422


def test_what_is_not_the_owners_or_not_performed_is_404(salon, su):
    foreign = str(salon.other.stylist_id)
    su.execute(
        "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
        " VALUES (%s, %s, %s)",
        (salon.id, salon.kumar, salon.spa),
    )
    for stylist, service in (
        (foreign, salon.cut), (salon.asha, salon.foreign), (foreign, salon.foreign),
        (str(uuid4()), salon.cut), (salon.asha, str(uuid4())), (salon.kumar, salon.spa),
    ):
        salon.put(stylist, service, 404, "x", price=1)
        salon.reset(stylist, service, "x", 404)
    for stylist in (foreign, str(uuid4())):
        salon.limit(stylist, 5, None, 404)
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.kumar,))
    salon.limit(salon.kumar, 5, None, 404)
    assert [s["id"] for s in salon.capacity()] == [salon.asha]
    stored = su.execute(
        "SELECT (SELECT count(*) FROM salon.stylist_service_terms WHERE tenant_id = ANY(%(t)s))"
        " + (SELECT count(*) FROM salon.stylist_daily_limits WHERE tenant_id = ANY(%(t)s))",
        {"t": [salon.id, salon.other.id]},
    ).fetchone()
    assert stored == (0,)


def test_the_other_owner_sees_and_changes_nothing_of_this_salon(client, salon):
    salon.put(salon.asha, salon.cut, price=250)
    salon.limit(salon.asha, 4, None)
    theirs = bearer(salon.other.owner_token)
    listed = client.get(PRICING, params={"stylist_id": salon.asha}, headers=theirs).json()
    assert listed["rows"] == []
    people = client.get(f"{PRICING}/capacity", headers=theirs).json()["stylists"]
    assert [(p["id"], p["daily_limit"]) for p in people] == [(str(salon.other.stylist_id), None)]
    body = {"version": "x", "price": 1, "duration_minutes": None, "buffer_minutes": 0}
    path = f"{PRICING}/{salon.asha}/{salon.cut}"
    assert client.put(path, json=body, headers=theirs).status_code == 404
    assert client.delete(path, params={"version": "x"}, headers=theirs).status_code == 404
    limit = {"daily_limit": 1, "previous": 4}
    sent = client.put(f"{PRICING}/capacity/{salon.asha}", json=limit, headers=theirs)
    assert sent.status_code == 404
    assert salon.row(salon.asha, salon.cut)["price"] == 250.0


def test_a_stylist_and_a_stranger_have_no_access(client, salon):
    path = f"{PRICING}/{salon.asha}/{salon.cut}"
    body = {"version": "x", "price": 1, "duration_minutes": None, "buffer_minutes": 0}
    limit = {"daily_limit": 1, "previous": None}
    for headers, status in ((bearer(salon.stylist_token), 403), ({}, 401)):
        assert client.get(PRICING, headers=headers).status_code == status
        assert client.get(f"{PRICING}/capacity", headers=headers).status_code == status
        assert client.put(path, json=body, headers=headers).status_code == status
        assert client.delete(path, params={"version": "x"}, headers=headers).status_code == status
        sent = client.put(f"{PRICING}/capacity/{salon.asha}", json=limit, headers=headers)
        assert sent.status_code == status


def test_the_daily_limit(salon):
    assert salon.capacity() == [
        {"id": salon.asha, "name": "Asha", "daily_limit": None},
        {"id": salon.kumar, "name": "Kumar", "daily_limit": None},
    ]
    assert salon.limit(salon.asha, 8, None) == {
        "id": salon.asha, "name": "Asha", "daily_limit": 8,
    }
    salon.limit(salon.asha, 8, None)  # the same click again
    assert salon.limit(salon.asha, 3, None, 409)["error"]["code"] == "stale_version"
    for bad in (0, 101, 2.5):
        salon.limit(salon.asha, bad, 8, 422)
    assert salon.limit(salon.asha, None, 8)["daily_limit"] is None
    assert salon.capacity()[0]["daily_limit"] is None
    assert [(a, c["before"]["daily_limit"], c["after"]["daily_limit"])
            for a, c in salon.events()] == [
        ("stylist_limit.updated", None, 8), ("stylist_limit.updated", 8, None),
    ]


@pytest.mark.parametrize("write", ["terms", "reset", "limit"])
def test_a_write_waits_for_a_booking_of_that_stylist(salon, su, database, write):
    """A hold takes the stylist's lock shared; the owner's write takes it exclusive first."""
    version = salon.row(salon.asha, salon.cut)["version"]
    if write == "reset":
        version = salon.put(salon.asha, salon.cut, price=250)["version"]
    calls = {
        "terms": lambda: salon.put(salon.asha, salon.cut, version=version, price=300),
        "reset": lambda: salon.reset(salon.asha, salon.cut, version),
        "limit": lambda: salon.limit(salon.asha, 5, None),
    }
    done = []
    thread = threading.Thread(target=lambda: done.append(calls[write]()))
    with su.transaction():
        su.execute(
            "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))",
            (f"stylist:{salon.asha}",),
        )
        thread.start()
        deadline = time.monotonic() + 15
        with database.superuser() as watcher:
            while time.monotonic() < deadline:
                waiting = watcher.execute(
                    "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
                ).fetchone()
                if waiting[0]:
                    break
                time.sleep(0.05)
        assert waiting[0] == 1
        assert done == []
    thread.join(15)
    assert len(done) == 1


def public_services(client, su, salon) -> dict:
    su.execute("UPDATE salon.tenants SET approved_at = now() WHERE id = %s", (salon.id,))
    branch = su.execute(
        "INSERT INTO salon.branches (tenant_id, name, city) VALUES (%s, %s, 'Chennai')"
        " RETURNING id",
        (salon.id, f"B {uuid4().hex}"),
    ).fetchone()[0]
    su.execute(
        "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
        " VALUES (%s, %s, %s)",
        (salon.id, salon.asha, branch),
    )
    got = client.get(f"/public/salons/{branch}")
    assert got.status_code == 200, got.text
    return {s["name"]: (s["price"], s["price_varies"]) for s in got.json()["services"]}


@pytest.mark.parametrize(
    "asha, kumar, left_out, shown",
    [
        (None, None, (), (200.0, False)),
        (350, None, (), (200.0, True)),
        (350, 150, (), (150.0, True)),
        (350, 350, (), (350.0, False)),
        (350, 150, ("kumar",), (350.0, False)),
        (350, 150, ("asha", "kumar"), (200.0, False)),
    ],
)
def test_the_marketplace_shows_the_lowest_price_somebody_charges(
    client, su, salon, asha, kumar, left_out, shown
):
    for stylist, price in ((salon.asha, asha), (salon.kumar, kumar)):
        if price is not None:
            salon.put(stylist, salon.cut, price=price)
    for name in left_out:
        su.execute(
            "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
            " VALUES (%s, %s, %s)",
            (salon.id, getattr(salon, name), salon.cut),
        )
    services = public_services(client, su, salon)
    assert services["Cut"] == shown
    assert services["Spa"] == (500.0, False)


def test_an_inactive_stylists_price_is_not_shown(client, su, salon):
    salon.put(salon.kumar, salon.cut, price=150)
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.kumar,))
    assert public_services(client, su, salon)["Cut"] == (200.0, False)
