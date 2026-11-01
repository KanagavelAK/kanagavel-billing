"""GST by month, registers, and customer / supplier analysis (all made-up data)."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.storage.paths import fy_start_year
from tests.test_bills import KA, TN, _bill, _company
from tests.test_purchases import _supplier

FY = {"start": "2026-04-01", "end": "2027-03-31"}


def _purchase(client: TestClient, supplier_id: int, number: str, day: str, **amounts) -> dict:
    body = {"supplier_id": supplier_id, "bill_number": number, "bill_date": day, **amounts}
    response = client.post("/api/purchases", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _pay(client: TestClient, bill_id: int, day: str, amount: str) -> None:
    response = client.post(
        f"/api/bills/{bill_id}/payments", json={"paid_on": day, "amount": amount}
    )
    assert response.status_code == 201, response.text


@pytest.fixture
def data(logged_in: TestClient) -> dict:
    tn = _company(logged_in, TN)  # our state: CGST + SGST
    ka = _company(logged_in, KA)  # other state: IGST
    steel = _supplier(logged_in, {**TN, "name": "Sample Steel Mart"})
    may = _bill(logged_in, tn, bill_date="2026-05-04")  # 25000 + 4500 GST
    july = _bill(logged_in, ka, bill_date="2026-07-10")  # 25000 + 4500 IGST
    cancelled = _bill(logged_in, tn, bill_date="2026-07-12")
    assert logged_in.post(f"/api/bills/{cancelled['id']}/cancel").status_code == 200
    _purchase(logged_in, steel, "P1", "2026-05-20", taxable="10000", cgst="900", sgst="900")
    _purchase(logged_in, steel, "P2", "2026-06-02", taxable="50000", igst="9000")
    _pay(logged_in, may["id"], "2026-05-24", "29500")  # paid in 20 days
    return {"tn": tn, "ka": ka, "steel": steel, "may": may, "july": july}


def test_gst_by_month_with_credit_carried(logged_in: TestClient, data: dict) -> None:
    year = logged_in.get("/api/reports/gst", params={"fy": 2026}).json()
    months = {m["month"]: m for m in year["months"]}
    assert len(months) == 12 and months["2026-04"]["label"] == "Apr 2026"

    may = months["2026-05"]
    assert (may["sales_cgst"], may["sales_sgst"], may["purchase_gst"]) == (
        "2250.00",
        "2250.00",
        "1800.00",
    )
    assert may["payable"] == "2700.00"
    # June: 9000 of credit and no sales -> nothing to pay, 9000 carried.
    assert (months["2026-06"]["payable"], months["2026-06"]["credit_carried"]) == (
        "0.00",
        "9000.00",
    )
    # July: 4500 IGST collected (the cancelled bill doesn't count) is covered by the credit.
    july = months["2026-07"]
    assert (july["sales_igst"], july["credit_brought"], july["payable"]) == (
        "4500.00",
        "9000.00",
        "0.00",
    )
    assert july["credit_carried"] == "4500.00"
    assert (year["sales_gst"], year["purchase_gst"], year["payable"]) == (
        "9000.00",
        "10800.00",
        "2700.00",
    )
    assert months["2027-03"]["future"] is True


def test_sales_and_purchase_registers(logged_in: TestClient, data: dict) -> None:
    sales = logged_in.get("/api/reports/sales", params=FY).json()
    assert [(r["number_text"], r["cancelled"]) for r in sales] == [
        ("001", False),
        ("002", False),
        ("003", True),
    ]
    assert (sales[0]["taxable"], sales[0]["cgst"], sales[0]["balance"]) == (
        "25000.00",
        "2250.00",
        "0.00",
    )
    assert sales[1]["igst"] == "4500.00" and sales[1]["balance"] == "29500.00"

    july_only = logged_in.get(
        "/api/reports/sales", params={"start": "2026-07-01", "end": "2026-07-31"}
    )
    assert len(july_only.json()) == 2

    purchases = logged_in.get("/api/reports/purchases", params=FY).json()
    assert [(r["bill_number"], r["total"]) for r in purchases] == [
        ("P1", "11800.00"),
        ("P2", "59000.00"),
    ]

    bad = logged_in.get("/api/reports/sales", params={"start": "2026-05-01", "end": "2026-04-01"})
    assert bad.status_code == 422


def test_customer_analysis(logged_in: TestClient, data: dict) -> None:
    result = logged_in.get("/api/reports/customers", params=FY).json()
    assert (result["total"], result["bills"], result["outstanding"]) == ("59000.00", 2, "29500.00")
    rows = {r["id"]: r for r in result["parties"]}
    assert rows[data["tn"]]["share"] == 50.0
    assert rows[data["tn"]]["avg_days_to_pay"] == 20
    assert (rows[data["ka"]]["outstanding"], rows[data["ka"]]["avg_days_to_pay"]) == (
        "29500.00",
        None,
    )
    monthly = {m["month"]: m["total"] for m in result["monthly"]}
    assert (monthly["2026-05"], monthly["2026-06"], monthly["2026-07"]) == (
        "29500.00",
        "0.00",
        "29500.00",
    )

    # A period without bills still lists who owes money.
    later = logged_in.get(
        "/api/reports/customers", params={"start": "2026-09-01", "end": "2026-09-30"}
    ).json()
    assert [(r["id"], r["bills"], r["outstanding"]) for r in later["parties"]] == [
        (data["ka"], 0, "29500.00")
    ]


def test_party_history(logged_in: TestClient, data: dict) -> None:
    history = logged_in.get(f"/api/reports/customers/{data['tn']}", params=FY).json()
    assert (history["bills"], history["total"], history["avg_days_to_pay"]) == (1, "29500.00", 20)
    assert [b["number"] for b in history["bill_list"]] == ["001"]  # cancelled bill left out

    supplier = logged_in.get(f"/api/reports/suppliers/{data['steel']}", params=FY).json()
    assert (supplier["bills"], supplier["total"], supplier["outstanding"]) == (
        2,
        "70800.00",
        "70800.00",
    )
    assert [b["number"] for b in supplier["bill_list"]] == ["P2", "P1"]

    assert logged_in.get("/api/reports/customers/9999", params=FY).status_code == 404
    assert logged_in.get("/api/reports/years").json()[-1] == 2026


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/reports/gst", params={"fy": 2026}).status_code == 401


def test_bills_dated_ahead_are_counted_and_reachable(logged_in: TestClient) -> None:
    """Bills are often dated ahead: nothing may hide them, even in a later financial year."""
    today = date.today()
    tn = _company(logged_in, TN)
    steel = _supplier(logged_in, {**TN, "name": "Sample Steel Mart"})

    # Next financial year's April: no earlier bills, so it starts its own numbers at 001.
    fy = fy_start_year(today)
    ahead = date(fy + 1, 4, 20)
    bill = _bill(logged_in, tn, bill_date=ahead.isoformat())
    assert (bill["fy"], bill["number_text"]) == (fy + 1, "001")
    purchase = _purchase(
        logged_in, steel, "P9", ahead.isoformat(), taxable="1000", cgst="90", sgst="90"
    )
    assert purchase["fy"] == fy + 1

    assert logged_in.get("/api/reports/years").json() == [fy + 1, fy]
    year = logged_in.get("/api/reports/gst", params={"fy": fy + 1}).json()
    april = next(m for m in year["months"] if m["month"] == f"{fy + 1}-04")
    assert april["future"] is True
    assert april["sales_gst"] == "4500.00" and april["purchase_gst"] == "180.00"
    period = {"start": f"{fy + 1}-04-01", "end": f"{fy + 2}-03-31"}
    sales = logged_in.get("/api/reports/sales", params=period).json()
    assert [row["number_text"] for row in sales] == ["001"]


def test_this_months_sales_include_bills_dated_later_this_month(logged_in: TestClient) -> None:
    today = date.today()
    tn = _company(logged_in, TN)
    # The last day of this month, which is ahead of today on most days.
    last_day = (today.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    _bill(logged_in, tn, bill_date=last_day.isoformat())
    stats = logged_in.get("/api/bills/stats").json()
    assert stats["month_count"] == 1


def test_a_received_payment_is_recorded_on_a_bill_dated_ahead(logged_in: TestClient) -> None:
    today = date.today()
    tn = _company(logged_in, TN)
    bill = _bill(logged_in, tn, bill_date=(today + timedelta(days=20)).isoformat())
    paid = logged_in.post(
        f"/api/bills/{bill['id']}/payments",
        json={"paid_on": today.isoformat(), "amount": bill["total"]},
    )
    assert paid.status_code == 201
    assert logged_in.get(f"/api/bills/{bill['id']}").json()["payment_status"] == "paid"
