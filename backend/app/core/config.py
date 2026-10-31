"""App settings, read from environment variables (set in the project's .env for Docker).

Defaults are for local development against the dev database (docker-compose.dev.yml).
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+psycopg://kanagavel:kanagavel-dev@127.0.0.1:5433/kanagavel"
    app_base_url: str = "http://localhost:8765"
    frontend_dist: Path | None = None

    # Bills, scans and other files (year folders). In Docker this is /data, mounted from
    # HOST_DATA_DIR (e.g. D:/KanagavelData), which is only used to show paths to the user.
    data_dir: Path = Path(__file__).resolve().parents[3] / "output" / "data"
    host_data_dir: str = ""
    # Backup zips. In Docker this is /backups, mounted from HOST_BACKUP_DIR.
    backup_dir: Path = Path(__file__).resolve().parents[3] / "output" / "backups"
    host_backup_dir: str = ""
    auto_backup: bool = True  # one backup a day while the app runs (off in tests)
    timezone: str = "Asia/Kolkata"

    cookie_secure: bool = False
    session_days: int = 30

    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_username and self.smtp_password)


@lru_cache
def get_settings() -> Settings:
    return Settings()
