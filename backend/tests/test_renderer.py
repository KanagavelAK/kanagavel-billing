"""The generated bill must keep every format of the master template (and so of the original)."""

import io
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.excel import layout
from app.excel.document import LineItem
from app.excel.renderer import InvoiceRenderError, render_invoice
from tests.sample_data import KA_COMPANY, ONE_SERVICE, TN_COMPANY, TWELVE_ITEMS, make_invoice

PRINT_RANGE = "A1:P61"


def _sheet(xlsx: bytes) -> Worksheet:
    return load_workbook(io.BytesIO(xlsx))[layout.SHEET]


def _style(cell) -> tuple:
    return (
        repr(cell.font),
        repr(cell.border),
        repr(cell.fill),
        repr(cell.alignment),
        cell.number_format,
        repr(cell.protection),
    )


# Number cells get "shrink to fit" (only visible when a number is too wide).
_SHRINK_OK = {f"{col}{r}" for r in range(22, 34) for col in "MOP"} | {
    "P35",
    "P37",
    "P38",
    "P40",
    "P43",
    "P47",
    "A44",
}


def _without_shrink(style: tuple) -> tuple:
    return tuple(part.replace("shrinkToFit=True", "shrinkToFit=None") for part in style)


def _without_wrap(style: tuple) -> tuple:
    return tuple(part.replace("wrapText=True", "wrapText=None") for part in style)


def assert_same_format(
    actual: Worksheet, expected: Worksheet, skip: set[str] = frozenset()
) -> None:
    for row in expected[PRINT_RANGE]:
        for cell in row:
            if cell.coordinate in skip or cell.coordinate == layout.HSN_HEADING_CELL:
                continue  # the heading is smaller on purpose (see test_bill_outputs)
            other = actual[cell.coordinate]
            got = _style(other)
            want = _style(cell)
            if cell.coordinate in _SHRINK_OK:
                got = _without_shrink(got)
            if cell.coordinate in layout.PARTY_NAME_CELLS:  # one line, shrunk to fit
                got = _without_wrap(_without_shrink(got))
                want = _without_wrap(_without_shrink(want))
            assert got == want, f"style differs at {cell.coordinate}"
    for key, dim in expected.column_dimensions.items():
        assert actual.column_dimensions[key].width == dim.width, f"width of column {key}"
    for r in range(1, 62):
        assert actual.row_dimensions[r].height == expected.row_dimensions[r].height, f"row {r}"
    assert sorted(map(str, actual.merged_cells.ranges)) == sorted(
        map(str, expected.merged_cells.ranges)
    )
    assert actual.print_area == expected.print_area
    for attr in ("paperSize", "scale", "orientation", "fitToWidth", "fitToHeight"):
        assert getattr(actual.page_setup, attr) == getattr(expected.page_setup, attr), attr
    for attr in ("left", "right", "top", "bottom", "header", "footer"):
        assert getattr(actual.page_margins, attr) == getattr(expected.page_margins, attr), attr
    assert actual.print_options.horizontalCentered == expected.print_options.horizontalCentered
    assert actual.print_options.verticalCentered == expected.print_options.verticalCentered
    assert (
        actual.sheet_properties.pageSetUpPr.fitToPage
        == expected.sheet_properties.pageSetUpPr.fitToPage
    )


@pytest.fixture(scope="module")
def template() -> Worksheet:
    return load_workbook(layout.MASTER_TEMPLATE)[layout.SHEET]


def test_interstate_bill_values() -> None:
    ws = _sheet(render_invoice(make_invoice(KA_COMPANY, ONE_SERVICE, invoice_no="099")))
    assert ws["C4"].value == "Demo Enterprises"
    assert ws["A8"].value == "GSTIN:33ABCDE1234F1Z5"
    assert ws["A10"].value == "Serial no. of Invoice:099"
    assert ws["H10"].value == "DATE:02/03/2026"
    assert ws["A13"].value == ws["I13"].value == "M/S.EXAMPLE PACKAGING LLP"
    assert ws["A17"].value == "Karnataka"
    assert ws["A18"].value == "GST No:29LMNOP4321Q1Z9"
    assert [ws[f"{c}22"].value for c in "ABLP"] == [
        1,
        "Printing machine maintenance service charges",
        9987,
        25000,
    ]
    assert ws["M22"].value is None and ws["O22"].value is None
    assert ws["A23"].value is None
    assert ws["P35"].value == 25000
    assert (ws["I37"].value, ws["P37"].value) == ("Add:  IGST 18%", 4500)
    assert ws["I38"].value is None and ws["P38"].value is None
    assert ws["P40"].value == ws["P43"].value == ws["P47"].value == 29500
    assert ws["P44"].value == ws["P45"].value == 0
    assert ws["A44"].value == "Amount in Words: Twenty nine thousand five hundred Only"
    assert ws["J55"].value.startswith("For Demo Enterprises")


def test_same_state_bill_prints_cgst_and_sgst() -> None:
    ws = _sheet(render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE)))
    assert (ws["I37"].value, ws["P37"].value) == ("Add:  CGST 9%", 2250)
    assert (ws["I38"].value, ws["P38"].value) == ("Add:  SGST 9%", 2250)
    assert ws["P40"].value == 29500


def test_twelve_items_fill_rows_22_to_33() -> None:
    ws = _sheet(render_invoice(make_invoice(TN_COMPANY, TWELVE_ITEMS)))
    assert [ws[f"A{r}"].value for r in range(22, 34)] == list(range(1, 13))
    assert ws["B33"].value == "Spare part 12"
    assert (ws["M33"].value, ws["N33"].value, ws["O33"].value, ws["P33"].value) == (
        12,
        "Nos",
        150,
        1800,
    )
    assert ws["A34"].value is None
    assert ws["P35"].value == 11700


def test_no_placeholders_left() -> None:
    ws = _sheet(render_invoice(make_invoice(TN_COMPANY, TWELVE_ITEMS)))
    leftovers = [
        c.coordinate
        for row in ws.iter_rows()
        for c in row
        if isinstance(c.value, str) and "{{" in c.value
    ]
    assert leftovers == []


@pytest.mark.parametrize("items", [ONE_SERVICE, TWELVE_ITEMS])
def test_format_identical_to_template(template: Worksheet, items) -> None:
    ws = _sheet(render_invoice(make_invoice(KA_COMPANY, items)))
    assert_same_format(ws, template)


def test_logo_is_a_picture() -> None:
    """A picture, not a shape: Gmail, Google Sheets and phones don't draw shapes."""
    xlsx = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))
    with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
        names = z.namelist()
        assert "xl/drawings/drawing1.xml" in names
        drawing = z.read("xl/drawings/drawing1.xml")
        assert b"<xdr:pic>" in drawing and b"<xdr:sp " not in drawing
        assert b"../drawings/drawing1.xml" in z.read("xl/worksheets/_rels/sheet1.xml.rels")
        assert b"../media/logo_ke.png" in z.read("xl/drawings/_rels/drawing1.xml.rels")
        assert z.read("xl/media/logo_ke.png")[:4] == b"\x89PNG"
        sheet = z.read("xl/worksheets/sheet1.xml")
        assert b'<drawing r:id="rIdLogo1"/>' in sheet
        types = z.read("[Content_Types].xml")
        assert b"/xl/drawings/drawing1.xml" in types and b'Extension="png"' in types
        assert z.testzip() is None


def test_no_spaces_after_the_signature_line() -> None:
    """Gmail's viewer centres trailing spaces too, which pushes the words out of the cell."""
    ws = _sheet(render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE)))
    assert ws["J55"].value == "For Demo Enterprises"


def test_too_many_items_rejected() -> None:
    with pytest.raises(InvoiceRenderError):
        render_invoice(make_invoice(TN_COMPANY, TWELVE_ITEMS + ONE_SERVICE))


# --- Fidelity to the original bill (only runs where the private original is present) ---

_ORIGINALS = sorted(Path(__file__).resolve().parents[2].glob("*.xlsx"))

# Cells the template changes on purpose (see scripts/build_master_template.py).
_INTENDED = {f"{col}{r}" for r in range(23, 34) for col in "ABCDEFGHIJKLMNOP"}
_INTENDED |= {f"{col}35" for col in "IJKLMNOP"} | {"I38", "J38", "K38"}
_INTENDED |= {"B14", "J14"}  # stray one-row borders removed (they crossed the address)


@pytest.mark.skipif(not _ORIGINALS, reason="original bill not available")
def test_template_matches_original_format(template: Worksheet) -> None:
    original = load_workbook(_ORIGINALS[0])[layout.SHEET]
    assert_same_format(template, original, skip=_INTENDED)


def test_paise_show_two_decimals_and_narrow_cells_shrink() -> None:
    items = [
        LineItem(
            description="Rod",
            qty=Decimal("2.5"),
            unit="Kg",
            rate=Decimal("101.11"),
            amount=Decimal("252.78"),
        ),
        LineItem(description="Bolt", amount=Decimal("100")),
    ]
    ws = _sheet(render_invoice(make_invoice(KA_COMPANY, items)))
    assert (ws["O22"].value, ws["O22"].number_format) == (101.11, "0.00")
    assert ws["O22"].alignment.shrink_to_fit and ws["M22"].alignment.shrink_to_fit
    assert ws["P37"].number_format == "0.00"  # IGST 63.50, not 63.5
    assert (ws["P23"].value, ws["P23"].number_format) == (100, "General")  # whole: unchanged


def test_long_company_name_stays_on_one_line() -> None:
    ws = _sheet(render_invoice(make_invoice(KA_COMPANY, ONE_SERVICE)))
    for ref in layout.PARTY_NAME_CELLS:
        assert ws[ref].alignment.shrink_to_fit and not ws[ref].alignment.wrap_text


def test_five_digit_rate_shrinks_instead_of_hashes() -> None:
    items = [
        LineItem(
            description="Ratchet Pawl",
            hsn_sac="123",
            qty=Decimal(1),
            rate=Decimal(25000),
            amount=Decimal(25000),
        )
    ]
    ws = _sheet(render_invoice(make_invoice(TN_COMPANY, items)))
    assert ws["O22"].value == 25000 and ws["O22"].alignment.shrink_to_fit
    assert ws["O22"].number_format == "General"
