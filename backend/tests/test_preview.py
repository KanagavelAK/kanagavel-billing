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
        "right",
        True,
    )
    assert cells[(34, 15)]["borders"]["left"] == ["medium", "#000000"]

    [logo] = sheet["drawings"]
    assert (logo["kind"], logo["text"], logo["bold"]) == ("shape", "ke", True)
    assert logo["x"] < sheet["cols"][0] and 0 < logo["y"] < sum(sheet["rows"][:3])


def test_preview_endpoint(logged_in: TestClient) -> None:
    bill = _bill(logged_in, _company(logged_in, TN))
    response = logged_in.get(f"/api/bills/{bill['id']}/excel-preview")
    assert response.status_code == 200, response.text
    texts = [c["text"] for c in response.json()["cells"]]
    assert "M/S.Sample Traders" in texts
    assert "Machine maintenance service charges" in texts
    assert logged_in.get("/api/bills/999/excel-preview").status_code == 404
