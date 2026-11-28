"""Importing old bills. The workbooks here are made up, laid out like the hand-typed old bills
(rows moved around, items on every other row, "2nos" in the Qty column)."""

import io
import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bills import service
from app.bills.models import Bill
from app.core.config import Settings
from app.excel.repair import repair_bill
from app.importer.parser import parse_workbook
from app.importer.resync import resync_bills
from app.parties.models import Company
from tests.conftest import make_gstin
from tests.test_bills import KA, _bill, _company

TN_GSTIN = make_gstin("33PQRST6789K1Z")
KA_GSTIN = KA["gstin"]


def old_bill(
    number: int,
    *,
    day: str = "02/05/2025",
    name: str = "Sample Traders",
    gstin: str = TN_GSTIN,
    igst: bool = False,
    total: int | None = None,
    extra_address: bool = False,
) -> bytes:
    """A made-up old bill. Intra-state: 2 items, CGST/SGST. IGST: 1 item + packing line."""
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "TAX INVOICE"
    ws["A10"] = f"Serial no. of Invoice:{number:03d}"
    ws["H10"] = f"DATE:{day}"
    ws["L10"] = "Date & Time of Supply"
    ws["A11"] = "Order no:                    DATE:"
    ws["A12"] = "Details of Receiver (Billed to)"
    ws["I12"] = "Details of Consignee (Shipped to)"
    ws["A13"] = ws["I13"] = name
    ws["A14"] = "No 5, Test Street,"
    ws["A15"] = "Industrial Estate,"
    ws["A16"] = "Chennai-600032."
    if extra_address:
        ws["A17"] = "State Code:TamilNadu:33"
    ws["A18"] = f"GSTIN NO:{gstin}"
    ws["A19"] = "S.No"
    ws["C19"] = "Description"
    ws["P19"] = "AMOUNT"
    if igst:
        ws["A22"], ws["B22"], ws["L22"], ws["P22"] = 1, "Machine repair service", 9987, 9000
        ws["I28"], ws["P28"] = "Packing & Forwarding Charges", 500
        ws["I32"], ws["P32"] = "Sub total", 9500
        ws["G37"], ws["P37"] = "Add:  IGST 18%", 1710
        ws["K40"], ws["P40"] = "Total", 11210
    else:
        ws["A22"], ws["B22"], ws["L22"] = 1, "Spare gear set", 8483
        ws["M22"], ws["O22"], ws["P22"] = "2nos", 1500, 3000
        ws["A24"], ws["B24"], ws["M24"], ws["O24"], ws["P24"] = 2, "Fitting work", "1no", 2000, 2000
        ws["J35"], ws["P35"] = "TOTAL", 5000
        ws["J38"], ws["O38"], ws["P38"] = "ADD CGST 9%", 0.09, 450
        ws["J39"], ws["O39"], ws["P39"] = "ADD SGST 9%", 0.09, 450
    ws["K43"], ws["P43"] = "Total", 11210 if igst else 5900
    ws["A44"] = "Amount in Words : Rupees ... Only"
    ws["K44"], ws["P44"] = "Loading Charges", 0
    ws["K45"], ws["P45"] = "Transport Charges", 0
    ws["K47"], ws["P47"] = "Invoice Total", total or (11210 if igst else 5900)
    ws["J61"] = "Authorised Signatory"
    wb.create_sheet("Sheet2")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _files(*named: tuple[str, bytes]):
    return [("files", (f"2025/{name}", data)) for name, data in named]


def _preview(client: TestClient, *named: tuple[str, bytes]) -> list[dict]:
    response = client.post("/api/import/preview", files=_files(*named))
    assert response.status_code == 200, response.text
    return response.json()


def _commit(client: TestClient, choices: list[dict], *named: tuple[str, bytes]) -> dict:
    response = client.post(
        "/api/import/commit", files=_files(*named), data={"choices": json.dumps(choices)}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_parser_reads_both_layouts() -> None:
    intra = parse_workbook(old_bill(14, extra_address=True), "014 Sample 014.xlsx")
    assert (intra.number, intra.bill_date.isoformat()) == (14, "2025-05-02")
    assert intra.company_name == "Sample Traders"
    assert intra.address_lines == [  # exactly as typed, trailing commas kept
        "No 5, Test Street,",
        "Industrial Estate,",
        "Chennai-600032. State Code:TamilNadu:33",
    ]
    assert intra.gstin == TN_GSTIN
    assert [(i.description, i.qty, i.unit, i.rate, i.amount) for i in intra.items] == [
        ("Spare gear set", Decimal("2"), "nos", Decimal("1500.00"), Decimal("3000.00")),
        ("Fitting work", Decimal("1"), "no", Decimal("2000.00"), Decimal("2000.00")),
    ]
    assert intra.items[0].hsn_sac == "8483"
    assert (intra.intra_state, intra.gst_rate) == (True, Decimal("18"))
    assert intra.file_subtotal == Decimal("5000.00")
    assert intra.file_total == Decimal("5900.00")

    inter = parse_workbook(old_bill(15, igst=True, gstin=KA_GSTIN), "015 x.xlsx")
    assert [i.description for i in inter.items] == [
        "Machine repair service",
        "Packing & Forwarding Charges",
    ]
    assert inter.items[0].qty is None
    assert (inter.intra_state, inter.gst_rate) == (False, Decimal("18"))
    assert inter.file_taxes == [Decimal("1710.00")]
    assert inter.warnings == []


def test_preview_then_import(logged_in: TestClient, settings: Settings) -> None:
    files = (
        ("014 Sample 014.xlsx", old_bill(14)),
        ("015 Sample 015.xlsx", old_bill(15, day="20/05/2025")),
        ("016 Example 016.xlsx", old_bill(16, igst=True, gstin=KA_GSTIN, name="Example LLP")),
    )
    rows = _preview(logged_in, *files)
    assert [(r["number_text"], r["status"], r["tax_type"], r["total"]) for r in rows] == [
        ("014", "ready", "CGST+SGST", "5900.00"),
        ("015", "ready", "CGST+SGST", "5900.00"),
        ("016", "ready", "IGST", "11210.00"),
    ]
    assert all(r["company_is_new"] for r in rows)
    assert logged_in.get("/api/companies").json() == []  # preview saves nothing

    choices = [
        {"file_name": "014 Sample 014.xlsx", "paid": True},
        {"file_name": "015 Sample 015.xlsx", "paid": False},
        {"file_name": "016 Example 016.xlsx", "paid": True},
    ]
    result = _commit(logged_in, choices, *files)
    assert result == {
        "imported": 3,
        "marked_paid": 2,
        "companies_created": ["Sample Traders", "Example LLP"],
        "skipped": [],
    }

    bills = logged_in.get("/api/bills", params={"fy": 2025}).json()
    assert [(b["number_text"], b["company_name"], b["payment_status"]) for b in bills] == [
        ("016", "Example LLP", "paid"),
        ("015", "Sample Traders", "unpaid"),
        ("014", "Sample Traders", "paid"),
    ]
    bill = logged_in.get(f"/api/bills/{bills[0]['id']}").json()
    assert (bill["igst"], bill["cgst"], bill["total"]) == ("1710.00", "0.00", "11210.00")
    assert bill["payments"][0]["notes"] == "Old bill, marked paid when imported"

    # The original file is kept as it was typed (minus the stray address line), under the app's
    # own name and folder. It is older than 6 months, so it keeps its layout too.
    saved = settings.data_dir / "2025/Bills/Example LLP/016-Example LLP-016.xlsx"
    assert saved.read_bytes() == (repair_bill(files[2][1], tidy=False) or files[2][1])

    # New bills continue after the imported numbers.
    numbering = logged_in.get("/api/bills/numbering", params={"fy": 2025}).json()
    assert numbering["next_number"] == 17

    # Importing the same folder again changes nothing.
    again = _preview(logged_in, *files)
    assert [r["status"] for r in again] == ["exists"] * 3
    assert _commit(logged_in, choices, *files)["imported"] == 0


def test_existing_company_matched_by_gstin(logged_in: TestClient, settings: Settings) -> None:
    company_id = _company(logged_in, {**KA, "name": "Example Packaging"})
    data = old_bill(3, igst=True, gstin=KA_GSTIN, name="EXAMPLE PACKAGING LLP,")
    assert _preview(logged_in, ("003.xlsx", data))[0]["company_is_new"] is False
    result = _commit(logged_in, [{"file_name": "003.xlsx"}], ("003.xlsx", data))
    assert result["companies_created"] == []
    bill = logged_in.get("/api/bills", params={"fy": 2025}).json()[0]
    assert bill["company_id"] == company_id
    # The old bill shows the receiver as printed on it; the company keeps its own name.
    assert bill["company_name"] == "EXAMPLE PACKAGING LLP,"
    company = logged_in.get(f"/api/companies/{company_id}").json()
    assert company["name"] == "Example Packaging"
    saved = settings.data_dir / "2025/Bills/Example Packaging/003-Example Packaging-003.xlsx"
    assert saved.is_file()  # in the company's own folder


def test_party_text_kept_exactly(logged_in: TestClient) -> None:
    data = old_bill(8, name="Sample Traders Pvt Ltd.,")
    _commit(logged_in, [{"file_name": "008.xlsx"}], ("008.xlsx", data))
    bill_id = logged_in.get("/api/bills", params={"fy": 2025}).json()[0]["id"]
    bill = logged_in.get(f"/api/bills/{bill_id}").json()
    assert bill["company_name"] == "Sample Traders Pvt Ltd.,"
    assert (bill["company_address1"], bill["company_address3"]) == (
        "No 5, Test Street,",
        "Chennai-600032.",
    )


def test_earlier_imports_put_back_in_line(
    logged_in: TestClient, db: Session, settings: Settings
) -> None:
    data = old_bill(9, name="Sample Traders Pvt Ltd.,")
    _commit(logged_in, [{"file_name": "009.xlsx"}], ("009.xlsx", data))
    bill = db.scalars(select(Bill)).one()
    company = db.get(Company, bill.company_id)
    # As the earlier version imported it: trailing punctuation trimmed, folder named so.
    company.name, company.name_key = "Sample Traders Pvt Ltd", "sample traders pvt ltd"
    bill.company_name, bill.company_address1 = "Sample Traders Pvt Ltd", "No 5, Test Street"
    old_path = service.relative_path(bill)
    service.move_file(settings.data_dir, bill.file_path, old_path)
    bill.file_path = old_path
    db.commit()

    assert resync_bills(db, settings.data_dir) == 1
    db.refresh(bill)
    db.refresh(company)
    assert (bill.company_name, bill.company_address1) == (
        "Sample Traders Pvt Ltd.,",
        "No 5, Test Street,",
    )
    assert company.name == "Sample Traders Pvt Ltd.,"
    assert (settings.data_dir / bill.file_path).read_bytes() == (
        repair_bill(data, tidy=False) or data
    )
    assert not (settings.data_dir / old_path).exists()
    assert resync_bills(db, settings.data_dir) == 0


def test_earlier_import_with_existing_company_put_back(
    logged_in: TestClient, db: Session, settings: Settings
) -> None:
    company_id = _company(logged_in, {**KA, "name": "Example Packaging"})
    data = old_bill(3, igst=True, gstin=KA_GSTIN, name="EXAMPLE PACKAGING LLP,")
    _commit(logged_in, [{"file_name": "003.xlsx"}], ("003.xlsx", data))
    bill = db.scalars(select(Bill)).one()
    company = db.get(Company, company_id)
    # As the earlier version imported it: the existing company's text.
    bill.company_name, bill.company_address1 = company.name, company.address1
    db.commit()
    path = bill.file_path

    assert resync_bills(db, settings.data_dir) == 1
    db.refresh(bill)
    db.refresh(company)
    assert (bill.company_name, bill.company_address1) == (
        "EXAMPLE PACKAGING LLP,",
        "No 5, Test Street,",
    )
    assert company.name == "Example Packaging"  # really a different text: company kept
    assert bill.file_path == path  # stays in the company's folder


def test_app_made_bills_left_alone(logged_in: TestClient, db: Session, settings: Settings) -> None:
    company_id = _company(logged_in, {**KA, "name": "Example Packaging"})
    _bill(logged_in, company_id)
    assert resync_bills(db, settings.data_dir) == 0


def test_wrong_total_needs_a_check(logged_in: TestClient) -> None:
    data = old_bill(7, total=6000)
    row = _preview(logged_in, ("007.xlsx", data))[0]
    assert row["status"] == "check"
    assert "Rs. 6,000.00" in row["message"] and "Rs. 5,900.00" in row["message"]
    # Still importable when ticked; the app's own totals are used.
    assert _commit(logged_in, [{"file_name": "007.xlsx"}], ("007.xlsx", data))["imported"] == 1


def test_other_files_are_explained(logged_in: TestClient) -> None:
    blank = io.BytesIO()
    Workbook().save(blank)
    rows = _preview(
        logged_in,
        ("notes.txt", b"hello"),
        ("old.xls", b"\xd0\xcf\x11\xe0"),
        ("broken.xlsx", b"not a zip"),
        ("blank.xlsx", blank.getvalue()),
        ("~$014 open.xlsx", b"lock"),
        ("014 a.xlsx", old_bill(14)),
        ("014 copy.xlsx", old_bill(14)),
    )
    assert [(r["file_name"], r["status"]) for r in rows] == [
        ("014 a.xlsx", "ready"),
        ("014 copy.xlsx", "error"),
        ("blank.xlsx", "error"),
        ("broken.xlsx", "error"),
        ("notes.txt", "error"),
        ("old.xls", "error"),
    ]
    messages = {r["file_name"]: r["message"] for r in rows}
    assert messages["014 copy.xlsx"] == "Same bill number as 014 a.xlsx"
    assert "Save As .xlsx" in messages["old.xls"]
    assert "TAX INVOICE" in messages["blank.xlsx"]


@pytest.mark.parametrize("paid", [True, False])
def test_numbering_never_goes_back(logged_in: TestClient, tn: int, paid: bool) -> None:
    # A new bill (number 1) exists; importing old bill 5 moves the next number to 6.
    logged_in.post(
        "/api/bills",
        json={
            "company_id": tn,
            "bill_date": "2025-04-02",
            "items": [{"description": "x", "amount": "1"}],
        },
    )
    data = old_bill(5)
    _commit(logged_in, [{"file_name": "005.xlsx", "paid": paid}], ("005.xlsx", data))
    assert logged_in.get("/api/bills/numbering", params={"fy": 2025}).json()["next_number"] == 6
    assert load_workbook(io.BytesIO(data)).active["A1"].value == "TAX INVOICE"


@pytest.fixture
def tn(logged_in: TestClient) -> int:
    from tests.test_bills import TN

    return _company(logged_in, TN)
