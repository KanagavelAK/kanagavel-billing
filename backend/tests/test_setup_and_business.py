from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditEntry
from tests.conftest import BUSINESS, SETUP


def test_setup_required_at_first(client: TestClient) -> None:
    status = client.get("/api/setup/status").json()
    assert status == {"setup_required": True, "email_configured": True, "business_name": ""}


def test_setup_creates_login_and_business(client: TestClient) -> None:
    response = client.post("/api/setup", json=SETUP)
    assert response.status_code == 201
    assert response.json() == {"username": "owner", "recovery_email": "owner@example.com"}
    assert client.get("/api/auth/me").status_code == 200  # logged in straight away
    status = client.get("/api/setup/status").json()
    assert (status["setup_required"], status["business_name"]) == (False, BUSINESS["name"])
    business = client.get("/api/business").json()
    assert business["gstin"] == BUSINESS["gstin"]
    assert business["state_code"] == "33"


def test_setup_only_once(logged_in: TestClient) -> None:
    response = logged_in.post("/api/setup", json={**SETUP, "username": "someone"})
    assert response.status_code == 409


def test_setup_rejects_bad_gstin(client: TestClient) -> None:
    bad = {**SETUP, "business": {**BUSINESS, "gstin": BUSINESS["gstin"][:-1] + "#"}}
    response = client.post("/api/setup", json=bad)
    assert response.status_code == 422
    assert client.get("/api/setup/status").json()["setup_required"] is True


def test_setup_rejects_short_password(client: TestClient) -> None:
    assert client.post("/api/setup", json={**SETUP, "password": "short"}).status_code == 422


def test_business_requires_login(client: TestClient) -> None:
    assert client.get("/api/business").status_code == 401


def test_update_business_records_history(logged_in: TestClient, db: Session) -> None:
    response = logged_in.put("/api/business", json={**BUSINESS, "phone": "9000000009"})
    assert response.status_code == 200
    assert response.json()["phone"] == "9000000009"
    entry = db.scalar(select(AuditEntry).where(AuditEntry.action == "business.updated"))
    assert entry.details["changed"] == {"phone": ["9000000001", "9000000009"]}


def test_security_headers(client: TestClient) -> None:
    headers = client.get("/api/setup/status").headers
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
