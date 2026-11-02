"""File and folder naming for stored documents.

Layout (year = financial year start, e.g. Apr 2025–Mar 2026 → "2025"):

    <root>/<year>/Bills/<Company>/<no>-<Company>-<no>.xlsx
    <root>/<year>/All Bills/<no>-<Company>-<no>.xlsx    (a copy of every bill, in number order)
    <root>/<year>/PDF Bills/<Company>/<no>-<Company>-<no>.pdf
    <root>/<year>/Signed Copies/<Company>/...
    <root>/<year>/Purchase Bills/<Supplier>/...
    <root>/signature.png                                (printed on new bills)
"""

import re
from datetime import date
from pathlib import Path

BILLS = "Bills"
ALL_BILLS = "All Bills"
PDF_BILLS = "PDF Bills"
SIGNED_COPIES = "Signed Copies"
SIGNATURE_FILE = "signature.png"
PURCHASE_BILLS = "Purchase Bills"

# A name appears in both the folder and the file: Excel can't open paths over 218 characters.
MAX_NAME = 60

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_name(name: str) -> str:
    """Make a company/supplier name safe as a Windows file or folder name."""
    cleaned = _INVALID_CHARS.sub("-", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:MAX_NAME].rstrip(". ")
    if not cleaned:
        return "Unnamed"
    if cleaned.split(".")[0].upper() in _RESERVED:
        cleaned = f"{cleaned}_"
    return cleaned


def fy_start_year(day: date, start_month: int = 4) -> int:
    return day.year if day.month >= start_month else day.year - 1


def bill_filename(invoice_no: str, company: str) -> str:
    return f"{invoice_no}-{safe_name(company)}-{invoice_no}.xlsx"


def document_folder(root: Path, kind: str, day: date, party: str) -> Path:
    return root / str(fy_start_year(day)) / kind / safe_name(party)
