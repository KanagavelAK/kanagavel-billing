"""Fill the master invoice template with one bill and return the .xlsx bytes.

Only cell values are written; every style, size, border and print setting comes from
the template untouched, so generated bills look exactly like the original. The
exceptions: amounts with paise get 2 decimals ("63.50"), item numbers that would not fit
their narrow column shrink to fit instead of losing digits, and the HSN/SAC heading is
smaller so it fits its column.
"""

import io
import re
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell import Cell
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet

from app.excel import layout
from app.excel.document import InvoiceDocument, LineItem, Party
from app.excel.logo import restore_logo

_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")

CellValue = str | Decimal | None


class InvoiceRenderError(ValueError):
    pass


def _is_whole(value: Decimal) -> bool:
    return value == value.to_integral_value()


def _number(value: Decimal) -> int | float:
    """Whole amounts are written as 25000 (like the original bills)."""
    return int(value) if _is_whole(value) else float(value)


def _set_money(cell: Cell, value: Decimal) -> None:
    """Whole rupees keep the template's look (25000); paise always show 2 decimals."""
    cell.value = _number(value)
    if not _is_whole(value) and cell.number_format == "General":
        cell.number_format = "0.00"
    _shrink_to_fit(cell)  # big totals get smaller text instead of "####"


def _shrink_to_fit(cell: Cell, one_line: bool = False) -> None:
    a = cell.alignment
    cell.alignment = Alignment(
        horizontal=a.horizontal,
        vertical=a.vertical,
        wrap_text=None if one_line else a.wrap_text,  # Excel won't shrink wrapped text
        indent=a.indent,
        text_rotation=a.text_rotation,
        shrink_to_fit=True,
    )


def _set_item_number(cell: Cell, value: Decimal | None, money: bool) -> None:
    if value is None:
        cell.value = None
        return
    if money:
        _set_money(cell, value)
    else:
        cell.value = _number(value)
    # The Qty and Rate columns are narrow (about 4 digits at this font size). Shrink to fit
    # only takes effect when a number doesn't fit; Excel would otherwise show "####".
    _shrink_to_fit(cell)


def _party_values(prefix: str, party: Party) -> dict[str, CellValue]:
    lines = list(party.address_lines[:3]) + [""] * (3 - len(party.address_lines[:3]))
    return {
        f"{prefix}_name": party.name,
        f"{prefix}_address1": lines[0],
        f"{prefix}_address2": lines[1],
        f"{prefix}_address3": lines[2],
        f"{prefix}_state": party.state,
        f"{prefix}_gstin": party.gstin,
    }


def _placeholder_values(doc: InvoiceDocument) -> dict[str, CellValue]:
    values: dict[str, CellValue] = {
        "business_name": doc.business.name,
        "business_address": doc.business.address,
        "business_email": doc.business.email,
        "business_phone": doc.business.phone,
        "business_gstin": doc.business.gstin,
        "invoice_no": doc.invoice_no,
        "invoice_date": doc.invoice_date.strftime(layout.DATE_FORMAT),
        **_party_values("bill_to", doc.bill_to),
        **_party_values("ship_to", doc.ship_to),
        "subtotal": doc.subtotal,
        "total": doc.total,
        "invoice_total": doc.total,
        "amount_in_words": doc.amount_in_words,
    }
    for i in range(layout.MAX_TAX_LINES):
        line = doc.tax_lines[i] if i < len(doc.tax_lines) else None
        values[f"tax{i + 1}_label"] = line.label if line else None
        values[f"tax{i + 1}_amount"] = line.amount if line else None
    return values


def _fill_placeholders(ws: Worksheet, values: dict[str, CellValue]) -> None:
    for row in ws.iter_rows():
        for cell in row:
            text = cell.value
            if not isinstance(text, str) or "{{" not in text:
                continue
            keys = _PLACEHOLDER.findall(text)
            missing = [k for k in keys if k not in values]
            if missing:
                raise InvoiceRenderError(f"{cell.coordinate}: no value for {missing}")
            whole = _PLACEHOLDER.fullmatch(text)
            if whole:
                value = values[whole.group(1)]
                if isinstance(value, Decimal):
                    _set_money(cell, value)
                else:
                    cell.value = value or None
            else:
                cell.value = _PLACEHOLDER.sub(lambda m: str(values[m.group(1)] or ""), text)


def _hsn_value(code: str) -> int | str | None:
    code = code.strip()
    if not code:
        return None
    return int(code) if code.isdigit() and not code.startswith("0") else code


def _write_items(ws: Worksheet, items: tuple[LineItem, ...]) -> None:
    cols = layout.ITEM_COLUMNS
    for i, item in enumerate(items):
        row = layout.ITEM_FIRST_ROW + i
        ws[f"{cols['sno']}{row}"] = i + 1
        ws[f"{cols['description']}{row}"] = item.description
        ws[f"{cols['hsn_sac']}{row}"] = _hsn_value(item.hsn_sac)
        _set_item_number(ws[f"{cols['qty']}{row}"], item.qty, money=False)
        ws[f"{cols['unit']}{row}"] = item.unit or None
        _set_item_number(ws[f"{cols['rate']}{row}"], item.rate, money=True)
        _set_item_number(ws[f"{cols['amount']}{row}"], item.amount, money=True)


def render_invoice(
    doc: InvoiceDocument, template: Path = layout.MASTER_TEMPLATE, signature: bytes | None = None
) -> bytes:
    if not doc.items:
        raise InvoiceRenderError("a bill needs at least one item")
    if len(doc.items) > layout.MAX_ITEMS:
        raise InvoiceRenderError(f"a bill can have at most {layout.MAX_ITEMS} items")
    if len(doc.tax_lines) > layout.MAX_TAX_LINES:
        raise InvoiceRenderError(f"a bill can have at most {layout.MAX_TAX_LINES} tax lines")

    wb = load_workbook(template)
    ws = wb[layout.SHEET]
    _fill_placeholders(ws, _placeholder_values(doc))
    _write_items(ws, doc.items)
    heading = ws[layout.HSN_HEADING_CELL]
    font = heading.font
    heading.font = Font(
        name=font.name,
        sz=layout.HSN_HEADING_SIZE,
        b=font.b,
        color=font.color,
        family=font.family,
        scheme=font.scheme,
    )
    _shrink_to_fit(ws[layout.AMOUNT_IN_WORDS_CELL])  # long lakh/crore wording stays in its box
    for ref in layout.PARTY_NAME_CELLS:
        _shrink_to_fit(ws[ref], one_line=True)
    # Typed text starting with "=" is text. As a formula, Excel would report the file as damaged.
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"

    buffer = io.BytesIO()
    wb.save(buffer)
    return restore_logo(buffer.getvalue(), layout.LOGO_PICTURE.read_bytes(), signature)
