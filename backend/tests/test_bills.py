import io
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.bills import service
from app.core.config import Settings
from tests.conftest import make_gstin

KA = {
    "name": "M/S.Example Packaging LLP",
    "address1": "Plot no: X 12,",
    "address2": "Peenya industrial area,",
    "address3": "Bengaluru-560058",
    "state_code": "29",
    "gstin": make_gstin("29LMNOP4321Q1Z"),
}
TN = {**KA, "name": "M/S.Sample Traders", "state_code": "33", "gstin": make_gstin("33PQRST6789K1Z")}

SERVICE = {
    "description": "Machine maintenance service charges",
    "hsn_sac": "9987",
    "amount": "25000",
}


def _company(client: TestClient, details: dict) -> int:
    response = client.post("/api/companies", json=details)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _bill(client: TestClient, company_id: int, **changes) -> dict:
    body = {"company_id": company_id, "bill_date": "2026-03-02", "items": [SERVICE], **changes}
    response = client.post("/api/bills", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _sheet(settings: Settings, bill: dict):
    path = settings.data_dir / service.relative_path_for(
        bill["fy"], bill["number_text"], bill["company_name"]
    )
    return load_workbook(path).active


@pytest.fixture
def ka(logged_in: TestClient) -> int:
    return _company(logged_in, KA)


@pytest.fixture
def tn(logged_in: TestClient) -> int:
    return _company(logged_in, TN)


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/bills", params={"fy": 2025}).status_code == 401


def test_other_state_bill_uses_igst_and_writes_excel(
    logged_in: TestClient, ka: int, settings: Settings
) -> None:
    bill = _bill(logged_in, ka)
    assert (bill["fy"], bill["number_text"]) == (2025, "001")
    assert (bill["subtotal"], bill["igst"], bill["cgst"], bill["total"]) == (
        "25000.00",
        "4500.00",
        "0.00",
        "29500.00",
    )
    assert bill["amount_in_words"] == "Twenty nine thousand five hundred Only"
    assert bill["file_location"] == (
        "D:\\KanagavelData\\2025\\Bills\\M-S.Example Packaging LLP"
        "\\001-M-S.Example Packaging LLP-001.xlsx"
    )
    ws = _sheet(settings, bill)
    assert ws["A10"].value == "Serial no. of Invoice:001"
    assert ws["A13"].value == "M/S.Example Packaging LLP"
    assert ws["A17"].value == "Karnataka"
    assert (ws["I37"].value, ws["P37"].value, ws["P47"].value) == ("Add:  IGST 18%", 4500, 29500)


def test_same_state_bill_uses_cgst_and_sgst(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    assert (bill["cgst"], bill["sgst"], bill["igst"]) == ("2250.00", "2250.00", "0.00")
    assert bill["intra_state"] is True


def test_quantity_times_rate_and_custom_gst_rate(logged_in: TestClient, tn: int) -> None:
    items = [
        {"description": "Rod", "qty": "2.5", "unit": "Kg", "rate": "101.11", "amount": "1"},
        {"description": "Bolt", "amount": "100"},
    ]
    bill = _bill(logged_in, tn, items=items, gst_rate="5")
    assert [i["amount"] for i in bill["items"]] == ["252.78", "100.00"]  # 2.5 x 101.11 = 252.775
    assert bill["subtotal"] == "352.78"
    assert (bill["cgst"], bill["sgst"]) == ("8.82", "8.82")  # 2.5% of 352.78 = 8.8195
    assert bill["total"] == "370.42"


def test_numbers_count_up_and_restart_in_april(logged_in: TestClient, tn: int) -> None:
    numbers = [_bill(logged_in, tn)["number_text"] for _ in range(3)]
    assert numbers == ["001", "002", "003"]
    april = _bill(logged_in, tn, bill_date="2026-04-01")
    assert (april["fy"], april["number_text"]) == (2026, "001")
    years = logged_in.get("/api/bills/years").json()
    assert 2025 in years and 2026 in years


def test_continue_numbering_from_old_bills(logged_in: TestClient, tn: int) -> None:
    response = logged_in.put("/api/bills/numbering", json={"fy": 2025, "next_number": 99})
    assert response.json()["next_number"] == 99
    assert _bill(logged_in, tn)["number_text"] == "099"
    assert _bill(logged_in, tn)["number_text"] == "100"
    too_low = logged_in.put("/api/bills/numbering", json={"fy": 2025, "next_number": 100})
    assert too_low.status_code == 422
    assert "Bill 100 already exists" in too_low.json()["detail"]
    numbering = logged_in.get("/api/bills/numbering", params={"fy": 2025}).json()
    assert numbering == {"fy": 2025, "next_number": 101, "last_used": 100}


@pytest.mark.parametrize(
    "items",
    [
        [],
        [SERVICE] * 13,
        [{"description": "No amount"}],
        [{"description": "Only qty", "qty": "2"}],
        [{"description": "x" * 81, "amount": "1"}],
        [{"description": "Negative", "amount": "-5"}],
    ],
)
def test_invalid_bills_rejected(logged_in: TestClient, tn: int, items: list) -> None:
    body = {"company_id": tn, "bill_date": "2026-03-02", "items": items}
    assert logged_in.post("/api/bills", json=body).status_code == 422


def test_edit_rewrites_the_file_and_moves_it_when_the_company_changes(
    logged_in: TestClient, tn: int, ka: int, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    first_file = settings.data_dir / service.relative_path_for(2025, "001", TN["name"])
    assert first_file.is_file()

    body = {"company_id": ka, "bill_date": "2026-03-05", "items": [{**SERVICE, "amount": "30000"}]}
    edited = logged_in.put(f"/api/bills/{bill['id']}", json=body).json()
    assert (edited["number_text"], edited["company_name"], edited["total"]) == (
        "001",
        KA["name"],
        "35400.00",
    )
    assert not first_file.exists()
    assert not first_file.parent.exists()  # empty company folder removed
    assert _sheet(settings, edited)["P47"].value == 35400


def test_edit_cannot_move_a_bill_to_another_year(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    body = {"company_id": tn, "bill_date": "2026-04-02", "items": [SERVICE]}
    response = logged_in.put(f"/api/bills/{bill['id']}", json=body)
    assert response.status_code == 422
    assert "April 2025 to March 2026" in response.json()["detail"]


def test_cancel_and_restore(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    assert logged_in.post(f"/api/bills/{bill['id']}/cancel").json()["status"] == "cancelled"
    body = {"company_id": tn, "bill_date": "2026-03-02", "items": [SERVICE]}
    assert logged_in.put(f"/api/bills/{bill['id']}", json=body).status_code == 409
    assert logged_in.post(f"/api/bills/{bill['id']}/restore").json()["status"] == "issued"


def test_only_the_latest_bill_can_be_deleted_and_its_number_is_reused(
    logged_in: TestClient, tn: int, settings: Settings
) -> None:
    first = _bill(logged_in, tn)
    second = _bill(logged_in, tn)
    assert logged_in.get(f"/api/bills/{first['id']}").json()["can_delete"] is False
    assert logged_in.delete(f"/api/bills/{first['id']}").status_code == 409

    assert logged_in.delete(f"/api/bills/{second['id']}").status_code == 204
    assert not (settings.data_dir / service.relative_path_for(2025, "002", TN["name"])).exists()
    assert _bill(logged_in, tn)["number_text"] == "002"


def test_company_with_bills_cannot_be_deleted(logged_in: TestClient, tn: int) -> None:
    _bill(logged_in, tn)
    response = logged_in.delete(f"/api/companies/{tn}")
    assert response.status_code == 409
    assert "has bills" in response.json()["detail"]


def test_download_excel_and_recreate_if_missing(
    logged_in: TestClient, tn: int, settings: Settings
) -> None:
    bill = _bill(logged_in, tn)
    path = settings.data_dir / service.relative_path_for(2025, "001", TN["name"])
    path.unlink()
    response = logged_in.get(f"/api/bills/{bill['id']}/excel")
    assert response.status_code == 200
    assert "001-M-S.Sample%20Traders-001.xlsx" in response.headers["content-disposition"]
    assert load_workbook(io.BytesIO(response.content)).active["P47"].value == 29500
    assert path.is_file()


def test_file_error_undoes_the_bill_and_keeps_the_number(
    logged_in: TestClient, tn: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args, **kwargs):
        raise service.BillFileError("Could not save the Excel file. If it is open in Excel...")

    with monkeypatch.context() as m:
        m.setattr(service, "write_file", fail)
        body = {"company_id": tn, "bill_date": "2026-03-02", "items": [SERVICE]}
        response = logged_in.post("/api/bills", json=body)
        assert response.status_code == 409
        assert "open in Excel" in response.json()["detail"]
    assert logged_in.get("/api/bills", params={"fy": 2025}).json() == []
    assert _bill(logged_in, tn)["number_text"] == "001"


def test_list_and_month_stats(logged_in: TestClient, tn: int) -> None:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    _bill(logged_in, tn, bill_date=today)
    cancelled = _bill(logged_in, tn, bill_date=today)
    logged_in.post(f"/api/bills/{cancelled['id']}/cancel")
    fy = cancelled["fy"]
    listed = logged_in.get("/api/bills", params={"fy": fy}).json()
    assert [(b["number_text"], b["status"]) for b in listed] == [
        ("002", "cancelled"),
        ("001", "issued"),
    ]
    stats = logged_in.get("/api/bills/stats").json()
    assert (Decimal(stats["month_total"]), stats["month_count"]) == (Decimal("29500"), 1)


def test_text_starting_with_equals_stays_text(
    logged_in: TestClient, tn: int, settings: Settings
) -> None:
    """As a formula, Excel would report the saved bill as damaged."""
    item = {"description": "=1+1 rods", "amount": "100"}
    bill = _bill(logged_in, tn, items=[item])
    cells = [c for row in _sheet(settings, bill).iter_rows() for c in row]
    assert not [c.coordinate for c in cells if c.data_type == "f"]
    assert "=1+1 rods" in [c.value for c in cells]


def test_zero_total_refused(logged_in: TestClient, tn: int) -> None:
    body = {"company_id": tn, "bill_date": "2026-03-02", "items": [{**SERVICE, "amount": "0"}]}
    response = logged_in.post("/api/bills", json=body)
    assert response.status_code == 422
    assert "more than zero" in response.json()["detail"]
    assert logged_in.get("/api/bills/numbering", params={"fy": 2025}).json()["next_number"] == 1


def test_total_cannot_go_below_what_was_received(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    pay = {"paid_on": "2026-03-05", "amount": "5000"}
    assert logged_in.post(f"/api/bills/{bill['id']}/payments", json=pay).status_code == 201
    body = {
        "company_id": tn,
        "bill_date": "2026-03-02",
        "items": [{"description": "Less", "amount": "100"}],
    }
    response = logged_in.put(f"/api/bills/{bill['id']}", json=body)
    assert response.status_code == 422
    assert "already received" in response.json()["detail"]
    assert logged_in.get(f"/api/bills/{bill['id']}").json()["total"] == bill["total"]


def test_bill_with_payment_cannot_be_cancelled(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    pay = {"paid_on": "2026-03-05", "amount": "5000"}
    payment = logged_in.post(f"/api/bills/{bill['id']}/payments", json=pay).json()
    response = logged_in.post(f"/api/bills/{bill['id']}/cancel")
    assert response.status_code == 409
    assert logged_in.delete(f"/api/payments/{payment['id']}").status_code == 204
    assert logged_in.post(f"/api/bills/{bill['id']}/cancel").json()["status"] == "cancelled"


def test_very_long_company_name_gives_a_path_excel_can_open(logged_in: TestClient) -> None:
    long_name = _company(logged_in, {**TN, "name": "Long Company Name " * 6})
    assert _bill(logged_in, long_name)["number_text"] == "001"
    relative = service.relative_path_for(2025, "001", "Long Company Name " * 6)
    assert len("D:/KanagavelData/" + relative) < 218


@pytest.mark.parametrize("code", ["84669390", "123", "12345", "99A7", "99 7"])
def test_hsn_code_must_be_four_digits(logged_in: TestClient, code: str) -> None:
    company = _company(logged_in, TN)
    response = logged_in.post(
        "/api/bills",
        json={
            "company_id": company,
            "bill_date": "2026-03-02",
            "items": [{**SERVICE, "hsn_sac": code}],
        },
    )
    assert response.status_code == 422
    assert "4 digits" in response.text


@pytest.mark.parametrize("code", ["9987", "0712", ""])
def test_four_digit_or_empty_hsn_code_is_fine(logged_in: TestClient, code: str) -> None:
    company = _company(logged_in, TN)
    bill = _bill(logged_in, company, items=[{**SERVICE, "hsn_sac": code}])
    assert bill["items"][0]["hsn_sac"] == code
