"""The owner's Excel template, preview and bulk upload of services, over real roles."""

from io import BytesIO
from uuid import uuid4

import openpyxl
import pytest

from app.core.permissions import Role
from app.modules.catalog import importer

from .conftest import bearer

SERVICES = "/api/v1/partner/services"
TEMPLATE = f"{SERVICES}/template"
PREVIEW = f"{SERVICES}/import/preview"
IMPORT = f"{SERVICES}/import"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(rows, *, header=None) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header if header is not None else importer.COLUMNS)
    for row in rows:
        ws.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _upload(data: bytes):
    return {"file": ("services.xlsx", data, XLSX)}


@pytest.fixture
def salon(client, su, two_tenants, people, memberships):
    """A business with two stylists and two categories, and callers for it and a stranger."""
    first, second = two_tenants
    joined = people.add(name="Kumar")
    kumar = memberships.add(joined.id, Role.STYLIST, first.id).stylist_id
    # The fixture gives every stylist the same display name; make these two distinct.
    su.execute("UPDATE salon.stylists SET display_name = 'Arun' WHERE id = %s", (first.stylist_id,))
    su.execute("UPDATE salon.stylists SET display_name = 'Kumar' WHERE id = %s", (kumar,))
    made = [f"{kind} {uuid4().hex[:8]}" for kind in ("Hair", "Spa")]
    for name in made:
        su.execute("INSERT INTO platform.categories (name) VALUES (%s)", (name,))
    owner = bearer(first.owner_token)

    class Salon:
        id = first.id
        hair, spa = made
        headers = owner
        stylist_headers = bearer(first.stylist_token)
        stranger = bearer(second.owner_token)

        def names(self):
            rows = client.get(SERVICES, headers=owner, params={"limit": 100}).json()["rows"]
            return sorted(r["values"]["name"] for r in rows)

        def stylists(self):
            got = client.get(f"{SERVICES}/choices", headers=owner).json()
            return [s["name"] for s in got["stylists"]]

        def row(self, name):
            rows = client.get(SERVICES, headers=owner, params={"limit": 100}).json()["rows"]
            return next(r["values"] for r in rows if r["values"]["name"] == name)

        def events(self):
            return su.execute(
                "SELECT action FROM audit.events WHERE tenant_id = %s AND entity_type = 'service'",
                (first.id,),
            ).fetchall()

    return Salon()


def test_the_template_downloads_as_an_xlsx_with_the_headers(client, salon):
    got = client.get(TEMPLATE, headers=salon.headers)
    assert got.status_code == 200, got.text
    assert got.headers["content-type"].startswith(XLSX)
    assert got.content.startswith(b"PK\x03\x04")
    wb = openpyxl.load_workbook(BytesIO(got.content))
    assert [c.value for c in wb.worksheets[0][1]] == importer.COLUMNS
    # The salon's categories are offered on the hidden sheet.
    assert salon.hair in [c.value for c in wb.worksheets[-1]["A"]]


def test_preview_lists_what_would_be_added_and_adds_nothing(client, salon):
    data = _xlsx(
        [
            ["Cut", 200, 30, salon.hair, "Everyone", ""],
            ["Shave", 150, 20, salon.hair, "Men", ""],
        ]
    )
    got = client.post(PREVIEW, files=_upload(data), headers=salon.headers)
    assert got.status_code == 200, got.text
    body = got.json()
    assert (body["total"], body["valid"], body["invalid"]) == (2, 2, 0)
    assert {r["name"] for r in body["adding"]} == {"Cut", "Shave"}
    assert body["problems"] == []
    assert salon.names() == []  # nothing was added


def test_preview_reports_problems_by_row(client, salon):
    data = _xlsx(
        [
            ["Cut", 200, 30, salon.hair, "Everyone", ""],  # row 2, good
            ["", "free", 0, "Wizardry", "Royalty", "Ghost"],  # row 3, several faults
        ]
    )
    body = client.post(PREVIEW, files=_upload(data), headers=salon.headers).json()
    assert body["valid"] == 1 and body["invalid"] == 1
    problem = body["problems"][0]
    assert problem["row"] == 3
    assert len(problem["messages"]) >= 4


def test_import_adds_every_row_once_as_one_audit_each(client, salon):
    data = _xlsx(
        [
            ["Cut", 200, 30, salon.hair, "Everyone", ""],
            ["Shave", 150, 20, salon.hair, "Men", ""],
        ]
    )
    got = client.post(IMPORT, files=_upload(data), headers=salon.headers)
    assert got.status_code == 201, got.text
    assert got.json() == {"added": 2}
    assert salon.names() == ["Cut", "Shave"]
    assert [e[0] for e in salon.events()] == ["service.created", "service.created"]


def test_import_is_all_or_nothing_when_a_row_is_bad(client, salon):
    data = _xlsx(
        [
            ["Cut", 200, 30, salon.hair, "Everyone", ""],
            ["Shave", "free", 20, salon.hair, "Men", ""],  # bad price
        ]
    )
    got = client.post(IMPORT, files=_upload(data), headers=salon.headers)
    assert got.status_code == 422
    assert got.json()["error"]["code"] == "import_has_problems"
    assert salon.names() == []  # neither row was added


def test_a_second_submit_of_the_same_file_adds_nothing(client, salon):
    data = _xlsx([["Cut", 200, 30, salon.hair, "Everyone", ""]])
    assert client.post(IMPORT, files=_upload(data), headers=salon.headers).status_code == 201
    again = client.post(IMPORT, files=_upload(data), headers=salon.headers)
    assert again.status_code == 422  # the name is now taken
    assert salon.names() == ["Cut"]


def test_blank_stylists_is_everyone_and_a_name_is_only_that_one(client, salon):
    one = salon.stylists()[0]
    data = _xlsx(
        [
            ["All", 200, 30, salon.hair, "Everyone", ""],
            ["Just one", 200, 30, salon.hair, "Everyone", one],
        ]
    )
    pre = client.post(PREVIEW, files=_upload(data), headers=salon.headers).json()
    assert pre["invalid"] == 0, pre["problems"]
    assert client.post(IMPORT, files=_upload(data), headers=salon.headers).status_code == 201
    # "All" (blank cell) performs with every stylist; "Just one" with only the named stylist.
    everyone = salon.row("All")["stylists"]
    assert one in everyone and len(everyone.split(", ")) == len(salon.stylists())
    assert salon.row("Just one")["stylists"] == one


def test_a_name_already_in_the_salon_is_refused_even_when_deactivated(client, salon):
    values = {"name": "Classic", "price": 50, "duration_minutes": 10, "category": salon.hair}
    client.post(SERVICES, json={"values": values}, headers=salon.headers)
    # Deactivate it; the name is still taken.
    row = client.get(SERVICES, headers=salon.headers).json()["rows"][0]
    off = {"id": row["id"], "values": {"active": False}}
    client.patch(SERVICES, json=off, headers=salon.headers)
    data = _xlsx([["classic", 200, 30, salon.hair, "Everyone", ""]])
    body = client.post(PREVIEW, files=_upload(data), headers=salon.headers).json()
    assert body["invalid"] == 1 and body["problems"][0]["row"] == 2


@pytest.mark.parametrize("url", [TEMPLATE, PREVIEW, IMPORT])
def test_the_upload_needs_the_owner_role(client, salon, url):
    method = client.get if url == TEMPLATE else client.post
    kwargs = {} if url == TEMPLATE else {"files": _upload(_xlsx([]))}
    assert method(url, **kwargs).status_code == 401  # no token
    assert method(url, headers=salon.stylist_headers, **kwargs).status_code == 403  # a stylist
