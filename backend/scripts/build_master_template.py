"""One-time: turn an original bill (.xlsx) into the master template used by the app.

    uv run python scripts/build_master_template.py "<path to original bill>.xlsx"

Keeps every format of the original (fonts, borders, widths, heights, merges, print setup).
Real business and customer details are replaced by {{placeholders}}, so the output contains
no confidential data and is safe to commit. Nothing from the original is printed.

Changes made on purpose:
- Item rows 22–33 all get the style of the original item row (row 22), for up to 12 items.
- "Sub total" moves from row 29 to row 35 (with its top border), below the 12 item rows.
- Row 38 gets the row-37 tax style so CGST + SGST can print on two lines.
- Sheet2, the cell comment and hyperlinks are removed (not visible on the printed bill).
- Stray one-row left borders on B14 and J14 are removed (they cut through the address).
"""

import re
import sys
import zipfile
from copy import copy
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles.borders import Side

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.excel import layout  # noqa: E402

ITEM_LAST_ROW = layout.ITEM_FIRST_ROW + layout.MAX_ITEMS - 1  # 33
OLD_SUBTOTAL_ROW, NEW_SUBTOTAL_ROW = 29, 35
TAX_ROWS = (37, 38)
TOTAL_ROW = 40
STRAY_BORDERS = ("B14", "J14")  # left border on one address row only, crossing the text
BODY_ROWS = range(21, 42)  # the bordered item/total area

# (cell, pattern, replacement). Patterns match labels only, never real values.
PLACEHOLDERS = [
    ("C4", r"(?s).+", "{{business_name}}"),
    ("C5", r"(?s).+", "{{business_address}}"),
    ("C6", r"(?s).+", "{{business_email}}"),
    ("C7", r"(?s)^(Phone No:).*", r"\1{{business_phone}}"),
    ("A8", r"(?s)^(GSTIN:).*", r"\1{{business_gstin}}"),
    ("A10", r"(?s)^(Serial no\. of Invoice:).*", r"\1{{invoice_no}}"),
    ("H10", r"(?s)^(DATE:).*", r"\1{{invoice_date}}"),
    ("A44", r"(?s)^(Amount in Words:\s*).*", r"\1{{amount_in_words}}"),
    ("J55", r"(?s)^(For\s+).*?(\s*)$", r"\1{{business_name}}\2"),
]
for col, prefix in (("A", "bill_to"), ("I", "ship_to")):
    PLACEHOLDERS += [
        (f"{col}13", r"(?s).+", f"{{{{{prefix}_name}}}}"),
        (f"{col}14", r"(?s).+", f"{{{{{prefix}_address1}}}}"),
        (f"{col}15", r"(?s).+", f"{{{{{prefix}_address2}}}}"),
        (f"{col}16", r"(?s).+", f"{{{{{prefix}_address3}}}}"),
        (f"{col}17", r"(?s).+", f"{{{{{prefix}_state}}}}"),
        (f"{col}18", r"(?is)^(GST\s*No:).*", rf"\1{{{{{prefix}_gstin}}}}"),
    ]

FIXED_VALUES = {
    f"I{NEW_SUBTOTAL_ROW}": "Sub total",
    f"P{NEW_SUBTOTAL_ROW}": "{{subtotal}}",
    f"I{TAX_ROWS[0]}": "{{tax1_label}}",
    f"P{TAX_ROWS[0]}": "{{tax1_amount}}",
    f"I{TAX_ROWS[1]}": "{{tax2_label}}",
    f"P{TAX_ROWS[1]}": "{{tax2_amount}}",
    f"K{TOTAL_ROW}": "Total",
    f"P{TOTAL_ROW}": "{{total}}",
    "P43": "{{total}}",
    "P44": 0,  # Loading Charges (not used, printed as 0.00 like the original)
    "P45": 0,  # Transport Charges
    "P47": "{{invoice_total}}",
}

# Safety net: no GSTIN-like codes or long digit runs may survive in the template.
LEAK_PATTERNS = [re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z]\d[A-Z0-9]{2}"), re.compile(r"\d{6,}")]


def copy_style(src, dst) -> None:
    dst.font = copy(src.font)
    dst.border = copy(src.border)
    dst.fill = copy(src.fill)
    dst.alignment = copy(src.alignment)
    dst.number_format = src.number_format
    dst.protection = copy(src.protection)


def remove_left_border(cell) -> None:
    border = copy(cell.border)
    border.left = Side()
    cell.border = border


def build(original: Path, out_dir: Path) -> None:
    wb = load_workbook(original)
    ws = wb[layout.SHEET]
    for name in wb.sheetnames:
        if name != layout.SHEET:
            del wb[name]

    for row in ws.iter_rows():
        for cell in row:
            if cell.comment is not None:
                cell.comment = None
            if cell.hyperlink is not None:
                cell.hyperlink = None

    for coord, pattern, replacement in PLACEHOLDERS:
        text = ws[coord].value
        if not isinstance(text, str) or not re.search(pattern, text):
            raise SystemExit(f"{coord}: expected label not found — is this the right file?")
        ws[coord].value = re.sub(pattern, replacement, text, count=1)

    # Body area: capture styles we move, then reset rows to the clean layout.
    old_subtotal = {col: ws.cell(OLD_SUBTOTAL_ROW, col) for col in range(9, 17)}  # I..P
    saved = {col: copy(old_subtotal[col]._style) for col in old_subtotal}
    for r in BODY_ROWS:
        for col in range(1, 17):
            cell = ws.cell(r, col)
            if cell.coordinate not in ws.merged_cells:
                cell.value = None
    for r in range(layout.ITEM_FIRST_ROW + 1, ITEM_LAST_ROW + 1):
        for col in range(1, 17):
            copy_style(ws.cell(layout.ITEM_FIRST_ROW, col), ws.cell(r, col))
    for col, style in saved.items():
        ws.cell(NEW_SUBTOTAL_ROW, col)._style = copy(style)
    for col in range(9, 12):  # I..K tax label cells
        copy_style(ws.cell(TAX_ROWS[0], col), ws.cell(TAX_ROWS[1], col))

    for coord, value in FIXED_VALUES.items():
        ws[coord].value = value

    for coord in STRAY_BORDERS:
        remove_left_border(ws[coord])

    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and any(p.search(cell.value) for p in LEAK_PATTERNS):
                raise SystemExit(f"{cell.coordinate}: still contains real data — aborting")

    wb.properties.creator = "Kanagavel Billing"
    wb.properties.lastModifiedBy = None
    wb.properties.title = None

    out_dir.mkdir(parents=True, exist_ok=True)
    wb.save(out_dir / layout.MASTER_TEMPLATE.name)

    with zipfile.ZipFile(original) as z:
        drawing = z.read("xl/drawings/drawing1.xml")
    if b"<a:t>" not in drawing:
        raise SystemExit("logo drawing not found in the original file")
    (out_dir / layout.LOGO_DRAWING.name).write_bytes(drawing)
    print(f"Master template written to {out_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    build(Path(sys.argv[1]), layout.ASSETS)
