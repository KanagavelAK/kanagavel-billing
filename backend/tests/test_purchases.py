"""Purchase bills: supplier bills with GST, the scanned copy, and payments to suppliers."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.conftest import FakeClock
from tests.test_bills import KA, TN

PDF = b"%PDF-1.4 supplier bill scan"
JPG = b"\xff\xd8\xff\xe0 supplier bill photo"


def _supplier(client: TestClient, details: dict) -> int:
    response = client.post("/api/suppliers", json=details)
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def steel(logged_in: TestClient) -> int:
    """A supplier in our own state (Tamil Nadu): CGST + SGST."""
    return _supplier(logged_in, {**TN, "name": "Sample Steel Mart"})


@pytest.fixture
def paints(logged_in: TestClient) -> int:
    """A supplier in another state (Karnataka): IGST."""
    return _supplier(logged_in, {**KA, "name": "Example Paints"})


def _body(supplier_id: int, **changes) -> dict:
    return {
        "supplier_id": supplier_id,
        "bill_number": "INV/045",
        "bill_date": "2026-05-04",
        "description": "MS rods",
        "taxable": "10000",
        "gst_rate": "18",
        "cgst": "900",
        "sgst": "900",
        "other_charges": "-0.40",
        **changes,
    }


def _create(client: TestClient, supplier_id: int, **changes) -> dict:
    response = client.post("/api/purchases", json=_body(supplier_id, **changes))
    assert response.status_code == 201, response.text
    return response.json()


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/purchases", params={"fy": 2026}).status_code == 401


def test_create_and_list(logged_in: TestClient, steel: int, paints: int) -> None:
    bill = _create(logged_in, steel)
    assert (bill["fy"], bill["supplier_name"], bill["total"]) == (
        2026,
        "Sample Steel Mart",
        "11799.60",
    )
    assert bill["intra_state"] is True
    assert (bill["payment_status"], bill["balance"], bill["has_scan"]) == (
        "unpaid",
        "11799.60",
        False,
    )

    other = _create(
        logged_in, paints, bill_number="77", cgst="0", sgst="0", igst="1800", other_charges="0"
    )
    assert other["intra_state"] is False and other["total"] == "11800.00"

    rows = logged_in.get("/api/purchases", params={"fy": 2026}).json()
    assert {r["bill_number"] for r in rows} == {"INV/045", "77"}
    assert logged_in.get("/api/purchases", params={"fy": 2025}).json() == []
    assert 2026 in logged_in.get("/api/purchases/years").json()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"taxable": "0", "cgst": "0", "sgst": "0", "other_charges": "0"}, "more than zero"),
        ({"due_date": "2026-05-01"}, "pay-by date"),
        ({"bill_date": "2999-01-01"}, "future"),
        ({"bill_number": ""}, "at least 1"),
        ({"supplier_id": 9999}, "supplier"),
    ],
)
def test_invalid_bills_rejected(
    logged_in: TestClient, steel: int, changes: dict, message: str
) -> None:
    response = logged_in.post("/api/purchases", json={**_body(steel), **changes})
    assert response.status_code == 422
    assert message in str(response.json()["detail"])


def test_same_number_twice_in_a_year_rejected(
    logged_in: TestClient, steel: int, paints: int
) -> None:
    _create(logged_in, steel)
    again = logged_in.post("/api/purchases", json=_body(steel))
    assert again.status_code == 409 and "already saved" in again.json()["detail"]
    _create(logged_in, paints)  # another supplier may use the same number
    _create(logged_in, steel, bill_date="2025-05-04")  # and so may another year


def test_payments_and_owed(logged_in: TestClient, steel: int, paints: int) -> None:
    bill = _create(logged_in, steel, other_charges="0")  # 11800
    _create(logged_in, paints, igst="1800", cgst="0", sgst="0", other_charges="0")

    too_much = logged_in.post(
        f"/api/purchases/{bill['id']}/payments", json={"paid_on": "2026-05-10", "amount": "20000"}
    )
    assert too_much.status_code == 422
    part = logged_in.post(
        f"/api/purchases/{bill['id']}/payments",
        json={"paid_on": "2026-05-10", "amount": "5000", "mode": "UPI"},
    )
    assert part.status_code == 201, part.text
    after = logged_in.get(f"/api/purchases/{bill['id']}").json()
    assert (after["payment_status"], after["paid"], after["balance"]) == (
        "part_paid",
        "5000.00",
        "6800.00",
    )

    owed = logged_in.get("/api/purchases/owed").json()
    assert (owed["bill_count"], owed["total"]) == (2, "18600.00")
    assert [s["supplier_name"] for s in owed["suppliers"]] == [
        "Example Paints",
        "Sample Steel Mart",
    ]

    logged_in.post(
        f"/api/purchases/{bill['id']}/payments", json={"paid_on": "2026-05-11", "amount": "6800"}
    )
    assert logged_in.get(f"/api/purchases/{bill['id']}").json()["payment_status"] == "paid"
    assert logged_in.get("/api/purchases/owed").json()["bill_count"] == 1

    # The total can't drop below what is already paid.
    lower = logged_in.put(
        f"/api/purchases/{bill['id']}", json=_body(steel, taxable="100", cgst="9", sgst="9")
    )
    assert lower.status_code == 422 and "already paid" in lower.json()["detail"]

    payment_id = after["payments"][0]["id"]
    assert logged_in.delete(f"/api/purchases/payments/{payment_id}").status_code == 204
    assert logged_in.get(f"/api/purchases/{bill['id']}").json()["paid"] == "6800.00"


def test_overdue_after_the_pay_by_date(
    logged_in: TestClient, steel: int, fake_clock: FakeClock
) -> None:
    bill = _create(logged_in, steel, bill_date="2026-05-04", due_date="2026-06-04")
    fake_clock.offset = timedelta(days=(date(2026, 6, 4) - date.today()).days)
    assert logged_in.get(f"/api/purchases/{bill['id']}").json()["overdue_days"] == 0
    fake_clock.offset = timedelta(days=(date(2026, 6, 9) - date.today()).days)
    after = logged_in.get(f"/api/purchases/{bill['id']}").json()
    assert after["overdue_days"] == 5
    assert logged_in.get("/api/purchases/owed").json()["overdue_count"] == 1


def test_scan_saved_moved_and_removed(
    logged_in: TestClient, settings: Settings, steel: int, paints: int
) -> None:
    bill = _create(logged_in, steel)
    bad = logged_in.post(
        f"/api/purchases/{bill['id']}/scan", files={"file": ("scan.pdf", b"not a pdf")}
    )
    assert bad.status_code == 400

    up = logged_in.post(f"/api/purchases/{bill['id']}/scan", files={"file": ("scan.pdf", PDF)})
    assert up.status_code == 200, up.text
    saved = (
        settings.data_dir / "2026/Purchase Bills/Sample Steel Mart/INV-045-Sample Steel Mart.pdf"
    )
    assert saved.read_bytes() == PDF
    out = logged_in.get(f"/api/purchases/{bill['id']}").json()
    assert out["has_scan"] and out["scan_name"] == saved.name
    view = logged_in.get(f"/api/purchases/{bill['id']}/scan")
    assert (view.content, view.headers["content-type"]) == (PDF, "application/pdf")

    # Changing the supplier moves the scan to that supplier's folder.
    moved = logged_in.put(
        f"/api/purchases/{bill['id']}", json=_body(paints, igst="1800", cgst="0", sgst="0")
    )
    assert moved.status_code == 200, moved.text
    assert not saved.exists()
    new = settings.data_dir / "2026/Purchase Bills/Example Paints/INV-045-Example Paints.pdf"
    assert new.read_bytes() == PDF

    # A photo replaces the PDF.
    logged_in.post(f"/api/purchases/{bill['id']}/scan", files={"file": ("photo.jpeg", JPG)})
    assert not new.exists() and new.with_suffix(".jpg").read_bytes() == JPG

    assert logged_in.delete(f"/api/purchases/{bill['id']}/scan").status_code == 204
    assert not new.with_suffix(".jpg").exists()
    assert logged_in.get(f"/api/purchases/{bill['id']}/scan").status_code == 404


def test_delete_removes_payments_and_scan(
    logged_in: TestClient, settings: Settings, steel: int
) -> None:
    bill = _create(logged_in, steel)
    logged_in.post(f"/api/purchases/{bill['id']}/scan", files={"file": ("scan.pdf", PDF)})
    logged_in.post(
        f"/api/purchases/{bill['id']}/payments", json={"paid_on": "2026-05-10", "amount": "100"}
    )
    assert logged_in.delete(f"/api/purchases/{bill['id']}").status_code == 204
    assert logged_in.get(f"/api/purchases/{bill['id']}").status_code == 404
    assert not any((settings.data_dir / "2026").rglob("*.pdf"))


def test_supplier_with_bills_cannot_be_deleted(logged_in: TestClient, steel: int) -> None:
    _create(logged_in, steel)
    response = logged_in.delete(f"/api/suppliers/{steel}")
    assert response.status_code == 409
