"""The signature and heading on new bills, the All Bills folder, and the PDF of a bill."""

import io
import os
import zipfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

import pymupdf
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from openpyxl.styles import Alignment

from app.bills import sending, service
from app.bills.models import Bill
from app.core.config import Settings
from app.excel import layout, pdf
from app.excel.document import LineItem
from app.excel.preview import sheet_preview
from app.excel.renderer import render_invoice
from app.excel.repair import for_pdf, repair_bill
from tests import bill_pdf_checks
from tests.conftest import FakeMailer
from tests.sample_data import (
    KA_COMPANY,
    LONG_ADDRESS_COMPANY,
    ONE_SERVICE,
    TN_COMPANY,
    TWELVE_ITEMS,
    make_invoice,
)
from tests.test_bills import KA, TN, _bill, _company
from tests.test_sending import gmail  # noqa: F401

SIGNATURE = layout.LOGO_PICTURE.read_bytes()  # any PNG will do
MADE_PDF = b"%PDF-1.4 made from the bill"
EXCEL = "2025/Bills/M-S.Sample Traders/001-M-S.Sample Traders-001.xlsx"
COPY = "2025/All Bills/001-M-S.Sample Traders-001.xlsx"
PDF = "2025/PDF Bills/M-S.Sample Traders/001-M-S.Sample Traders-001.pdf"


@pytest.fixture
def tn(logged_in: TestClient) -> int:
    return _company(logged_in, {**TN, "email": "manager@example.com"})


@pytest.fixture
def converter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sending, "excel_to_pdf", lambda excel, signature: MADE_PDF)


def _edit_body(bill: dict, company_id: int) -> dict:
    items = [{"description": i["description"], "amount": i["amount"]} for i in bill["items"]]
    return {"company_id": company_id, "bill_date": "2026-03-02", "items": items}


# --- Heading and signature --------------------------------------------------------------


def test_heading_fits_its_column() -> None:
    xlsx = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))
    cell = load_workbook(io.BytesIO(xlsx))[layout.SHEET][layout.HSN_HEADING_CELL]
    assert cell.value == "HSN/SAC code"
    assert cell.font.sz == layout.HSN_HEADING_SIZE
    assert cell.font.b


def test_new_bill_carries_the_signature(tn: int, logged_in: TestClient, settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True)
    (settings.data_dir / "signature.png").write_bytes(SIGNATURE)
    _bill(logged_in, tn)
    excel = settings.data_dir / EXCEL
    with zipfile.ZipFile(excel) as z:
        assert z.read("xl/media/signature.png") == SIGNATURE
        assert z.testzip() is None
    pictures = sheet_preview(excel)["drawings"]
    assert len(pictures) == 2
    logo, signature = pictures
    assert signature["y"] > logo["y"] and signature["w"] > 0 and signature["h"] > 0


def test_bill_without_a_signature_file_still_saves(
    tn: int, logged_in: TestClient, settings: Settings
) -> None:
    _bill(logged_in, tn)
    assert len(sheet_preview(settings.data_dir / EXCEL)["drawings"]) == 1


def test_a_signed_bill_needs_no_repair() -> None:
    xlsx = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE), signature=SIGNATURE)
    assert repair_bill(xlsx) is None


def _as_file(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / "bill.xlsx"
    path.write_bytes(content)
    return path


def test_pdf_of_an_old_bill_gets_the_signature(tmp_path: Path) -> None:
    old_bill = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))
    before = bytes(old_bill)
    copy = for_pdf(old_bill, SIGNATURE)
    assert old_bill == before
    with zipfile.ZipFile(io.BytesIO(copy)) as z:
        assert z.read("xl/media/signature.png") == SIGNATURE
    assert [d["w"] > 0 for d in sheet_preview(_as_file(tmp_path, copy))["drawings"]] == [True, True]
    assert load_workbook(io.BytesIO(copy))[layout.SHEET]["A11"].value.startswith("Order no:")


def test_pdf_of_a_signed_bill_keeps_one_signature(tmp_path: Path) -> None:
    signed = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE), signature=SIGNATURE)
    copy = for_pdf(signed, SIGNATURE)
    assert len(sheet_preview(_as_file(tmp_path, copy))["drawings"]) == 2


def test_pdf_of_a_bill_without_any_picture_gets_the_signature(tmp_path: Path) -> None:
    wb = load_workbook(layout.MASTER_TEMPLATE)
    buffer = io.BytesIO()
    wb.save(buffer)
    copy = for_pdf(buffer.getvalue(), SIGNATURE)
    assert len(sheet_preview(_as_file(tmp_path, copy))["drawings"]) == 1


def test_no_line_through_date() -> None:
    bill = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))
    assert load_workbook(io.BytesIO(bill))[layout.SHEET][layout.DATE_LINE_CELL].border.right.style
    copy = for_pdf(bill, None)
    sheet = load_workbook(io.BytesIO(copy))[layout.SHEET]
    assert sheet[layout.DATE_LINE_CELL].border.right.style is None
    assert sheet["H12"].border.right.style  # the real line below stays
    assert sheet[layout.DATE_LINE_CELL].border.top.style


def test_browser_preview_has_no_line_through_date(tmp_path: Path) -> None:
    bill = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))
    cells = sheet_preview(_as_file(tmp_path, bill))["cells"]
    date_cell = next(c for c in cells if (c["r"], c["c"]) == (10, 7))
    below = next(c for c in cells if (c["r"], c["c"]) == (11, 7))
    assert "right" not in date_cell["borders"] and "top" in date_cell["borders"]
    assert "right" in below["borders"]


def _with_second_sheet() -> bytes:
    wb = load_workbook(io.BytesIO(render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))))
    wb.create_sheet("Sheet2")["A1"] = "Details of Consignee (Shipped to)"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_pdf_of_a_bill_saved_by_another_program_gets_the_signature() -> None:
    """Such a file keeps its logo in a drawing written without the usual "xdr:" prefix."""
    copy = for_pdf(_with_second_sheet(), SIGNATURE)
    with zipfile.ZipFile(io.BytesIO(copy)) as z:
        drawing = next(n for n in z.namelist() if n.startswith("xl/drawings/drawing"))
        xml = z.read(drawing).decode("utf-8")
        assert z.read("xl/media/signature.png") == SIGNATURE
    assert "<xdr:wsDr" not in xml
    root = ElementTree.fromstring(xml)  # still well-formed
    pictures = root.findall(
        ".//{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}pic"
    )
    assert len(pictures) == 2


def test_pdf_copy_keeps_only_the_bill_sheet() -> None:
    old_bill = _with_second_sheet()
    copy = load_workbook(io.BytesIO(for_pdf(old_bill, SIGNATURE)))
    assert copy[layout.SHEET].sheet_state == "visible"
    assert copy["Sheet2"].sheet_state == "hidden"
    assert load_workbook(io.BytesIO(old_bill))["Sheet2"].sheet_state == "visible"


NEEDS_PDF_MAKER = pytest.mark.skipif(
    not pdf.available(), reason="needs LibreOffice (setup.bat on Windows, or the Docker image)"
)


def _pages_and_pictures(made: bytes) -> tuple[int, int, tuple[float, float]]:
    doc = pymupdf.open(stream=made, filetype="pdf")
    size = (round(doc[0].rect.width), round(doc[0].rect.height))
    return len(doc), len(doc[0].get_images(full=True)), size


@NEEDS_PDF_MAKER
def test_old_bill_with_a_second_sheet_makes_one_page(tmp_path: Path) -> None:
    made = pdf.excel_to_pdf(_as_file(tmp_path, _with_second_sheet()), SIGNATURE)
    pages, pictures, size = _pages_and_pictures(made)
    assert pages == 1
    assert pictures >= 2  # the logo and the signature
    assert size == (595, 842)  # A4


def test_not_a_bill_is_used_as_it_is() -> None:
    assert for_pdf(b"not a workbook", SIGNATURE) == b"not a workbook"


# --- All Bills folder ---------------------------------------------------------------------


def test_all_bills_copy_follows_the_bill(
    tn: int, logged_in: TestClient, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    data = settings.data_dir
    assert (data / COPY).read_bytes() == (data / EXCEL).read_bytes()

    ka = _company(logged_in, KA)
    assert logged_in.put(f"/api/bills/{bill['id']}", json=_edit_body(bill, ka)).status_code == 200
    moved = data / "2025/All Bills/001-M-S.Example Packaging LLP-001.xlsx"
    assert moved.is_file()
    assert not (data / COPY).exists()

    assert logged_in.delete(f"/api/bills/{bill['id']}").status_code == 204
    assert not moved.exists()


def test_cancelled_bill_stays_in_all_bills(
    tn: int, logged_in: TestClient, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    assert logged_in.post(f"/api/bills/{bill['id']}/cancel").status_code == 200
    assert (settings.data_dir / COPY).is_file()


def test_sync_copies_only_what_is_missing_or_changed(tmp_path: Path) -> None:
    source = tmp_path / "2023/Bills/ABC/007-ABC-007.xlsx"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"old bill")
    (source.parent / "~$007-ABC-007.xlsx").write_bytes(b"lock")
    copy = tmp_path / "2023/All Bills/007-ABC-007.xlsx"

    assert service.sync_all_bills(tmp_path) == 1
    assert copy.read_bytes() == b"old bill"
    assert source.read_bytes() == b"old bill"
    assert [p.name for p in copy.parent.iterdir()] == [copy.name]
    assert service.sync_all_bills(tmp_path) == 0

    source.write_bytes(b"repaired bill")
    assert service.sync_all_bills(tmp_path) == 1
    assert copy.read_bytes() == b"repaired bill"


def test_all_bills_files_sort_in_bill_number_order(tmp_path: Path) -> None:
    for number, company in (("010", "A"), ("002", "Z"), ("001", "M")):
        path = tmp_path / "2023/Bills" / company / f"{number}-{company}-{number}.xlsx"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"bill")
    service.sync_all_bills(tmp_path)
    names = sorted(p.name[:3] for p in (tmp_path / "2023/All Bills").iterdir())
    assert names == ["001", "002", "010"]


# --- PDF ----------------------------------------------------------------------------------


@pytest.mark.usefixtures("converter")
def test_make_and_preview_pdf(tn: int, logged_in: TestClient, settings: Settings) -> None:
    bill = _bill(logged_in, tn)
    url = f"/api/bills/{bill['id']}"
    assert logged_in.get(url).json()["pdf_name"] == ""
    assert logged_in.get(f"{url}/pdf").status_code == 404

    made = logged_in.post(f"{url}/pdf")
    assert made.status_code == 200, made.text
    assert (settings.data_dir / PDF).read_bytes() == MADE_PDF
    assert (settings.data_dir / EXCEL).is_file()  # the Excel file stays

    detail = logged_in.get(url).json()
    assert detail["pdf_name"] == "001-M-S.Sample Traders-001.pdf"
    assert detail["pdf_location"].startswith("D:\\KanagavelData\\2025\\PDF Bills\\")
    preview = logged_in.get(f"{url}/pdf")
    assert preview.content == MADE_PDF
    assert preview.headers["content-type"] == "application/pdf"
    assert preview.headers["content-disposition"].startswith("inline")


def test_converting_passes_on_the_signature(
    tn: int, logged_in: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = []
    monkeypatch.setattr(
        sending, "excel_to_pdf", lambda excel, signature: seen.append(signature) or MADE_PDF
    )
    bill = _bill(logged_in, tn)
    (settings.data_dir / "signature.png").write_bytes(SIGNATURE)
    assert logged_in.post(f"/api/bills/{bill['id']}/pdf").status_code == 200
    assert seen == [SIGNATURE]


@pytest.mark.usefixtures("converter")
def test_editing_a_bill_means_making_the_pdf_again(
    tn: int, logged_in: TestClient, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    url = f"/api/bills/{bill['id']}"
    logged_in.post(f"{url}/pdf")
    assert logged_in.put(url, json=_edit_body(bill, tn)).status_code == 200
    assert logged_in.get(url).json()["pdf_name"] == ""
    assert not (settings.data_dir / PDF).exists()


@pytest.mark.usefixtures("converter")
def test_changed_excel_file_outdates_the_pdf(
    tn: int, logged_in: TestClient, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    url = f"/api/bills/{bill['id']}"
    logged_in.post(f"{url}/pdf")
    newer = (settings.data_dir / PDF).stat().st_mtime + 60
    os.utime(settings.data_dir / EXCEL, (newer, newer))
    assert logged_in.get(url).json()["pdf_name"] == ""
    assert logged_in.get(f"{url}/pdf").status_code == 404


@pytest.mark.usefixtures("converter")
def test_deleting_a_bill_removes_its_pdf(
    tn: int, logged_in: TestClient, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    logged_in.post(f"/api/bills/{bill['id']}/pdf")
    assert logged_in.delete(f"/api/bills/{bill['id']}").status_code == 204
    assert not (settings.data_dir / PDF).exists()


@pytest.mark.usefixtures("converter")
def test_cancelled_bill_gets_no_pdf(tn: int, logged_in: TestClient) -> None:
    bill = _bill(logged_in, tn)
    logged_in.post(f"/api/bills/{bill['id']}/cancel")
    assert logged_in.post(f"/api/bills/{bill['id']}/pdf").status_code == 409


def test_pdf_problem_is_explained(
    tn: int, logged_in: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "available", lambda: False)
    bill = _bill(logged_in, tn)
    response = logged_in.post(f"/api/bills/{bill['id']}/pdf")
    assert response.status_code == 502
    assert response.json()["detail"] == pdf._missing_message()
    assert not (settings.data_dir / PDF).exists()


@NEEDS_PDF_MAKER
@pytest.mark.parametrize("signed", [False, True])
def test_real_conversion(tmp_path: Path, signed: bool) -> None:
    """An old bill gets the signature in its PDF; a new one keeps just its own."""
    excel = tmp_path / "bill.xlsx"
    bill = make_invoice(TN_COMPANY, ONE_SERVICE)
    excel.write_bytes(render_invoice(bill, signature=SIGNATURE if signed else None))
    before = excel.read_bytes()
    made = pdf.excel_to_pdf(excel, SIGNATURE)
    assert made.startswith(b"%PDF")
    pages, pictures, size = _pages_and_pictures(made)
    assert (pages, size) == (1, (595, 842))
    assert pictures >= 2
    assert excel.read_bytes() == before  # the saved bill itself is never changed


_VERY_LONG = replace(
    LONG_ADDRESS_COMPANY,
    address_lines=(
        "PLOT NO 123/4B, THIRD MAIN ROAD, SECOND CROSS STREET, SAMPLE NAGAR EXTENSION,",
        "NEAR OLD WATER TANK, DEMO INDUSTRIAL ESTATE PHASE TWO, NORTHFIELD VILLAGE,",
        "STATE: SAMPLEPURAM DIST (TN), STATE CODE:TAMILNADU:600123",
    ),
)
_BIG_NUMBERS = [
    LineItem(
        description="Printing machine complete overhaul with spare parts",
        hsn_sac="8443",
        qty=Decimal("1"),
        unit="Nos",
        rate=Decimal("125000"),
        amount=Decimal("125000"),
    ),
    LineItem(
        description="Rollers",
        qty=Decimal("120"),
        unit="Nos",
        rate=Decimal("850.50"),
        amount=Decimal("102060"),
    ),
]  # the biggest in the real bills: 6-character rates and amounts, 9-character totals


_SEVERAL_LINES = [
    LineItem(
        description="Printing machine micro set side lay unit\nwith roller assembly",
        hsn_sac="8443",
        qty=Decimal("1"),
        unit="set",
        rate=Decimal("25000"),
        amount=Decimal("25000"),
    ),
    LineItem(
        description="Printing machine complete overhaul with new side lay unit, roller assembly, "
        "gripper bar and suction head",
        hsn_sac="9987",
        amount=Decimal("18500"),
    ),
    LineItem(
        description="Sucker cylinder head",
        qty=Decimal("2"),
        unit="Nos",
        rate=Decimal("2500"),
        amount=Decimal("5000"),
    ),
]


def _made_up_signature() -> bytes:
    """A pen stroke, the shape of the owner's signature picture (wide and low)."""
    page = pymupdf.open().new_page(width=371, height=156)
    page.draw_bezier((20, 120), (120, 10), (250, 150), (350, 40), color=(0, 0, 0.6), width=5)
    return page.get_pixmap().tobytes("png")


SIGNATURE_SHAPED = _made_up_signature()


@NEEDS_PDF_MAKER
@pytest.mark.parametrize(
    ("party", "items"),
    [
        (TN_COMPANY, TWELVE_ITEMS),
        (KA_COMPANY, ONE_SERVICE),
        (LONG_ADDRESS_COMPANY, ONE_SERVICE),
        (_VERY_LONG, TWELVE_ITEMS),
        (TN_COMPANY, _BIG_NUMBERS),
        (LONG_ADDRESS_COMPANY, _SEVERAL_LINES),
    ],
    ids=[
        "twelve-items",
        "other-state",
        "long-address",
        "very-long-address",
        "big-numbers",
        "items-of-several-lines",
    ],
)
def test_pdf_reads_cleanly(tmp_path: Path, party, items) -> None:
    """Nothing runs over, touches or hides behind a line; the signature sits over its label."""
    excel = tmp_path / "bill.xlsx"
    excel.write_bytes(render_invoice(make_invoice(party, items), signature=SIGNATURE_SHAPED))
    made = pdf.excel_to_pdf(excel, SIGNATURE_SHAPED)
    # A rate as long as the narrow Rate column (6 characters) is shrunk to fill it, up to its
    # lines. Only 2 of the real bills' items have one.
    rates = [str(int(i.rate)) if i.rate % 1 == 0 else f"{i.rate:.2f}" for i in items if i.rate]
    long_rates = {r for r in rates if len(r) >= 6}
    found = bill_pdf_checks.problems(made)
    assert [p for p in found if not (p[0] == "touches a line" and p[1] in long_rates)] == []
    for left, right in bill_pdf_checks.item_number_gaps(made):  # S.No in the middle
        assert left > 3 and right > 3 and abs(left - right) < 4


@NEEDS_PDF_MAKER
def test_pdf_of_an_old_bill_reads_cleanly(tmp_path: Path) -> None:
    """A bill as saved before these fixes: its PDF gets them all the same."""
    excel = tmp_path / "bill.xlsx"
    excel.write_bytes(_as_typed_by_hand(render_invoice(make_invoice(TN_COMPANY, TWELVE_ITEMS))))
    made = pdf.excel_to_pdf(excel, SIGNATURE_SHAPED)
    assert bill_pdf_checks.problems(made) == []
    assert len(bill_pdf_checks.item_number_gaps(made)) == 12


def _as_typed_by_hand(content: bytes) -> bytes:
    """Undo the spacing fixes, as on bills saved before them (numbers right up to the line)."""
    wb = load_workbook(io.BytesIO(content))
    ws = wb[layout.SHEET]
    for ref in (*layout.CENTRED_CELLS, *layout.CENTRED_NUMBER_CELLS, *layout.SPACED_NUMBER_CELLS):
        ws[ref].alignment = Alignment()
    for ref in layout.HEADING_MERGES:
        ws.unmerge_cells(ref)
    ws[layout.SIGNATORY_CELL] = "  Authorised Signatory"
    for row in (37, 38):  # old bills show the tax rate under Rate, beside the tax amount
        ws[f"O{row}"] = 0.09
        ws[f"O{row}"].number_format = "0%"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@NEEDS_PDF_MAKER
def test_long_address_stays_in_the_receiver_box_in_the_pdf(tmp_path: Path) -> None:
    """No address word reaches into the consignee's box, where it used to be cut off."""
    excel = tmp_path / "bill.xlsx"
    excel.write_bytes(render_invoice(make_invoice(LONG_ADDRESS_COMPANY, ONE_SERVICE)))
    page = pymupdf.open(stream=pdf.excel_to_pdf(excel), filetype="pdf")[0]
    words = page.get_text("words")
    consignee = next(w for w in words if w[4] == "Consignee")
    # "Details of Consignee (Shipped to)" starts at the box's left edge.
    box_edge = max(w[0] for w in words if w[4] == "Details" and w[0] < consignee[0])
    top = consignee[3]
    bottom = next(w for w in words if w[4] == "S.No")[1]
    receiver = [w for w in words if top < w[1] < bottom and w[0] < box_edge]
    assert "CODE:TAMILNADU:600123" in [w[4] for w in receiver]  # carried on, not cut off
    assert max(w[2] for w in receiver) < box_edge


# --- Email ----------------------------------------------------------------------------------


@pytest.mark.usefixtures("converter")
def test_email_attaches_the_pdf(gmail: TestClient, mailer: FakeMailer) -> None:  # noqa: F811
    tn = _company(gmail, {**TN, "email": "manager@example.com"})
    bill = _bill(gmail, tn)
    url = f"/api/bills/{bill['id']}"
    body = {
        "to": "manager@example.com",
        "subject": "Invoice 001",
        "body": "Hi",
        "attach_pdf": True,
        "attach_signed_copy": False,
    }
    not_yet = gmail.post(f"{url}/email", json=body)
    assert not_yet.status_code == 409
    assert "Make the PDF first" in not_yet.json()["detail"]

    gmail.post(f"{url}/pdf")
    response = gmail.post(f"{url}/email", json=body)
    assert response.status_code == 200, response.text
    attachment = mailer.sent[-1].attachments[0]
    assert (attachment.filename, attachment.content) == (
        "001-M-S.Sample Traders-001.pdf",
        MADE_PDF,
    )
    assert attachment.mime_type == "application/pdf"


def test_bill_paths_use_the_year_of_the_bill() -> None:
    bill = Bill(fy=2025, file_path=EXCEL)
    assert service.pdf_path(bill) == PDF
    assert service.all_bills_path(EXCEL) == COPY
