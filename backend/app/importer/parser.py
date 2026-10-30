"""Read one old sales bill (.xlsx typed by hand from the same template) into plain data.

The old bills share the template's layout, but rows were moved around by hand: the sub total,
tax and total lines sit anywhere between rows 28 and 47, items often skip a row, and "1no"
is typed into the Qty column. So values are found by their labels, never by fixed cells.
"""

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.worksheet import Worksheet

from app.billing.gstin import validate_gstin

_PAISE = Decimal("0.01")
_GSTIN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]")
_DATE = re.compile(r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{2,4})")
_QTY = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([A-Za-z.]*)\s*$")
_TAX = re.compile(r"\b([CSI])\s*GST\b[^0-9]*(\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
_TOTAL = re.compile(r"^\s*(sub\s*-?\s*total|total)\s*:?\s*$", re.IGNORECASE)
_EXTRA_CHARGES = re.compile(r"loading|transport", re.IGNORECASE)
_SNO = re.compile(r"^s\.?\s*no\.?$", re.IGNORECASE)  # the items header ("S.No")

ADDRESS_LINES = 3
LAST_COLUMN = 16  # P


class NotABill(ValueError):
    """The file can't be read as one of our bills; the message says why."""


@dataclass
class ParsedItem:
    description: str
    hsn_sac: str
    qty: Decimal | None
    unit: str
    rate: Decimal | None
    amount: Decimal


@dataclass
class ParsedBill:
    number: int
    bill_date: date
    company_name: str
    address_lines: list[str]
    gstin: str  # "" when the bill has none (or it couldn't be read)
    items: list[ParsedItem]
    gst_rate: Decimal
    intra_state: bool | None  # None when the bill has no tax lines
    file_subtotal: Decimal | None
    file_taxes: list[Decimal]
    file_total: Decimal | None
    warnings: list[str] = field(default_factory=list)


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return " ".join(str(value).split())


def _money(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(_PAISE, rounding=ROUND_HALF_UP)
    cleaned = re.sub(r"[,\s₹]|Rs\.?", "", str(value), flags=re.IGNORECASE)
    try:
        return Decimal(cleaned).quantize(_PAISE, rounding=ROUND_HALF_UP) if cleaned else None
    except InvalidOperation:
        return None


def _row_texts(ws: Worksheet, row: int, first: int = 1, last: int = LAST_COLUMN) -> list[str]:
    texts = []
    for col in range(first, last + 1):
        value = ws.cell(row, col).value
        if isinstance(value, str) and value.strip():
            texts.append(_text(value))
    return texts


def _amount(ws: Worksheet, row: int) -> Decimal | None:
    return _money(ws.cell(row, LAST_COLUMN).value)


def _find_row(ws: Worksheet, pattern: re.Pattern[str], rows: range, col_last: int = 16) -> int:
    for row in rows:
        if any(pattern.search(t) for t in _row_texts(ws, row, 1, col_last)):
            return row
    return 0


def _number(ws: Worksheet, filename: str) -> int:
    row = _find_row(ws, re.compile(r"invoice", re.IGNORECASE), range(1, 15))
    if row:
        for text in _row_texts(ws, row):
            match = re.search(r"invoice\s*(?:no\.?)?\s*[:\-]?\s*(\d+)", text, re.IGNORECASE)
            if match:
                return int(match.group(1))
    match = re.match(r"\s*(\d+)", filename)
    if match:
        return int(match.group(1))
    raise NotABill("No bill number found")


def _parse_date(text: str) -> date | None:
    match = _DATE.search(text)
    if not match:
        return None
    day, month, year = (int(g) for g in match.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _bill_date(ws: Worksheet) -> date:
    for row in range(1, 15):
        for col in range(1, LAST_COLUMN + 1):
            value = ws.cell(row, col).value
            if isinstance(value, datetime):
                return value.date()
            if isinstance(value, date):
                return value
            text = _text(value)
            if "date" in text.lower() and "supply" not in text.lower():
                after = text.lower().rsplit("date", 1)[1]
                found = _parse_date(after)
                if found:
                    return found
                # "DATE:" with the date typed into the next cell
                for nxt in range(col + 1, min(col + 4, LAST_COLUMN + 1)):
                    following = ws.cell(row, nxt).value
                    if isinstance(following, datetime):
                        return following.date()
                    found = _parse_date(_text(following))
                    if found:
                        return found
    raise NotABill("No bill date found")


def _join_lines(lines: list[str]) -> str:
    """Join address lines into one, adding a comma only where the line has none."""
    out = lines[0]
    for line in lines[1:]:
        out += (" " if out.endswith((",", ".", ";")) else ", ") + line
    return out


def _strip_label(text: str) -> str:
    return re.sub(r"^\s*(gst(in)?\s*(no)?\.?)\s*[:\-]?\s*", "", text, flags=re.IGNORECASE).strip()


def _receiver(ws: Worksheet) -> tuple[str, list[str], str, list[str]]:
    """(name, address lines, GSTIN, warnings) from the "Billed to" block (column A)."""
    head = _find_row(ws, re.compile(r"billed\s*to|receiver", re.IGNORECASE), range(1, 20), 8)
    if not head:
        raise NotABill('No "Details of Receiver (Billed to)" block found')
    lines: list[str] = []
    gstin_text = ""
    for row in range(head + 1, head + 9):
        text = " ".join(_row_texts(ws, row, 1, 8))
        if not text:
            continue
        if _SNO.match(_text(ws.cell(row, 1).value)):
            break  # reached the items header
        if re.search(r"\bgst", text, re.IGNORECASE):
            gstin_text = text
            break
        lines.append(text.strip())  # exactly as typed, trailing commas included
    if not lines:
        raise NotABill("The company name is empty")
    name, address = lines[0], lines[1:]
    warnings: list[str] = []
    if len(address) > ADDRESS_LINES:  # the app keeps 3 address lines; join the extra ones
        address = address[: ADDRESS_LINES - 1] + [_join_lines(address[ADDRESS_LINES - 1 :])]
    gstin = ""
    compact = re.sub(r"[\s\-]", "", _strip_label(gstin_text).upper())
    match = _GSTIN.search(compact)
    if match:
        try:
            gstin = validate_gstin(match.group())
        except ValueError:
            warnings.append(f"GSTIN {match.group()} looks mistyped (check character); left empty")
    elif gstin_text:
        warnings.append("Couldn't read the company's GSTIN")
    else:
        warnings.append("The bill has no GSTIN line")
    return name, address, gstin, warnings


def _header_row(ws: Worksheet) -> int:
    row = _find_row(ws, _SNO, range(10, 30), 3)
    if not row:
        raise NotABill('No items header ("S.No ... AMOUNT") found')
    return row


def _qty_unit(qty_value: object, unit_value: object) -> tuple[Decimal | None, str]:
    unit = _text(unit_value)
    if qty_value is None or _text(qty_value) == "":
        return None, unit
    if isinstance(qty_value, (int, float)) and not isinstance(qty_value, bool):
        qty = Decimal(str(qty_value))
        return (qty if qty > 0 else None), unit
    match = _QTY.match(str(qty_value))
    if not match:
        return None, unit
    qty = Decimal(match.group(1))
    return (qty if qty > 0 else None), unit or match.group(2).rstrip(".")


def parse_workbook(content: bytes, filename: str) -> ParsedBill:
    try:
        wb = load_workbook(io.BytesIO(content), data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError) as exc:
        raise NotABill("Not a readable .xlsx file") from exc
    ws = wb.worksheets[0]
    if not _find_row(ws, re.compile(r"tax\s*invoice", re.IGNORECASE), range(1, 6)):
        raise NotABill('Not a bill (no "TAX INVOICE" heading)')

    number = _number(ws, filename)
    bill_date = _bill_date(ws)
    name, address, gstin, warnings = _receiver(ws)
    header = _header_row(ws)

    items: list[ParsedItem] = []
    subtotal: Decimal | None = None
    taxes: list[tuple[str, Decimal, Decimal]] = []  # (C/S/I, rate, amount)
    total: Decimal | None = None
    invoice_total: Decimal | None = None
    row = header + 1
    last_row = min(ws.max_row, 70)
    while row <= last_row:
        label = " ".join(_row_texts(ws, row, 2, 15))
        amount = _amount(ws, row)
        tax = _TAX.search(label)
        if re.search(r"amount\s*in\s*words|certified", label, re.IGNORECASE) and not tax:
            # the words line shares its row with "Loading Charges"; check those cells alone
            label = " ".join(_row_texts(ws, row, 9, 15))
        if re.search(r"invoice\s*total", label, re.IGNORECASE):
            invoice_total = amount
        elif _EXTRA_CHARGES.search(label) and subtotal is not None:
            if amount:
                warnings.append(f'"{label}" of {amount} is not included (the app has no such line)')
        elif tax:
            if amount is not None:
                taxes.append((tax.group(1).upper(), Decimal(tax.group(2)), amount))
        elif _TOTAL.match(label):
            if subtotal is None and not taxes:
                subtotal = amount
            else:
                total = amount
        elif amount is not None and amount > 0 and subtotal is None and not taxes:
            description = " ".join(_row_texts(ws, row, 2, 11))
            if not description:
                warnings.append(f"Row {row} has an amount but no description; left out")
            else:
                qty, unit = _qty_unit(ws.cell(row, 13).value, ws.cell(row, 14).value)
                hsn = ws.cell(row, 12).value
                items.append(
                    ParsedItem(
                        description=description,
                        hsn_sac=_text(hsn)[:10] if hsn is not None else "",
                        qty=qty,
                        unit=unit[:10],
                        rate=_money(ws.cell(row, 15).value),
                        amount=amount,
                    )
                )
        row += 1

    if not items:
        raise NotABill("No item lines with an amount found")
    kinds = {kind for kind, _, _ in taxes}
    if kinds & {"C", "S"} and "I" in kinds:
        raise NotABill("The bill has both CGST/SGST and IGST lines")
    intra_state = None if not taxes else ("I" not in kinds)
    gst_rate = sum((rate for _, rate, _ in taxes), Decimal("0"))
    return ParsedBill(
        number=number,
        bill_date=bill_date,
        company_name=name,
        address_lines=address,
        gstin=gstin,
        items=items,
        gst_rate=gst_rate,
        intra_state=intra_state,
        file_subtotal=subtotal,
        file_taxes=[amount for _, _, amount in taxes],
        file_total=invoice_total if invoice_total else total,
        warnings=warnings,
    )
