"""Backups: back up now, list, download, copy in, restore (all made-up data)."""

import io
import json
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.backup import service
from app.core.config import Settings
from tests.conftest import SETUP
from tests.test_bills import KA, TN, _bill, _company

PASSWORD = {"password": SETUP["password"]}


def _back_up(client: TestClient) -> dict:
    response = client.post("/api/backups")
    assert response.status_code == 201, response.text
    return response.json()


def _login(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login", json={"username": SETUP["username"], "password": SETUP["password"]}
    )
    assert response.status_code == 200, response.text


def _rewrite(path: Path, change) -> None:
    """Edit a backup zip in place: change(manifest, members) may alter both."""
    with zipfile.ZipFile(path) as zf:
        members = {n: zf.read(n) for n in zf.namelist()}
    manifest = json.loads(members.pop("manifest.json"))
    change(manifest, members)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, data in members.items():
            zf.writestr(name, data)


@pytest.fixture
def one_bill(logged_in: TestClient) -> dict:
    company = _company(logged_in, TN)
    return _bill(logged_in, company)


def test_back_up_now_and_list(logged_in: TestClient, settings: Settings, one_bill: dict) -> None:
    made = _back_up(logged_in)
    # Two files: the bill in its company folder and its copy in All Bills.
    assert made["kind"] == "Back up now" and made["bills"] == 1 and made["files"] == 2
    listing = logged_in.get("/api/backups").json()
    assert listing["folder"] == "D:\\KanagavelBackups"
    assert [b["name"] for b in listing["backups"]] == [made["name"]]

    with zipfile.ZipFile(settings.backup_dir / made["name"]) as zf:
        names = zf.namelist()
        assert "database/bills.json" in names and "database/user_sessions.json" not in names
        excel = [n for n in names if n.startswith("files/") and n.endswith(".xlsx")]
        assert len(excel) == 2
        assert json.loads(zf.read("manifest.json"))["business_name"] == "Demo Enterprises"

    download = logged_in.get(f"/api/backups/{made['name']}")
    assert download.status_code == 200 and download.content[:2] == b"PK"
    assert logged_in.get("/api/backups/../secret").status_code == 404


def test_restore_puts_everything_back(
    logged_in: TestClient, settings: Settings, one_bill: dict
) -> None:
    made = _back_up(logged_in)
    excel = next(settings.data_dir.glob("*/Bills/*/*.xlsx"))
    original = excel.read_bytes()

    # Changes after the backup: a new company and bill, and the old file damaged.
    _bill(logged_in, _company(logged_in, KA))
    excel.write_bytes(b"changed")
    assert len(logged_in.get("/api/companies").json()) == 2

    wrong = logged_in.post(f"/api/backups/{made['name']}/restore", json={"password": "nope"})
    assert wrong.status_code == 403

    done = logged_in.post(f"/api/backups/{made['name']}/restore", json=PASSWORD)
    assert done.status_code == 200, done.text
    assert done.json()["safety_backup"].endswith("-before-restore.zip")

    # Every login ends with a restore.
    assert logged_in.get("/api/companies").status_code == 401
    _login(logged_in)
    assert [c["name"] for c in logged_in.get("/api/companies").json()] == [TN["name"]]
    assert excel.read_bytes() == original
    assert len(list(settings.data_dir.rglob("*.xlsx"))) == 2  # the bill and its All Bills copy
    assert not any(p.name.startswith(".restore") for p in settings.data_dir.iterdir())

    # New rows carry on after the restored ones.
    assert _company(logged_in, KA) == 2

    # The safety backup holds the state just before the restore, so it can be undone.
    safety = done.json()["safety_backup"]
    assert logged_in.post(f"/api/backups/{safety}/restore", json=PASSWORD).status_code == 200
    _login(logged_in)
    assert len(logged_in.get("/api/companies").json()) == 2


def test_backup_from_an_older_version_is_upgraded(
    logged_in: TestClient, settings: Settings, one_bill: dict
) -> None:
    made = _back_up(logged_in)

    def as_version_0005(manifest: dict, members: dict) -> None:  # before purchase bills
        manifest["revision"] = "0005"
        members.pop("database/purchase_bills.json")
        members.pop("database/purchase_payments.json")

    _rewrite(settings.backup_dir / made["name"], as_version_0005)
    done = logged_in.post(f"/api/backups/{made['name']}/restore", json=PASSWORD)
    assert done.status_code == 200, done.text
    _login(logged_in)
    assert len(logged_in.get("/api/bills", params={"fy": 2025}).json()) == 1
    assert logged_in.get("/api/purchases", params={"fy": 2025}).json() == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda m, f: m.update(revision="9999"), "newer version"),
        (lambda m, f: f.update({"files/../outside.txt": b"x"}), "unexpected place"),
    ],
)
def test_bad_backups_are_refused(
    logged_in: TestClient, settings: Settings, one_bill: dict, change, message: str
) -> None:
    made = _back_up(logged_in)
    _rewrite(settings.backup_dir / made["name"], change)
    refused = logged_in.post(f"/api/backups/{made['name']}/restore", json=PASSWORD)
    assert refused.status_code == 409 and message in refused.json()["detail"]
    assert len(logged_in.get("/api/companies").json()) == 1  # nothing changed, still logged in
    assert not (settings.data_dir.parent / "outside.txt").exists()


def test_copy_in_a_backup_file(logged_in: TestClient, settings: Settings, one_bill: dict) -> None:
    made = _back_up(logged_in)
    data = (settings.backup_dir / made["name"]).read_bytes()
    (settings.backup_dir / made["name"]).unlink()

    copied = logged_in.post("/api/backups/upload", files={"file": ("from-office.zip", data)})
    assert copied.status_code == 201, copied.text
    assert copied.json()["name"].endswith("-uploaded.zip") and copied.json()["bills"] == 1

    junk = logged_in.post(
        "/api/backups/upload", files={"file": ("x.zip", io.BytesIO(b"no").read())}
    )
    assert junk.status_code == 400


def test_only_the_newest_30_are_kept(tmp_path: Path) -> None:
    assert service.last_backup_day(tmp_path) is None
    first = date(2026, 9, 1)
    for i in range(32):
        day = first + timedelta(days=i)
        (tmp_path / f"kanagavel-{day.isoformat()}_090000-daily.zip").write_bytes(b"")
    (tmp_path / "notes.txt").write_text("not a backup")
    service.prune(tmp_path)
    names = service.list_names(tmp_path)
    assert len(names) == 30 and names[-1].startswith("kanagavel-2026-09-03")  # 2 oldest gone
    assert (tmp_path / "notes.txt").exists()
    assert service.last_backup_day(tmp_path) == date(2026, 10, 2)


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/backups").status_code == 401


def test_daily_backup_once_a_day(
    engine, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The background job makes one backup a day: none yet -> one; again the same day -> none."""
    import asyncio

    from app.backup import router

    monkeypatch.setattr(router, "get_engine", lambda: engine)
    rounds = []

    async def fake_sleep(seconds: float) -> None:
        rounds.append(seconds)
        if len(rounds) > 3:
            raise asyncio.CancelledError

    monkeypatch.setattr(router.asyncio, "sleep", fake_sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(router.daily_backups(settings))
    names = service.list_names(settings.backup_dir)
    assert len(names) == 1 and names[0].endswith("-daily.zip")
