"""
Excel (.xlsx) export and import helpers, built on openpyxl.

* export_response(): a styled workbook (green header row, frozen header, filters, widths).
* read_sheet(): reads an uploaded .xlsx safely (size + row limits, header matching).
* Text that starts with = + - @ is written as plain text, so a spreadsheet can never run
  a formula someone typed into a product name ("CSV/formula injection").
"""

import io
import zipfile
from datetime import date, datetime
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000

HEADER_FILL = PatternFill("solid", fgColor="455230")
TITLE_FONT = Font(bold=True, size=14, color="455230")
HEADER_FONT = Font(bold=True, color="FFFFFF")
STRIPE_FILL = PatternFill("solid", fgColor="F4F3E2")
THIN = Side(style="thin", color="D9D9C2")
MONEY_FORMAT = '#,##0.00'
DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Convert a Python value into something safe and nice for a cell."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.replace(tzinfo=None)
    if isinstance(value, (int, float, date)):
        return value
    text = str(value)
    if text.startswith(DANGEROUS_START):
        text = "'" + text
    return text


def build_workbook(title, columns, rows, sheet_title=None):
    """columns: [(header, width, kind)] where kind is '', 'money', 'int', 'date', 'datetime' or 'text'."""
    wb = Workbook()
    ws = wb.active
    ws.title = (sheet_title or title)[:31]
    ws.append([f"StockEase · {title}"])
    ws.append([f"Exported {timezone.localtime():%d %b %Y, %H:%M}"])
    ws["A1"].font = TITLE_FONT
    ws["A2"].font = Font(italic=True, color="6B7653", size=9)
    ws.append([])
    header_row = 4
    ws.append([c[0] for c in columns])
    for idx, (header, width, kind) in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=idx)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.row_dimensions[header_row].height = 22

    count = 0
    for r, row in enumerate(rows, start=header_row + 1):
        count += 1
        for c, value in enumerate(row, start=1):
            kind = columns[c - 1][2]
            cell = ws.cell(row=r, column=c, value=safe_cell(value))
            if kind == "text":
                cell.number_format = "@"
            elif kind == "money":
                cell.number_format = MONEY_FORMAT
            elif kind == "datetime":
                cell.number_format = "dd mmm yyyy hh:mm"
            elif kind == "date":
                cell.number_format = "dd mmm yyyy"
            cell.border = Border(bottom=THIN)
            if count % 2 == 0:
                cell.fill = STRIPE_FILL
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    last_row = header_row + max(count, 1)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(columns))}{last_row}"
    return wb


def workbook_response(wb, filename):
    buffer = io.BytesIO()
    wb.save(buffer)
    response = HttpResponse(
        buffer.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


def export_response(title, filename, columns, rows):
    stamp = timezone.localdate().isoformat()
    return workbook_response(build_workbook(title, columns, rows), f"{filename}-{stamp}.xlsx")


def template_response(title, filename, columns, examples, notes):
    """Empty import template with the right headers, two example rows and a help sheet."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append([c[0] for c in columns])
    for idx, (header, width, kind) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=idx)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        ws.column_dimensions[get_column_letter(idx)].width = width
        if kind == "text":  # keep leading zeros in phone numbers / SKUs
            for r in range(2, 502):
                ws.cell(row=r, column=idx).number_format = "@"
    for row in examples:
        ws.append([safe_cell(v) for v in row])
    ws.freeze_panes = "A2"
    help_ws = wb.create_sheet("How to use")
    help_ws.column_dimensions["A"].width = 110
    help_ws.append([f"StockEase · Import {title}"])
    help_ws["A1"].font = TITLE_FONT
    for line in notes + [
        "Keep the first row (the headers) exactly as it is. Delete the example rows before importing.",
        f"Up to {MAX_ROWS} rows and 2 MB per file. If any row has a problem, nothing is imported and you see which rows to fix.",
    ]:
        help_ws.append([line])
    return workbook_response(wb, f"{filename}-import-template.xlsx")


class SheetError(Exception):
    pass


def _clean_header(value):
    return " ".join(str(value or "").replace("*", "").split()).strip().lower()


def read_sheet(upload, columns, required):
    """Return a list of (excel_row_number, {header: value}) from an uploaded .xlsx file.

    The header row may be the first row, or the 4th row of a file exported by StockEase.
    """
    if upload is None:
        raise SheetError("Choose an Excel file (.xlsx) to import.")
    if not upload.name.lower().endswith(".xlsx"):
        raise SheetError("Only Excel .xlsx files can be imported.")
    if upload.size > MAX_UPLOAD_BYTES:
        raise SheetError("The file is too large. The limit is 2 MB.")
    head = upload.read(4)
    upload.seek(0)
    if head != b"PK\x03\x04":
        raise SheetError("This doesn't look like a real .xlsx file.")
    try:
        wb = load_workbook(upload, read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError):
        raise SheetError("The Excel file could not be opened. Save it again as .xlsx and retry.")
    ws = wb.worksheets[0]
    expected = {_clean_header(c[0]): c[0] for c in columns}

    rows_iter = ws.iter_rows(values_only=True)
    header_map, header_row = None, 0
    for number, row in enumerate(rows_iter, start=1):
        cleaned = [_clean_header(v) for v in row]
        if any(c in expected for c in cleaned):
            header_map = {i: expected[c] for i, c in enumerate(cleaned) if c in expected}
            header_row = number
            break
        if number >= 6:
            break
    if not header_map:
        raise SheetError("The header row was not found. Download the template and keep its first row.")
    missing = [h for h in required if h not in header_map.values()]
    if missing:
        raise SheetError("Missing column(s): " + ", ".join(missing) + ".")

    result = []
    for number, row in enumerate(rows_iter, start=header_row + 1):
        record = {header: row[i] if i < len(row) else None for i, header in header_map.items()}
        if all(v in (None, "") for v in record.values()):
            continue
        result.append((number, record))
        if len(result) > MAX_ROWS:
            raise SheetError(f"Too many rows. Import at most {MAX_ROWS} rows at a time.")
    wb.close()
    if not result:
        raise SheetError("The file has no data rows.")
    return result


# ---------------------------------------------------------------------------
# Cell value parsing for imports
# ---------------------------------------------------------------------------
def as_text(value, max_length=None):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if text.startswith("'"):
        text = text[1:]
    return text[:max_length] if max_length else text


def as_phone(value):
    """Excel often drops the leading 0 of a phone number (1712345678 -> 01712345678)."""
    text = as_text(value).replace(" ", "")
    if text.isdigit() and len(text) == 10 and text.startswith("1"):
        text = "0" + text
    return text


def as_decimal(value, field, required=True):
    if value in (None, ""):
        if required:
            raise ValueError(f"{field} is required.")
        return None
    try:
        number = Decimal(str(value).replace(",", "").strip())
    except Exception:
        raise ValueError(f"{field} must be a number.")
    if number < 0:
        raise ValueError(f"{field} can't be negative.")
    return number.quantize(Decimal("0.01"))


def as_int(value, field, default=None):
    if value in (None, ""):
        if default is None:
            raise ValueError(f"{field} is required.")
        return default
    try:
        number = Decimal(str(value).strip())
    except Exception:
        raise ValueError(f"{field} must be a whole number.")
    if number != number.to_integral_value() or number < 0:
        raise ValueError(f"{field} must be a whole number (0 or more).")
    return int(number)
