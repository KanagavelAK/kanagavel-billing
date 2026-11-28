"""The Excel preview: the saved bill described cell by cell for the browser."""

from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.excel.preview import display_text, sheet_preview
from app.excel.renderer import render_invoice
from tests.sample_data import TN_COMPANY, TWELVE_ITEMS, make_invoice
from tests.test_bills import TN, _bill, _company


@pytest.mark.parametrize(
    ("value", "fmt", "text"),
    [
        (25000, "General", "25000"),
        (63.5, "General", "63.5"),
        (0.1 + 0.2, "General", "0.3"),
        (63.5, "0.00", "63.50"),
        (64900, "#,##0.00", "64,900.00"),
        (0.18, "0%", "18%"),
        (1234.5, '"Rs. "#,##0.00', "Rs. 1,234.50"),
        (-5, "0.00;(0.00)", "(5.00)"),
        (date(2026, 3, 2), "dd/mm/yyyy", "02/03/2026"),
        (date(2026, 3, 2), "d-mmm-yy", "2-Mar-26"),
        (datetime(2026, 3, 2, 14, 5), "dd/mm/yyyy hh:mm", "02/03/2026 14:05"),
        ("TAX INVOICE", "General", "TAX INVOICE"),
    ],
)
def test_number_formats(value, fmt: str, text: str) -> None:
    assert display_text(value, fmt)[0] == text


def test_generated_bill(tmp_path: Path) -> None:
    path = tmp_path / "bill.xlsx"
    path.write_bytes(render_invoice(make_invoice(TN_COMPANY, TWELVE_ITEMS)))
    sheet = sheet_preview(path)

    assert (len(sheet["cols"]), len(sheet["rows"])) == (16, 61)  # print area A1:P61
    assert sheet["cols"][1] == 125  # column B: stored width 17.86, as Excel shows it
    cells = {(c["r"], c["c"]): c for c in sheet["cells"]}
    title = cells[(0, 0)]
    assert (title["text"], title["colspan"]) == ("TAX INVOICE", 16)
    assert title["style"]["bold"] and title["style"]["italic"]
    assert cells[(9, 0)]["text"] == "Serial no. of Invoice:001"
    rate = cells[(21, 14)]  # first item's rate
    assert (rate["text"], rate["kind"], rate["style"]["h"], rate["style"]["shrink"]) == (
        "150",
        "n",
        "center",  # rates are centred (repair._tidy_layout)
        True,
    )
    assert cells[(34, 15)]["borders"]["left"] == ["medium", "#000000"]

    [logo] = sheet["drawings"]
    assert logo["kind"] == "picture" and logo["src"].startswith("data:image/png;base64,")
    assert logo["x"] < sheet["cols"][0] and 0 < logo["y"] < sum(sheet["rows"][:3])


def test_preview_endpoint(logged_in: TestClient) -> None:
    bill = _bill(logged_in, _company(logged_in, TN))
    response = logged_in.get(f"/api/bills/{bill['id']}/excel-preview")
    assert response.status_code == 200, response.text
    texts = [c["text"] for c in response.json()["cells"]]
    assert "M/S.Sample Traders" in texts
    assert "Machine maintenance service charges" in texts
    assert logged_in.get("/api/bills/999/excel-preview").status_code == 404


def _cell(sheet: dict, r: int, c: int) -> dict:
    return next(x for x in sheet["cells"] if (x["r"], x["c"]) == (r, c))


def test_text_shown_as_excel_shows_it(tmp_path: Path) -> None:
    """Rules checked against Excel's own output (made-up workbook, like the old bills)."""
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    wb.create_sheet("Sheet2")
    hidden = wb.create_sheet("Old")
    hidden.sheet_state = "hidden"
    # Wrapped and centred, with many spaces typed after: the spaces don't count.
    ws["A1"] = "For Sample Enterprises" + " " * 200
    ws["A1"].alignment = Alignment(horizontal="center", wrap_text=True)
    # Two lines in a cell without wrap: Excel shows them run together on one line.
    ws["A2"] = "Short text\nsecond"
    # Two lines with wrap: kept as two lines (the browser shows the first if it overflows).
    ws["A3"] = "GSTIN:SAMPLE\nINVOICE NO:01"
    ws["A3"].alignment = Alignment(wrap_text=True)
    # Mixed formatting in one cell.
    ws["A4"] = CellRichText(["   ", TextBlock(InlineFont(b=True, sz=16), "Description")])
    ws["A5"] = "With a note"
    ws["A5"].comment = Comment("Checked", "owner")
    path = tmp_path / "old.xlsx"
    wb.save(path)

    sheet = sheet_preview(path)
    assert _cell(sheet, 0, 0)["text"] == "For Sample Enterprises"
    assert _cell(sheet, 1, 0)["text"] == "Short textsecond"
    assert _cell(sheet, 2, 0)["text"] == "GSTIN:SAMPLE\nINVOICE NO:01"
    runs = _cell(sheet, 3, 0)["runs"]
    assert runs[0] == {"text": "   "}
    assert runs[1]["text"] == "Description" and runs[1]["bold"] is True and runs[1]["size"] == 16
    assert _cell(sheet, 4, 0)["note"] == "Checked"
    assert sheet["sheets"] == ["Sheet1", "Sheet2"]  # hidden sheets have no tab
