"""Bills saved before the template fix lose the stray line through the address."""

import io
import zipfile
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Border, Side

from app.excel import layout
from app.excel.renderer import render_invoice
from app.excel.repair import repair_bill, repair_saved_bills
from tests.sample_data import ONE_SERVICE, TN_COMPANY, make_invoice

MEDIUM = Side(style="medium")


def _with_left_border(cells: list[str]) -> bytes:
    wb = load_workbook(layout.MASTER_TEMPLATE)
    ws = wb[layout.SHEET]
    for ref in cells:
        old = ws[ref].border
        ws[ref].border = Border(left=MEDIUM, right=old.right, top=old.top, bottom=old.bottom)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _left(content: bytes, ref: str) -> str | None:
    return load_workbook(io.BytesIO(content))[layout.SHEET][ref].border.left.style


def test_stray_line_removed_and_rest_kept() -> None:
    old = _with_left_border(["B14", "J14"])
    fixed = repair_bill(old)
    assert fixed is not None
    assert _left(fixed, "B14") is None and _left(fixed, "J14") is None
    before = load_workbook(io.BytesIO(old))[layout.SHEET]
    after = load_workbook(io.BytesIO(fixed))[layout.SHEET]
    for row in before["A1:P61"]:
        for cell in row:
            if cell.coordinate in ("B14", "J14"):
                continue
            other = after[cell.coordinate]
            assert other.value == cell.value, cell.coordinate
            assert repr(other.border) == repr(cell.border), cell.coordinate
            assert repr(other.font) == repr(cell.font), cell.coordinate
    assert repair_bill(fixed) is None  # already clean


def test_real_vertical_line_kept() -> None:
    fixed = repair_bill(_with_left_border(["B13", "B14", "B15"]))
    assert _left(fixed, "B14") == "medium"


def test_long_names_on_one_line() -> None:
    old = _with_left_border([])  # the old template: names wrap
    fixed = repair_bill(old)
    ws = load_workbook(io.BytesIO(fixed))[layout.SHEET]
    for ref in layout.PARTY_NAME_CELLS:
        a = ws[ref].alignment
        assert a.shrink_to_fit and not a.wrap_text, ref
        before = load_workbook(io.BytesIO(old))[layout.SHEET][ref].alignment
        assert (a.horizontal, a.vertical) == (before.horizontal, before.vertical)
    assert ws["A14"].alignment.horizontal == "left"  # other cells keep their style


def test_clean_bill_untouched() -> None:
    assert repair_bill(render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))) is None
    assert repair_bill(b"not an xlsx") is None


def test_other_parts_unchanged() -> None:
    old = _with_left_border(["B14"])
    fixed = repair_bill(old)
    with zipfile.ZipFile(io.BytesIO(old)) as a, zipfile.ZipFile(io.BytesIO(fixed)) as b:
        assert a.namelist() == b.namelist()
        changed = [n for n in a.namelist() if a.read(n) != b.read(n)]
        assert sorted(changed) == ["xl/styles.xml", "xl/worksheets/sheet1.xml"]
        assert b.testzip() is None


def test_saved_bills_repaired_in_place(tmp_path: Path) -> None:
    bill = tmp_path / "2026" / "Bills" / "Sample Traders" / "001-Sample Traders-001.xlsx"
    bill.parent.mkdir(parents=True)
    bill.write_bytes(_with_left_border(["B14", "J14"]))
    signed = tmp_path / "2026" / "Signed Copies" / "001-Sample Traders-001.xlsx"
    signed.parent.mkdir(parents=True)
    signed.write_bytes(_with_left_border(["B14"]))

    assert repair_saved_bills(tmp_path) == 1
    assert _left(bill.read_bytes(), "B14") is None
    assert _left(signed.read_bytes(), "B14") == "medium"  # only bill files are touched
    assert repair_saved_bills(tmp_path) == 0
