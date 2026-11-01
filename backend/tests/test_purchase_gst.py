"""GST-only entries for paper purchase bills, with or without a scan (all made-up data)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.conftest import SETUP
from tests.test_bills import TN, _bill, _company
from tests.test_purchases import _supplier

PDF = b"%PDF-1.4 made-up"
PNG = b"\x89PNG\r\n\x1a\nmade-up"


def _entry(client: TestClient, day: str = "2026-05-20", amount: str = "1800", **more) -> dict:
    body = {"entry_date": day, "amount": amount, **more}
    response = client.post("/api/purchase-gst", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _scan(client: TestClient, entry_id: int, name: str = "bill.pdf", data: bytes = PDF):
    return client.post(f"/api/purchase-gst/{entry_id}/scan", files={"file": (name, data)})


def _files_in(data_dir: Path) -> list[str]:
    return sorted(p.relative_to(data_dir).as_posix() for p in data_dir.rglob("*") if p.is_file())


def test_only_a_date_and_an_amount_are_needed(logged_in: TestClient) -> None:
    entry = _entry(logged_in)
    assert (entry["fy"], entry["amount"], entry["note"], entry["has_scan"]) == (
        2026,
        "1800.00",
        "",
        False,
    )
    listed = logged_in.get("/api/purchase-gst", params={"fy": 2026}).json()
    assert [e["id"] for e in listed] == [entry["id"]]
    assert logged_in.get("/api/purchase-gst", params={"fy": 2025}).json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"entry_date": "2026-05-20", "amount": "0"},
        {"entry_date": "2026-05-20", "amount": "-5"},
        {"entry_date": "2026-05-20", "amount": "1.234"},
        {"entry_date": "not a date", "amount": "10"},
        {"amount": "10"},
        {"entry_date": "2026-05-20"},
        {"entry_date": "2026-05-20", "amount": "10", "note": "x" * 201},
    ],
)
def test_bad_entries_are_refused(logged_in: TestClient, body: dict) -> None:
    assert logged_in.post("/api/purchase-gst", json=body).status_code == 422


def test_counts_as_gst_credit_but_never_as_money_owed(logged_in: TestClient) -> None:
    tn = _company(logged_in, TN)
    _bill(logged_in, tn, bill_date="2026-05-04")  # 25000 + 4500 GST
    entry = _entry(logged_in, "2026-05-20", "1000")
    year = logged_in.get("/api/reports/gst", params={"fy": 2026}).json()
    may = next(m for m in year["months"] if m["month"] == "2026-05")
    assert (may["purchase_gst_only"], may["purchase_gst"], may["payable"]) == (
        "1000.00",
        "1000.00",
        "3500.00",
    )
    assert year["purchase_gst"] == "1000.00"

    # Nothing to pay, no supplier, no purchase bill: only the GST page changes.
    assert logged_in.get("/api/purchases/owed").json()["bill_count"] == 0
    assert logged_in.get("/api/purchases", params={"fy": 2026}).json() == []
    assert 2026 in logged_in.get("/api/purchases/years").json()

    assert logged_in.delete(f"/api/purchase-gst/{entry['id']}").status_code == 204
    year = logged_in.get("/api/reports/gst", params={"fy": 2026}).json()
    assert year["purchase_gst"] == "0.00"


def test_credit_carries_on_and_adds_to_purchase_bills(logged_in: TestClient) -> None:
    steel = _supplier(logged_in, {**TN, "name": "Sample Steel Mart"})
    logged_in.post(
        "/api/purchases",
        json={
            "supplier_id": steel,
            "bill_number": "P1",
            "bill_date": "2026-06-02",
            "taxable": "1000",
            "cgst": "90",
            "sgst": "90",
        },
    )
    _entry(logged_in, "2026-06-20", "20")
    months = {
        m["month"]: m
        for m in logged_in.get("/api/reports/gst", params={"fy": 2026}).json()["months"]
    }
    assert months["2026-06"]["purchase_gst"] == "200.00"
    assert months["2026-06"]["credit_carried"] == "200.00"
    assert months["2026-07"]["credit_brought"] == "200.00"


def test_entry_dated_ahead_reaches_a_later_year(logged_in: TestClient) -> None:
    _entry(logged_in, "2031-05-01", "50")
    assert logged_in.get("/api/reports/years").json()[0] == 2031
    assert 2031 in logged_in.get("/api/purchases/years").json()


def test_scan_is_kept_moved_with_the_date_and_removed_with_the_entry(
    logged_in: TestClient, settings: Settings
) -> None:
    entry = _entry(logged_in, "2026-05-20")
    response = _scan(logged_in, entry["id"])
    assert response.status_code == 200 and response.json()["has_scan"] is True
    assert _files_in(settings.data_dir) == [
        f"2026/Purchase Bills/GST only/2026-05-20-{entry['id']}.pdf"
    ]
    assert logged_in.get(f"/api/purchase-gst/{entry['id']}/scan").content == PDF

    # A new date in another year moves the file.
    moved = logged_in.put(
        f"/api/purchase-gst/{entry['id']}",
        json={"entry_date": "2025-12-01", "amount": "99.50", "note": " From a shop "},
    ).json()
    assert (moved["fy"], moved["amount"], moved["note"]) == (2025, "99.50", "From a shop")
    assert _files_in(settings.data_dir) == [
        f"2025/Purchase Bills/GST only/2025-12-01-{entry['id']}.pdf"
    ]
    assert logged_in.get(f"/api/purchase-gst/{entry['id']}/scan").content == PDF

    # A JPG/PNG replacing the PDF leaves one file.
    assert _scan(logged_in, entry["id"], "photo.png", PNG).status_code == 200
    assert _files_in(settings.data_dir) == [
        f"2025/Purchase Bills/GST only/2025-12-01-{entry['id']}.png"
    ]

    assert logged_in.delete(f"/api/purchase-gst/{entry['id']}").status_code == 204
    assert _files_in(settings.data_dir) == []


@pytest.mark.parametrize(
    ("name", "data"),
    [("virus.exe", b"MZ00"), ("fake.pdf", b"MZ not a pdf"), ("old.xlsx", b"PK00")],
)
def test_only_real_scans_can_be_attached(logged_in: TestClient, name: str, data: bytes) -> None:
    entry = _entry(logged_in)
    assert _scan(logged_in, entry["id"], name, data).status_code == 400
    assert logged_in.get(f"/api/purchase-gst/{entry['id']}/scan").status_code == 404


def test_unknown_entry(logged_in: TestClient) -> None:
    body = {"entry_date": "2026-05-20", "amount": "10"}
    assert logged_in.put("/api/purchase-gst/999", json=body).status_code == 404
    assert logged_in.delete("/api/purchase-gst/999").status_code == 404
    assert _scan(logged_in, 999).status_code == 404


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/purchase-gst").status_code == 401
    body = {"entry_date": "2026-05-20", "amount": "10"}
    assert client.post("/api/purchase-gst", json=body).status_code == 401


def test_backup_and_restore_bring_entries_and_scans_back(
    logged_in: TestClient, settings: Settings
) -> None:
    entry = _entry(logged_in, "2026-05-20", "1234.50", note="Kept")
    _scan(logged_in, entry["id"])
    name = logged_in.post("/api/backups").json()["name"]

    assert logged_in.delete(f"/api/purchase-gst/{entry['id']}").status_code == 204
    assert _files_in(settings.data_dir) == []

    restored = logged_in.post(f"/api/backups/{name}/restore", json={"password": SETUP["password"]})
    assert restored.status_code == 200, restored.text
    login = {"username": SETUP["username"], "password": SETUP["password"]}
    assert logged_in.post("/api/auth/login", json=login).status_code == 200

    [back] = logged_in.get("/api/purchase-gst", params={"fy": 2026}).json()
    assert (back["amount"], back["note"], back["has_scan"]) == ("1234.50", "Kept", True)
    assert logged_in.get(f"/api/purchase-gst/{back['id']}/scan").content == PDF
