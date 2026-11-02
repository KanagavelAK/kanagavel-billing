import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.materials.importing import rows_from_file, rows_from_text


def _names(client: TestClient, search: str = "") -> list[str]:
    return [m["name"] for m in client.get("/api/materials", params={"search": search}).json()]


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/materials").status_code == 401


def test_add_edit_delete(logged_in: TestClient) -> None:
    created = logged_in.post(
        "/api/materials", json={"name": "Rod", "hsn_sac": "7214", "unit": "Nos"}
    )
    assert created.status_code == 201
    material = created.json()
    assert logged_in.post("/api/materials", json={"name": " rod "}).status_code == 409

    updated = logged_in.put(f"/api/materials/{material['id']}", json={"name": "Steel rod"})
    assert updated.json() == {"id": material["id"], "name": "Steel rod", "hsn_sac": "", "unit": ""}

    assert logged_in.delete(f"/api/materials/{material['id']}").status_code == 204
    assert _names(logged_in) == []


def test_search_puts_names_starting_with_the_text_first(logged_in: TestClient) -> None:
    for name in ["Roller bearing", "Ratchet", "Iron rod", "Rod", "Bolt"]:
        logged_in.post("/api/materials", json={"name": name})
    assert _names(logged_in, "r") == ["Ratchet", "Rod", "Roller bearing", "Iron rod"]
    assert _names(logged_in, "ro") == ["Rod", "Roller bearing", "Iron rod"]
    assert _names(logged_in, "bear") == ["Roller bearing"]
    assert _names(logged_in, "%") == []  # wildcards are matched literally
    assert _names(logged_in) == ["Bolt", "Iron rod", "Ratchet", "Rod", "Roller bearing"]


def test_import_pasted_text_skips_blanks_and_duplicates(logged_in: TestClient) -> None:
    logged_in.post("/api/materials", json={"name": "Rod"})
    response = logged_in.post(
        "/api/materials/import-text", json={"text": "Materials\nRatchet\n\n  rod \nGear\nratchet\n"}
    )
    assert response.json() == {"added": 2, "already_there": 2}
    assert _names(logged_in) == ["Gear", "Ratchet", "Rod"]


def test_import_excel_with_hsn_and_unit(logged_in: TestClient) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Name", "HSN", "Unit"])
    ws.append(["Ratchet", 8467, "Nos"])
    ws.append(["Gear wheel", None, None])
    buffer = io.BytesIO()
    wb.save(buffer)
    response = logged_in.post(
        "/api/materials/import-file",
        files={"file": ("materials.xlsx", buffer.getvalue(), "application/octet-stream")},
    )
    assert response.json() == {"added": 2, "already_there": 0}
    ratchet = logged_in.get("/api/materials", params={"search": "ratchet"}).json()[0]
    assert (ratchet["hsn_sac"], ratchet["unit"]) == ("8467", "Nos")


def test_import_rejects_other_file_types(logged_in: TestClient) -> None:
    response = logged_in.post(
        "/api/materials/import-file", files={"file": ("list.pdf", b"%PDF", "application/pdf")}
    )
    assert response.status_code == 400
    assert ".xlsx, .csv or .txt" in response.json()["detail"]


def test_file_parsing() -> None:
    assert [r.name for r in rows_from_text("a\n b \n\nc")] == ["a", "b", "c"]
    csv_rows = rows_from_file("m.csv", b"Material,HSN\nRod,7214\nNut,\n")
    assert [(r.name, r.hsn_sac) for r in csv_rows] == [("Rod", "7214"), ("Nut", "")]


def test_material_code_must_be_four_digits(logged_in: TestClient) -> None:
    response = logged_in.post(
        "/api/materials", json={"name": "Ratchet", "hsn_sac": "84669390", "unit": "Nos"}
    )
    assert response.status_code == 422
    assert "4 digits" in response.text


def test_imported_material_with_a_long_code_keeps_its_name(logged_in: TestClient) -> None:
    response = logged_in.post(
        "/api/materials/import-file",
        files={"file": ("list.csv", b"Ratchet,84669390,Nos\nRod,7214,Nos\n")},
    )
    assert response.status_code == 200, response.text
    saved = {m["name"]: m["hsn_sac"] for m in logged_in.get("/api/materials").json()}
    assert saved == {"Ratchet": "", "Rod": "7214"}
