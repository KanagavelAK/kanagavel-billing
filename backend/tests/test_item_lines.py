"""Items of several lines: Shift+Enter in the editor, long lines carried on, the 6-month rule."""

import io
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.bills import router as bills_router
from app.bills.service import lines_allowed_from
from app.core.config import Settings
from app.excel import fit, layout, renderer
from app.excel.document import LineItem
from app.excel.renderer import item_rows, item_rows_needed, render_invoice
from tests.sample_data import TN_COMPANY, make_invoice
from tests.test_bills import SERVICE, TN, _company, _sheet

FRONTEND = Path(__file__).resolve().parents[2] / "frontend/src/features/bills/itemLines.ts"
TODAY = date(2026, 11, 28)  # bills from 28/05/2026 on may have items of several lines

TWO_LINES = "Printing machine micro set side lay unit\nwith roller assembly"
LONG = (
    "Printing machine complete overhaul with new side lay unit, roller assembly, "
    "gripper bar and suction head"
)


def _items(*descriptions: str) -> list[LineItem]:
    return [LineItem(description=d, amount=Decimal("1000")) for d in descriptions]


def _rows(ws, first: int = 22, last: int = 33) -> list[tuple]:
    return [
        (ws[f"A{r}"].value, ws[f"B{r}"].value, ws[f"P{r}"].value) for r in range(first, last + 1)
    ]


# --- On the bill ---------------------------------------------------------------------------


def test_extra_lines_go_under_the_same_item() -> None:
    xlsx = render_invoice(make_invoice(TN_COMPANY, _items(TWO_LINES, "Sucker cylinder head")))
    ws = load_workbook(io.BytesIO(xlsx))[layout.SHEET]
    assert _rows(ws, 22, 25) == [
        (1, "Printing machine micro set side lay unit", 1000),
        (None, "with roller assembly", None),  # no number, no amount: still item 1
        (2, "Sucker cylinder head", 1000),
        (None, None, None),
    ]


def test_long_description_carries_on_in_the_next_row() -> None:
    size, rows = item_rows([LONG])
    assert size == 16 and len(rows[0]) == 2
    assert " ".join(rows[0]) == LONG
    room = renderer._description_box()[0]
    assert all(fit.text_px(row, 16, bold=True) <= room for row in rows[0])


def test_one_line_items_print_as_before() -> None:
    xlsx = render_invoice(make_invoice(TN_COMPANY, _items("Bolt", "Nut")))
    ws = load_workbook(io.BytesIO(xlsx))[layout.SHEET]
    assert _rows(ws, 22, 24) == [(1, "Bolt", 1000), (2, "Nut", 1000), (None, None, None)]
    assert ws["B22"].font.sz == 16


def test_twelve_lines_fill_the_bill() -> None:
    descriptions = [TWO_LINES] * 6
    assert item_rows_needed(descriptions) == 12
    xlsx = render_invoice(make_invoice(TN_COMPANY, _items(*descriptions)))
    ws = load_workbook(io.BytesIO(xlsx))[layout.SHEET]
    numbers = [ws[f"A{r}"].value for r in range(22, 34)]
    assert numbers == [1, None, 2, None, 3, None, 4, None, 5, None, 6, None]


def _just_too_long() -> str:
    """A description one size smaller fits on one line, but not at the normal size."""
    room = renderer._description_box()[0]
    words, text = LONG.split(), ""
    while fit.text_px(text, 16, bold=True) <= room:
        text = f"{text} {words.pop(0)}".strip()
    assert fit.text_px(text, 15, bold=True) <= room
    return text


def test_too_many_lines_get_smaller_rather_than_lost() -> None:
    """Only for older bills edited again: new ones can't be saved with too many lines."""
    size, rows = item_rows([_just_too_long()] * 7)  # 14 rows at the normal size
    assert (size, [len(r) for r in rows]) == (15, [1] * 7)
    size, rows = item_rows([LONG] * 7)  # too long even when smaller: one row each, as before
    assert (size, rows) == (16, [[LONG]] * 7)


# --- When saving ---------------------------------------------------------------------------


@pytest.fixture
def today(monkeypatch: pytest.MonkeyPatch) -> date:
    monkeypatch.setattr(bills_router, "local_today", lambda settings: TODAY)
    return TODAY


def test_six_months_back() -> None:
    assert lines_allowed_from(date(2026, 11, 28)) == date(2026, 5, 28)
    assert lines_allowed_from(date(2026, 8, 31)) == date(2026, 2, 28)  # no 31 February
    assert lines_allowed_from(date(2026, 3, 15)) == date(2025, 9, 15)


@pytest.mark.usefixtures("today")
def test_recent_bill_saves_several_lines(logged_in: TestClient, settings: Settings) -> None:
    company = _company(logged_in, TN)
    item = {**SERVICE, "description": "  First line  \n\n  second line "}
    response = logged_in.post(
        "/api/bills", json={"company_id": company, "bill_date": "2026-05-28", "items": [item]}
    )
    assert response.status_code == 201, response.text
    bill = response.json()
    assert bill["items"][0]["description"] == "First line\nsecond line"  # tidied, no empty line
    ws = _sheet(settings, bill)
    assert (ws["A22"].value, ws["B22"].value, ws["B23"].value, ws["A23"].value) == (
        1,
        "First line",
        "second line",
        None,
    )


@pytest.mark.usefixtures("today")
def test_older_bill_keeps_one_line_per_item(logged_in: TestClient) -> None:
    company = _company(logged_in, TN)
    item = {**SERVICE, "description": "First line\nsecond line"}
    response = logged_in.post(
        "/api/bills", json={"company_id": company, "bill_date": "2026-05-27", "items": [item]}
    )
    assert response.status_code == 422
    assert "Bills dated before 28/05/2026 keep each item to one line" in response.json()["detail"]
    long_item = {**SERVICE, "description": "x" * 81}
    response = logged_in.post(
        "/api/bills", json={"company_id": company, "bill_date": "2026-05-27", "items": [long_item]}
    )
    assert response.status_code == 422


@pytest.mark.usefixtures("today")
def test_lines_must_fit_the_bill(logged_in: TestClient) -> None:
    company = _company(logged_in, TN)
    items = [{**SERVICE, "description": "a\nb\nc"}] * 5  # 15 lines
    response = logged_in.post(
        "/api/bills", json={"company_id": company, "bill_date": "2026-12-01", "items": items}
    )
    assert response.status_code == 422
    assert "need 15 lines on the bill, but it has room for 12" in response.json()["detail"]


# --- The edit page counts lines the same way ------------------------------------------------


def _ts_number(name: str) -> float:
    return float(re.search(rf"export const {name} = ([\d.]+);", FRONTEND.read_text()).group(1))


def test_edit_page_measures_like_the_bill() -> None:
    source = FRONTEND.read_text()
    table = re.search(r"const BOLD = \[(.*?)\];", source, re.S).group(1)
    assert tuple(int(n) for n in re.findall(r"\d+", table)) == fit._BOLD
    room, size, bold = renderer._description_box()
    assert (_ts_number("DESCRIPTION_ROOM_PX"), _ts_number("DESCRIPTION_SIZE"), bold) == (
        room,
        size,
        True,
    )
    assert _ts_number("ITEM_ROWS") == layout.MAX_ITEMS
    assert _ts_number("LINES_MONTHS") == 6
