"""Parsing and template of the owner's Excel service import (no database).

The file reader never trusts the name or the declared type: it sniffs the bytes,
caps the size and the row count, and refuses a wrong-shaped sheet with a clear
``AppError`` rather than a stack trace.
"""

from io import BytesIO

import openpyxl
import pytest

from app.core.errors import AppError
from app.modules.catalog import importer


def _book(rows, *, header=None):
    """An .xlsx with the given header (the real columns by default) and data rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header if header is not None else importer.COLUMNS)
    for row in rows:
        ws.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_template_has_the_exact_headers():
    data = importer.build_template(["Hair", "Spa"])
    wb = openpyxl.load_workbook(BytesIO(data))
    ws = wb.worksheets[0]
    header = [cell.value for cell in ws[1]]
    assert header == importer.COLUMNS


def test_template_offers_the_customer_groups_and_categories_as_dropdowns():
    data = importer.build_template(["Hair", "Spa"])
    wb = openpyxl.load_workbook(BytesIO(data))
    ws = wb.worksheets[0]
    formulas = " ".join(dv.formula1 or "" for dv in ws.data_validations.dataValidation)
    # The four groups are offered inline; the categories live on a referenced sheet.
    assert "Everyone" in formulas and "Men" in formulas
    assert any("Hair" == c.value for c in wb.worksheets[-1]["A"])


def test_reads_each_data_row_with_its_spreadsheet_row_number():
    data = _book([["Cut", 200, 30, "Hair", "Everyone", "Arun"]])
    rows = importer.read_rows(data)
    assert len(rows) == 1
    only = rows[0]
    assert only.number == 2  # row 1 is the header
    assert (only.name, only.category, only.customer_group, only.stylists) == (
        "Cut",
        "Hair",
        "Everyone",
        "Arun",
    )


def test_numbers_are_read_as_plain_strings():
    data = _book([["Cut", 199.5, 30, "Hair", "Everyone", ""]])
    only = importer.read_rows(data)[0]
    # A whole number must not gain a trailing ".0" the owner never typed.
    assert only.price == "199.5"
    assert only.duration == "30"


def test_blank_trailing_rows_are_ignored():
    data = _book(
        [
            ["Cut", 200, 30, "Hair", "Everyone", ""],
            [None, None, None, None, None, None],
            ["", "", "", "", "", ""],
        ]
    )
    assert [r.name for r in importer.read_rows(data)] == ["Cut"]


def test_a_file_that_is_not_a_spreadsheet_is_refused():
    with pytest.raises(AppError) as raised:
        importer.read_rows(b"this is not a zip at all")
    assert raised.value.status_code == 422


def test_an_empty_file_is_refused():
    with pytest.raises(AppError) as raised:
        importer.read_rows(b"")
    assert raised.value.status_code == 422


def test_a_file_over_the_size_cap_is_refused():
    with pytest.raises(AppError) as raised:
        importer.read_rows(b"PK\x03\x04" + b"\x00" * (importer.MAX_IMPORT_BYTES + 1))
    assert raised.value.status_code == 422


def test_the_wrong_header_is_refused():
    data = _book([["Cut", 200, 30, "Hair", "Everyone", ""]], header=["Nope", "Price"])
    with pytest.raises(AppError) as raised:
        importer.read_rows(data)
    assert raised.value.status_code == 422


def test_too_many_rows_is_refused():
    many = [["Cut", 200, 30, "Hair", "Everyone", ""] for _ in range(importer.MAX_ROWS + 1)]
    with pytest.raises(AppError) as raised:
        importer.read_rows(_book(many))
    assert raised.value.status_code == 422
    assert raised.value.code == "import_too_many_rows"


# --- validate_rows: a pure check over lookup maps, no database ---

from decimal import Decimal  # noqa: E402
from uuid import uuid4  # noqa: E402

HAIR, SPA = uuid4(), uuid4()
ARUN, KUMAR = uuid4(), uuid4()
CATEGORIES = {"hair": ("Hair", HAIR), "spa": ("Spa", SPA)}
# Two stylists share the name "Priya", so it is ambiguous.
STYLISTS = {"arun": [(ARUN, "Arun")], "priya": [(uuid4(), "Priya"), (uuid4(), "Priya")]}
EXISTING = {"classic cut"}


def _raw(
    number=2, name="Cut", price="200", duration="30", category="Hair", group="Everyone", stylists=""
):
    return importer.RawRow(number, name, price, duration, category, group, stylists)


def _check(rows):
    return importer.validate_rows(
        rows, categories=CATEGORIES, stylists=STYLISTS, existing=EXISTING
    )


def test_a_good_row_becomes_a_draft():
    drafts, problems = _check([_raw(stylists="Arun")])
    assert problems == []
    (draft,) = drafts
    assert draft.name == "Cut"
    assert draft.price == Decimal("200")
    assert draft.duration_minutes == 30
    assert draft.category == "Hair" and draft.category_id == HAIR
    assert draft.customer_group == "everyone"
    assert draft.stylist_ids == [ARUN]


def test_a_blank_customer_group_means_everyone():
    (draft,), problems = _check([_raw(group="")])
    assert problems == [] and draft.customer_group == "everyone"


def test_a_blank_stylists_cell_means_every_stylist():
    (draft,), _ = _check([_raw(stylists="")])
    assert draft.stylist_ids is None  # None = every stylist, as in the single-service form


def test_an_unknown_category_is_a_problem():
    drafts, problems = _check([_raw(category="Wizardry")])
    assert drafts == [] and problems[0].row == 2
    assert any("category" in m.lower() for m in problems[0].messages)


def test_a_bad_price_and_duration_are_reported_together():
    drafts, problems = _check([_raw(price="free", duration="0")])
    assert drafts == []
    assert len(problems[0].messages) == 2  # both faults on the one row


def test_a_missing_or_overlong_name_is_a_problem():
    drafts, problems = _check([_raw(name=""), _raw(number=3, name="x" * 121)])
    assert drafts == [] and {p.row for p in problems} == {2, 3}


def test_an_unknown_stylist_name_is_a_problem():
    drafts, problems = _check([_raw(stylists="Nobody")])
    assert drafts == [] and any("Nobody" in m for m in problems[0].messages)


def test_an_ambiguous_stylist_name_is_a_problem():
    drafts, problems = _check([_raw(stylists="Priya")])
    assert drafts == [] and any("Priya" in m for m in problems[0].messages)


def test_a_name_repeated_in_the_file_is_a_problem_on_the_later_row():
    drafts, problems = _check([_raw(number=2, name="Trim"), _raw(number=3, name="trim")])
    assert len(drafts) == 1 and drafts[0].number == 2
    assert problems[0].row == 3


def test_a_name_already_in_the_salon_is_a_problem():
    drafts, problems = _check([_raw(name="Classic cut")])
    assert drafts == [] and problems[0].row == 2
