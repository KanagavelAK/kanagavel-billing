"""Shared test fixtures. API tests use a real PostgreSQL test database.

Start the dev database first:  docker compose -f docker-compose.dev.yml up -d
"""

import os
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.billing.gstin import gstin_check_char
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import Base, get_db
from app.mail.sender import OutgoingEmail, get_mailer
from app.main import app

BACKEND = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://kanagavel:kanagavel-dev@127.0.0.1:5433/kanagavel_test",
)


def make_gstin(first14: str) -> str:
    return first14 + gstin_check_char(first14)


BUSINESS = {
    "name": "Demo Enterprises",
    "address": "No 1, Sample Street, Chennai-600001",
    "email": "www.demo-enterprises@example.com",
    "phone": "9000000001",
    "gstin": make_gstin("33ABCDE1234F1Z"),
}
SETUP = {
    "username": "owner",
    "password": "correct-horse-1",
    "recovery_email": "owner@example.com",
    "business": BUSINESS,
}


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    def send(self, email: OutgoingEmail) -> None:
        self.sent.append(email)


class FakeClock:
    def __init__(self) -> None:
        self.offset = timedelta()

    def advance(self, **kwargs: float) -> None:
        self.offset += timedelta(**kwargs)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(TEST_DATABASE_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    except OperationalError:
        pytest.fail(
            "Test database is not reachable. Start it with: "
            "docker compose -f docker-compose.dev.yml up -d",
            pytrace=False,
        )
    finally:
        admin.dispose()

    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        cfg = Config(str(BACKEND / "alembic.ini"))
        cfg.attributes["connection"] = conn
        cfg.attributes["configure_logger"] = False
        command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as session:
        yield session
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=TEST_DATABASE_URL,
        app_base_url="http://localhost:8080",
        smtp_username="sender@example.com",
        smtp_password="app-password",
        data_dir=tmp_path / "data",
        host_data_dir="D:/KanagavelData",
        backup_dir=tmp_path / "backups",
        host_backup_dir="D:/KanagavelBackups",
        auto_backup=False,
    )


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock()
    real = clock.utcnow

    def now() -> datetime:
        return real() + fake.offset

    monkeypatch.setattr(clock, "utcnow", now)
    return fake


@pytest.fixture
def client(
    engine: Engine, db: Session, settings: Settings, mailer: FakeMailer
) -> Iterator[TestClient]:
    def override_db() -> Iterator[Session]:
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_mailer] = lambda: mailer
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def logged_in(client: TestClient) -> TestClient:
    response = client.post("/api/setup", json=SETUP)
    assert response.status_code == 201, response.text
    return client
