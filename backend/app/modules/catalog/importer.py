"""Read and write the owner's Excel service sheet. No database, no HTTP.

``build_template`` writes the blank sheet the owner fills in; ``read_rows``
reads one back. The reader never trusts the file name or the declared type: it
caps the size, sniffs the leading bytes, opens the workbook read-only, and caps
the number of rows, so a crafted or enormous file is refused with a plain
``AppError`` instead of exhausting memory or raising a stack trace. With
``defusedxml`` installed, openpyxl also hardens its XML parsing against entity
expansion attacks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from uuid import UUID

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.core.errors import AppError

# The columns, in order, exactly as they appear in row 1 of the sheet.
COLUMNS = ["Service name", "Price", "Duration (minutes)", "Category", "Customer group", "Stylists"]

# The four customer groups, as the dropdown labels them (lower-cased on import).
GROUP_LABELS = ["Everyone", "Men", "Women", "Kids"]

MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MiB; a 500-row sheet is a few kilobytes
MAX_ROWS = 500

_HINTS = {
    "Service name": "Required. 1 to 120 characters.",
    "Price": "Required. A number such as 200 or 199.50.",
    "Duration (minutes)": "Required. Whole minutes from 1 to 1440.",
    "Category": "Required. Choose from the dropdown.",
    "Customer group": "Choose from the dropdown. Blank means Everyone.",
    "Stylists": "Optional. Stylist names separated by commas. Blank means every stylist.",
}


@dataclass(frozen=True)
class RawRow:
    """One data row, cells as trimmed text, with its 1-based spreadsheet row number."""

    number: int
    name: str
    price: str
    duration: str
    category: str
    customer_group: str
    stylists: str


@dataclass(frozen=True)
class Draft:
    """A row that passed every check, ready to insert."""

    number: int
    name: str
    price: Decimal
    duration_minutes: int
    category: str  # the category's canonical name
    category_id: UUID
    customer_group: str
    stylist_ids: list[UUID] | None  # None means every stylist, as in the single-service form
    stylist_names: str  # the matched names, for the preview


@dataclass(frozen=True)
class Problem:
    """Everything wrong with one row, by its spreadsheet row number."""

    row: int
    messages: list[str]


def _reject(message: str, *, code: str) -> AppError:
    return AppError(422, code=code, message=message)


def build_template(categories: list[str]) -> bytes:
    """A blank `.xlsx` with the header row, format hints and dropdowns to fill in."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Services"
    ws.append(COLUMNS)
    for index, name in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=index)
        cell.font = Font(bold=True)
        if name in _HINTS:
            cell.comment = Comment(_HINTS[name], "Template")
        ws.column_dimensions[get_column_letter(index)].width = 24

    last = MAX_ROWS + 1  # data rows are 2..501
    groups = DataValidation(type="list", formula1=f'"{",".join(GROUP_LABELS)}"', allow_blank=True)
    ws.add_data_validation(groups)
    groups.add(f"E2:E{last}")

    # Categories go on a hidden sheet, referenced by range, so a long list still fits
    # (an inline list formula is limited to 255 characters).
    lists = wb.create_sheet("Lists")
    for row, name in enumerate(categories, start=1):
        lists.cell(row=row, column=1, value=name)
    lists.sheet_state = "hidden"
    if categories:
        chosen = DataValidation(
            type="list", formula1=f"Lists!$A$1:$A${len(categories)}", allow_blank=True
        )
        ws.add_data_validation(chosen)
        chosen.add(f"D2:D{last}")

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


_GROUPS = {"everyone", "men", "women", "kids"}
_PRICE = re.compile(r"\d{1,8}(\.\d{1,2})?")
_DURATION = re.compile(r"\d{1,4}")


def validate_rows(
    rows: list[RawRow],
    *,
    categories: dict[str, tuple[str, UUID]],
    stylists: dict[str, list[tuple[UUID, str]]],
    existing: set[str],
) -> tuple[list[Draft], list[Problem]]:
    """Sort rows into ready-to-insert drafts and per-row problems. Add-only: a name
    already in the salon, or repeated earlier in the file, is a problem, not an update.

    ``categories`` and ``stylists`` are keyed by the lower-cased name; ``existing`` holds
    the lower-cased names of every service already in the salon (active and deactivated).
    """
    drafts: list[Draft] = []
    problems: list[Problem] = []
    seen: set[str] = set()  # lower-cased names already drafted from this file
    for raw in rows:
        messages: list[str] = []
        name = raw.name.strip()
        if not 1 <= len(name) <= 120 or "\x00" in name:
            messages.append("Enter a service name of 1 to 120 characters.")

        price = raw.price.strip()
        amount = Decimal(price) if _PRICE.fullmatch(price) else None
        if amount is None:
            messages.append("Enter a price such as 200 or 199.50.")

        duration = raw.duration.strip()
        minutes = int(duration) if _DURATION.fullmatch(duration) else None
        if minutes is None or not 1 <= minutes <= 1440:
            minutes = None
            messages.append("Enter whole minutes from 1 to 1440.")

        category = raw.category.strip()
        found = categories.get(category.lower())
        if not category:
            messages.append("Choose a category.")
        elif found is None:
            messages.append(f'Unknown category "{category}".')

        group = raw.customer_group.strip()
        if not group:
            group = "everyone"
        elif group.lower() in _GROUPS:
            group = group.lower()
        else:
            messages.append(f'Unknown customer group "{group}".')

        stylist_ids, stylist_names = _resolve_stylists(raw.stylists, stylists, messages)

        low = name.lower()
        if name and low in existing:
            messages.append("A service with this name already exists.")
        if name and low in seen:
            messages.append("This name appears earlier in the file.")

        if messages:
            problems.append(Problem(row=raw.number, messages=messages))
            continue
        seen.add(low)
        drafts.append(
            Draft(
                number=raw.number,
                name=name,
                price=amount,
                duration_minutes=minutes,
                category=found[0],
                category_id=found[1],
                customer_group=group,
                stylist_ids=stylist_ids,
                stylist_names=stylist_names,
            )
        )
    return drafts, problems


def _resolve_stylists(
    cell: str, stylists: dict[str, list[tuple[UUID, str]]], messages: list[str]
) -> tuple[list[UUID] | None, str]:
    """A blank cell means every stylist (``None``); otherwise each named active stylist."""
    if not cell.strip():
        return None, ""
    ids: list[UUID] = []
    names: list[str] = []
    for part in cell.split(","):
        one = part.strip()
        if not one:
            continue
        matches = stylists.get(one.lower())
        if not matches:
            messages.append(f'Unknown stylist "{one}".')
        elif len(matches) > 1:
            messages.append(f'More than one stylist is named "{one}".')
        elif matches[0][0] not in ids:  # the same name twice is not an error
            ids.append(matches[0][0])
            names.append(matches[0][1])
    return ids, ", ".join(names)


def _text(value: object) -> str:
    """A cell as trimmed text. A whole number must not gain a trailing ``.0``."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _header_ok(header: object) -> bool:
    cells = list(header or [])
    if len(cells) < len(COLUMNS):
        return False
    seen = [str(c).strip().lower() if c is not None else "" for c in cells[: len(COLUMNS)]]
    return seen == [name.lower() for name in COLUMNS]


def read_rows(data: bytes) -> list[RawRow]:
    """The data rows of an uploaded sheet, or ``AppError`` (422) for a bad file."""
    if not data:
        raise _reject("The file is empty.", code="import_empty")
    if len(data) > MAX_IMPORT_BYTES:
        raise _reject("The file is larger than 2 MiB.", code="import_too_large")
    # .xlsx is a ZIP; refuse anything else before handing bytes to the parser.
    if not data.startswith(b"PK\x03\x04"):
        raise _reject("Upload an .xlsx file saved from the template.", code="import_not_xlsx")

    try:
        wb = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises a variety of types on a bad archive
        raise _reject(
            "The file could not be read as a spreadsheet.", code="import_unreadable"
        ) from exc

    try:
        ws = wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        if not _header_ok(header):
            raise _reject(
                "The columns do not match the template. Download it again.",
                code="import_wrong_header",
            )
        out: list[RawRow] = []
        for number, values in enumerate(rows, start=2):
            cells = [_text(v) for v in list(values)[: len(COLUMNS)]]
            cells += [""] * (len(COLUMNS) - len(cells))
            if not any(cells):  # a blank row (e.g. a gap or trailing rows) is skipped
                continue
            if len(out) >= MAX_ROWS:
                raise _reject(
                    f"The file has more than {MAX_ROWS} services. Split it into smaller files.",
                    code="import_too_many_rows",
                )
            out.append(RawRow(number, *cells))
        return out
    finally:
        wb.close()
