import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditEntry
from tests.conftest import make_gstin

KA_GSTIN = make_gstin("29LMNOP4321Q1Z")
TN_GSTIN = make_gstin("33PQRST6789K1Z")

COMPANY = {
    "name": "M/S.Sample Packaging LLP",
    "address1": "Plot no: X 12,",
    "address2": "Peenya industrial area,",
    "address3": "Bengaluru-560058",
    "state_code": "29",
    "gstin": KA_GSTIN,
    "contact_name": "Ravi",
    "email": "Manager@Example.com",
    "phone": "9000000003",
}


@pytest.fixture(params=["/api/companies", "/api/suppliers"])
def base(request: pytest.FixtureRequest) -> str:
    return request.param


def test_requires_login(client: TestClient, base: str) -> None:
    assert client.get(base).status_code == 401
    assert client.get("/api/states").status_code == 401


def test_create_list_update_delete(logged_in: TestClient, base: str) -> None:
    created = logged_in.post(base, json=COMPANY)
    assert created.status_code == 201, created.text
    party = created.json()
    assert party["state_name"] == "Karnataka"
    assert party["email"] == "Manager@example.com"  # domain normalized

    assert [p["name"] for p in logged_in.get(base).json()] == [COMPANY["name"]]

    updated = logged_in.put(f"{base}/{party['id']}", json={**COMPANY, "phone": "9000000004"})
    assert updated.status_code == 200
    assert updated.json()["phone"] == "9000000004"

    assert logged_in.delete(f"{base}/{party['id']}").status_code == 204
    assert logged_in.get(f"{base}/{party['id']}").status_code == 404


def test_duplicate_names_rejected_ignoring_case_and_spaces(
    logged_in: TestClient, base: str
) -> None:
    assert logged_in.post(base, json=COMPANY).status_code == 201
    again = logged_in.post(base, json={**COMPANY, "name": "  m/s.sample   PACKAGING llp "})
    assert again.status_code == 409
    assert "already exists" in again.json()["detail"]


def test_gstin_must_match_state(logged_in: TestClient, base: str) -> None:
    response = logged_in.post(base, json={**COMPANY, "state_code": "33"})
    assert response.status_code == 422
    assert "starts with 29 (Karnataka)" in response.json()["detail"][0]["msg"]


def test_gstin_is_optional(logged_in: TestClient, base: str) -> None:
    response = logged_in.post(base, json={**COMPANY, "gstin": "", "state_code": "33"})
    assert response.status_code == 201
    assert response.json()["gstin"] == ""


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"address1": ""},
        {"state_code": "99"},
        {"gstin": TN_GSTIN[:-1] + "#"},
        {"email": "not-an-email"},
    ],
)
def test_invalid_details_rejected(logged_in: TestClient, base: str, change: dict) -> None:
    assert logged_in.post(base, json={**COMPANY, **change}).status_code == 422


def test_changes_are_recorded(logged_in: TestClient, db: Session) -> None:
    company = logged_in.post("/api/companies", json=COMPANY).json()
    logged_in.put(f"/api/companies/{company['id']}", json={**COMPANY, "phone": "1"})
    actions = db.scalars(select(AuditEntry.action).order_by(AuditEntry.id)).all()
    assert actions[-2:] == ["company.created", "company.updated"]


def test_companies_and_suppliers_are_separate(logged_in: TestClient) -> None:
    logged_in.post("/api/companies", json=COMPANY)
    assert logged_in.post("/api/suppliers", json=COMPANY).status_code == 201
    assert len(logged_in.get("/api/companies").json()) == 1
    assert len(logged_in.get("/api/suppliers").json()) == 1


def test_states_list(logged_in: TestClient) -> None:
    states = {s["code"]: s["name"] for s in logged_in.get("/api/states").json()}
    assert states["33"] == "Tamil Nadu"
    assert states["29"] == "Karnataka"
