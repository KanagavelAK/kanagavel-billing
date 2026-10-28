from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.payments.service import due_date
from tests.conftest import FakeClock
from tests.test_bills import TN, _bill, _company


@pytest.fixture
def tn(logged_in: TestClient) -> int:
    return _company(logged_in, TN)


def _pay(client: TestClient, bill_id: int, amount: str, paid_on: str = "2026-03-20", **extra):
    return client.post(
        f"/api/bills/{bill_id}/payments", json={"paid_on": paid_on, "amount": amount, **extra}
    )


def _today() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


@pytest.mark.parametrize(
    ("bill_date", "due"),
    [(date(2026, 3, 2), date(2026, 4, 15)), (date(2026, 12, 31), date(2027, 1, 15))],
)
def test_due_on_the_15th_of_next_month(bill_date: date, due: date) -> None:
    assert due_date(bill_date) == due


def test_part_payment_then_full(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)  # 29,500.00, dated 2026-03-02
    assert (bill["payment_status"], bill["balance"], bill["due_date"]) == (
        "unpaid",
        "29500.00",
        "2026-04-15",
    )

    assert (
        _pay(logged_in, bill["id"], "10000", mode="Cheque", reference="000123").status_code == 201
    )
    after = logged_in.get(f"/api/bills/{bill['id']}").json()
    assert (after["payment_status"], after["paid"], after["balance"]) == (
        "part_paid",
        "10000.00",
        "19500.00",
    )
    assert after["payments"][0]["reference"] == "000123"

    too_much = _pay(logged_in, bill["id"], "19500.01")
    assert too_much.status_code == 422
    assert "19,500.00" in too_much.json()["detail"]

    assert _pay(logged_in, bill["id"], "19500").status_code == 201
    paid = logged_in.get(f"/api/bills/{bill['id']}").json()
    assert (paid["payment_status"], paid["balance"], paid["due_now"]) == ("paid", "0.00", False)


def test_invalid_payments(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    future = (_today() + timedelta(days=1)).isoformat()
    assert _pay(logged_in, bill["id"], "100", paid_on=future).status_code == 422
    assert _pay(logged_in, bill["id"], "0").status_code == 422
    assert _pay(logged_in, bill["id"], "100", mode="Barter").status_code == 422
    logged_in.post(f"/api/bills/{bill['id']}/cancel")
    assert _pay(logged_in, bill["id"], "100").status_code == 409


def test_delete_payment(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    payment = _pay(logged_in, bill["id"], "29500").json()
    assert logged_in.delete(f"/api/payments/{payment['id']}").status_code == 204
    assert logged_in.get(f"/api/bills/{bill['id']}").json()["payment_status"] == "unpaid"


def test_bill_with_payments_cannot_be_deleted(logged_in: TestClient, tn: int) -> None:
    bill = _bill(logged_in, tn)
    _pay(logged_in, bill["id"], "100")
    assert logged_in.get(f"/api/bills/{bill['id']}").json()["can_delete"] is False
    response = logged_in.delete(f"/api/bills/{bill['id']}")
    assert response.status_code == 409
    assert "payments" in response.json()["detail"]


def test_reminder_from_the_15th(logged_in: TestClient, tn: int, fake_clock: FakeClock) -> None:
    today = _today()
    # A bill from last month: due on the 15th of this month.
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=10)
    old = _bill(logged_in, tn, bill_date=last_month.isoformat())
    _bill(logged_in, tn, bill_date=today.isoformat())  # due next month: never in the reminder

    def summary_on(day: date) -> dict:
        fake_clock.offset = timedelta(days=(day - today).days)
        return logged_in.get("/api/payments/summary").json()

    before = summary_on(today.replace(day=14))
    assert (before["unpaid_count"], before["due_count"]) == (2, 0)

    on_15th = summary_on(today.replace(day=15))
    assert on_15th["due_count"] == 1
    assert on_15th["due_bills"][0]["number_text"] == old["number_text"]
    assert on_15th["due_bills"][0]["overdue_days"] == 0
    assert on_15th["due_total"] == "29500.00"

    later = summary_on(today.replace(day=20))
    assert later["due_bills"][0]["overdue_days"] == 5


def test_outstanding_and_received_lists(logged_in: TestClient, tn: int) -> None:
    first = _bill(logged_in, tn)
    second = _bill(logged_in, tn)
    _pay(logged_in, first["id"], "29500", mode="UPI")
    _pay(logged_in, second["id"], "500")
    outstanding = logged_in.get("/api/payments/outstanding").json()
    assert [(b["number_text"], b["balance"]) for b in outstanding] == [("002", "29000.00")]
    received = logged_in.get("/api/payments").json()
    assert {(p["bill_number_text"], p["amount"], p["mode"]) for p in received} == {
        ("001", "29500.00", "UPI"),
        ("002", "500.00", "Bank transfer"),
    }
    listed = logged_in.get("/api/bills", params={"fy": 2025}).json()
    assert {b["number_text"]: b["payment_status"] for b in listed} == {
        "001": "paid",
        "002": "part_paid",
    }


def test_payments_require_login(client: TestClient) -> None:
    assert client.get("/api/payments/summary").status_code == 401
