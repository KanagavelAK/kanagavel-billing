"""Fill the master invoice template with one bill and return the .xlsx bytes.

Only cell values are written; every style, size, border and print setting comes from
the template untouched, so generated bills look exactly like the original. The
exceptions: amounts with paise get 2 decimals ("63.50"), item numbers that would not fit
their narrow column shrink to fit instead of losing digits, the HSN/SAC heading is
smaller so it fits its column, long address lines carry on in the next row (smaller only
when the rows run out), an item's description takes as many item rows as it has lines (its
own, typed with Shift+Enter, and long ones carried on), and the spacing fixes every saved
bill gets too (repair.py).
"""

import io
import re
from decimal import Decimal
from functools import cache
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell import Cell
from openpyxl.styles import Alignment, Font
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.excel import fit, layout
from app.excel.document import InvoiceDocument, LineItem, Party
from app.excel.logo import restore_logo
from app.excel.repair import tidy_layout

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


def _realign(cell: Cell, **changes: object) -> None:
    a = cell.alignment
    values = {
        "horizontal": a.horizontal,
        "vertical": a.vertical,
        "wrap_text": a.wrap_text,
        "indent": a.indent,
        "text_rotation": a.text_rotation,
        "shrink_to_fit": a.shrink_to_fit,
    }
    cell.alignment = Alignment(**(values | changes))


def _resize(cell: Cell, size: float) -> None:
    font = cell.font
    cell.font = Font(
        name=font.name,
        sz=size,
        b=font.b,
        i=font.i,
        u=font.u,
        color=font.color,
        family=font.family,
        scheme=font.scheme,
    )


def _shrink_to_fit(cell: Cell, one_line: bool = False) -> None:
    # Excel won't shrink wrapped text
    _realign(cell, wrap_text=None if one_line else cell.alignment.wrap_text, shrink_to_fit=True)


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


def _box_px(ws: Worksheet, first: str, last: str) -> float:
    columns = range(column_index_from_string(first), column_index_from_string(last) + 1)
    widths = (ws.column_dimensions[get_column_letter(c)].width for c in columns)
    return sum(fit.column_px(width) for width in widths)


def _names_state(party: Party) -> bool:
    """The address already says the state ("...STATE CODE:TAMILNADU:600123")."""
    words = party.state.split()
    if not words:
        return False
    pattern = r"\b" + r"[\s.]*".join(re.escape(w) for w in words) + r"\b"
    return any(re.search(pattern, line, re.IGNORECASE) for line in party.address_lines)


def _fit_addresses(ws: Worksheet, doc: InvoiceDocument) -> tuple[float, dict[str, list[str]]]:
    """Address lines too long for their box carry on in the next row, as on the old bills.

    An address that already says the state may also use the state's row, as the old bills
    did. When the rows still run out, both boxes get smaller text.
    """
    parties = {"bill_to": doc.bill_to, "ship_to": doc.ship_to}
    rows = {
        prefix: len(layout.ADDRESS_ROWS) + (1 if _names_state(party) else 0)
        for prefix, party in parties.items()
    }
    # Both boxes break lines where the narrower one must, so they look the same side by side.
    room = min(_box_px(ws, first, last) for first, last in layout.ADDRESS_BOXES.values())
    rooms = dict.fromkeys(parties, room - fit.SPARE_PX)
    typed = {
        prefix: list(party.address_lines[: len(layout.ADDRESS_ROWS)])
        for prefix, party in parties.items()
    }

    def fitted(prefix: str, sizes: tuple[float, ...]) -> tuple[float, list[str]]:
        return fit.fit_lines(typed[prefix], rows[prefix], rooms[prefix], sizes)

    size = min(fitted(prefix, layout.ADDRESS_SIZES)[0] for prefix in parties)
    return size, {prefix: fitted(prefix, (size,))[1] for prefix in parties}


def _party_values(prefix: str, party: Party, address: list[str]) -> dict[str, CellValue]:
    lines = address + [""] * (3 - len(address))
    return {
        f"{prefix}_name": party.name,
        f"{prefix}_address1": lines[0],
        f"{prefix}_address2": lines[1],
        f"{prefix}_address3": lines[2],
        # A fourth line takes the state's row (only when the address already says the state).
        f"{prefix}_state": lines[3] if len(lines) > 3 else party.state,
        f"{prefix}_gstin": party.gstin,
    }


def _placeholder_values(
    doc: InvoiceDocument, addresses: dict[str, list[str]]
) -> dict[str, CellValue]:
    values: dict[str, CellValue] = {
        "business_name": doc.business.name,
        "business_address": doc.business.address,
        "business_email": doc.business.email,
        "business_phone": doc.business.phone,
        "business_gstin": doc.business.gstin,
        "invoice_no": doc.invoice_no,
        "invoice_date": doc.invoice_date.strftime(layout.DATE_FORMAT),
        **_party_values("bill_to", doc.bill_to, addresses["bill_to"]),
        **_party_values("ship_to", doc.ship_to, addresses["ship_to"]),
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


@cache
def _description_box() -> tuple[float, float, bool]:
    """Room for a description line in pixels, and the template's text size and boldness."""
    ws = load_workbook(layout.MASTER_TEMPLATE)[layout.SHEET]
    first, last = layout.DESCRIPTION_BOX
    font = ws[f"{first}{layout.ITEM_FIRST_ROW}"].font
    return _box_px(ws, first, last) - fit.SPARE_PX, float(font.sz), bool(font.b)


def _rows_at(descriptions: list[str], size: float) -> list[list[str]]:
    room, _, bold = _description_box()
    return [
        [
            row
            for line in text.splitlines()
            if line.strip()
            for row in fit.wrap(line, size, room, bold)
        ]
        or [""]
        for text in descriptions
    ]


def item_rows_needed(descriptions: list[str]) -> int:
    """Item rows the descriptions take at the bill's normal text size."""
    return sum(map(len, _rows_at(descriptions, _description_box()[1])))


def item_rows(descriptions: list[str]) -> tuple[float, list[list[str]]]:
    """Each description as the item rows it takes, and the text size they need.

    Smaller text only when the lines don't fit the item rows otherwise. If even that doesn't,
    each item keeps one row (as bills were before descriptions could take more than one).
    """
    normal = _description_box()[1]
    for size in (normal, *layout.SMALLER_DESCRIPTION_SIZES):
        rows = _rows_at(descriptions, size)
        if sum(map(len, rows)) <= layout.MAX_ITEMS:
            return size, rows
    return normal, [[" ".join(text.split())] for text in descriptions]


def _hsn_value(code: str) -> int | str | None:
    code = code.strip()
    if not code:
        return None
    return int(code) if code.isdigit() and not code.startswith("0") else code


def _write_items(ws: Worksheet, items: tuple[LineItem, ...]) -> None:
    cols = layout.ITEM_COLUMNS
    size, lines = item_rows([item.description for item in items])
    next_row = layout.ITEM_FIRST_ROW
    for i, (item, description) in enumerate(zip(items, lines, strict=True)):
        row = next_row  # the number, code, quantity and amounts go on the item's first row
        for offset, text in enumerate(description):
            cell = ws[f"{cols['description']}{row + offset}"]
            cell.value = text or None
            if size != _description_box()[1]:
                _resize(cell, size)
        next_row += len(description)
        ws[f"{cols['sno']}{row}"] = i + 1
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
    size, addresses = _fit_addresses(ws, doc)
    _fill_placeholders(ws, _placeholder_values(doc, addresses))
    if size != layout.ADDRESS_SIZES[0]:
        for first, _ in layout.ADDRESS_BOXES.values():
            for row in (*layout.ADDRESS_ROWS, layout.STATE_ROW):
                _resize(ws[f"{first}{row}"], size)
    _write_items(ws, doc.items)
    _resize(ws[layout.HSN_HEADING_CELL], layout.HSN_HEADING_SIZE)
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
    content = restore_logo(buffer.getvalue(), layout.LOGO_PICTURE.read_bytes(), signature)
    return tidy_layout(content)
