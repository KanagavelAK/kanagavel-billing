"""Backups: one .zip with the whole database and every file in the data folder.

    kanagavel-2026-10-31_2130-daily.zip
      manifest.json          what is inside (made by which app version, counts)
      database/<table>.json  every row of every table
      files/...              the data folder as it was (year folders: bills, scans)

The database part is plain JSON written through SQLAlchemy, so it does not depend on the
PostgreSQL version. A backup made by an older version of the app restores fine: the
database is put back at that version's layout, then upgraded.

Restoring first makes a "before-restore" backup of the current state, so it can be undone.
"""

import base64
import json
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, MetaData, Table, select, text
from sqlalchemy import types as sa_types

from app.core import clock

FORMAT = 1
KEEP = 30  # newest backups kept; older ones are deleted
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
# kanagavel-<date>_<time>-<label>[-<n> when two are made in the same second].zip
NAME = re.compile(r"^kanagavel-(\d{4}-\d{2}-\d{2})_(\d{4,6})-([a-z]+(?:-[a-z]+)*)(?:-(\d+))?\.zip$")
LABELS = {
    "daily": "Daily",
    "manual": "Back up now",
    "before-restore": "Before a restore",
    "uploaded": "Copied in",
}

# Logins in progress and reset links are not worth keeping; everything else is.
SKIP_TABLES = {"alembic_version", "user_sessions", "password_reset_tokens"}
TEMP_DIRS = (".restore-new", ".restore-old")


class BackupError(Exception):
    """A backup can't be made or restored; the message is for the user."""


@dataclass
class BackupInfo:
    name: str
    size: int
    created_at: datetime
    label: str
    business_name: str
    revision: str
    counts: dict[str, int]
    files: int


# --- encoding rows ---


def _encode(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, memoryview)):
        return base64.b64encode(bytes(value)).decode()
    return value


def _decode(value: Any, column_type: sa_types.TypeEngine) -> Any:
    if value is None:
        return None
    if isinstance(column_type, sa_types.DateTime):
        return datetime.fromisoformat(value)
    if isinstance(column_type, sa_types.Date):
        return date.fromisoformat(value)
    if isinstance(column_type, sa_types.Numeric) and not isinstance(column_type, sa_types.Float):
        return Decimal(value)
    if isinstance(column_type, sa_types.LargeBinary):
        return base64.b64decode(value)
    return value


def _tables(conn: Connection) -> list[Table]:
    """The tables as they are in the database right now (whatever the app version)."""
    meta = MetaData()
    meta.reflect(bind=conn)
    return [t for t in meta.sorted_tables if t.name not in SKIP_TABLES]


def _revision(conn: Connection) -> str:
    return conn.scalar(text("SELECT version_num FROM alembic_version")) or ""


# --- making backups ---


def _stamp(now: datetime) -> str:
    return now.strftime("%Y-%m-%d_%H%M%S")


def create_backup(
    engine: Engine, data_dir: Path, backup_dir: Path, label: str, timezone: str
) -> Path:
    """Write a new backup zip and return its path (older ones beyond KEEP are deleted)."""
    if label not in LABELS:
        raise ValueError(label)
    backup_dir.mkdir(parents=True, exist_ok=True)
    now = clock.local_now(timezone)
    target = backup_dir / f"kanagavel-{_stamp(now)}-{label}.zip"
    n = 1
    while target.exists():
        n += 1
        target = backup_dir / f"kanagavel-{_stamp(now)}-{label}-{n}.zip"
    partial = target.with_suffix(".zip.partial")
    counts: dict[str, int] = {}
    files = 0
    try:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf, engine.connect() as conn:
            # One snapshot of the whole database, even if bills are saved meanwhile.
            conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            revision = _revision(conn)
            business = conn.execute(text("SELECT name FROM business_profile LIMIT 1")).scalar()
            for table in _tables(conn):
                rows = [
                    {k: _encode(v) for k, v in row._mapping.items()}
                    for row in conn.execute(select(table))
                ]
                counts[table.name] = len(rows)
                zf.writestr(f"database/{table.name}.json", json.dumps(rows, ensure_ascii=False))
            conn.rollback()
            if data_dir.is_dir():
                for path in sorted(data_dir.rglob("*")):
                    rel = path.relative_to(data_dir)
                    if (
                        path.is_file()
                        and rel.parts[0] not in TEMP_DIRS
                        and not path.name.endswith(".saving")
                    ):
                        zf.write(path, f"files/{rel.as_posix()}")
                        files += 1
            manifest = {
                "format": FORMAT,
                "created_at": now.isoformat(),
                "label": label,
                "revision": revision,
                "business_name": business or "",
                "counts": counts,
                "files": files,
            }
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        partial.replace(target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    prune(backup_dir)
    return target


def prune(backup_dir: Path, keep: int = KEEP) -> None:
    for old in list_names(backup_dir)[keep:]:
        (backup_dir / old).unlink(missing_ok=True)


def list_names(backup_dir: Path) -> list[str]:
    """Backup file names, newest first."""
    if not backup_dir.is_dir():
        return []
    names = [p.name for p in backup_dir.iterdir() if p.is_file() and NAME.match(p.name)]

    def order(name: str) -> tuple[str, str, int]:
        m = NAME.match(name)
        return m.group(1), m.group(2), int(m.group(4) or 1)

    return sorted(names, key=order, reverse=True)


def read_manifest(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("manifest.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise BackupError(f"{path.name} is not a backup made by this app") from exc
    if manifest.get("format") != FORMAT:
        raise BackupError(f"{path.name} was made by a different version of the app")
    return manifest


def info(path: Path) -> BackupInfo:
    m = read_manifest(path)
    return BackupInfo(
        name=path.name,
        size=path.stat().st_size,
        created_at=datetime.fromisoformat(m["created_at"]),
        label=m["label"],
        business_name=m.get("business_name", ""),
        revision=m["revision"],
        counts=m["counts"],
        files=m["files"],
    )


def last_backup_day(backup_dir: Path) -> date | None:
    names = list_names(backup_dir)
    return date.fromisoformat(NAME.match(names[0]).group(1)) if names else None


# --- restoring ---


def _alembic(conn: Connection) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["connection"] = conn
    cfg.attributes["configure_logger"] = False
    return cfg


def _check_revision(revision: str) -> None:
    script = ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))
    try:
        script.get_revision(revision)
    except Exception:
        revision = ""
    if not revision:
        raise BackupError(
            "This backup was made by a newer version of the app. Update the app first "
            "(update.bat), then restore."
        )


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = []
    for member in zf.infolist():
        if not member.filename.startswith("files/") or member.is_dir():
            continue
        rel = PurePosixPath(member.filename[len("files/") :])
        if rel.is_absolute() or ".." in rel.parts or not rel.parts or ":" in rel.parts[0]:
            raise BackupError("The backup contains a file in an unexpected place; not restored")
        members.append(member)
    return members


def _swap_in_files(zf: zipfile.ZipFile, data_dir: Path) -> Path:
    """Put the backup's files in place. Returns the folder holding the old files."""
    new, old = data_dir / ".restore-new", data_dir / ".restore-old"
    for leftover in (new, old):
        shutil.rmtree(leftover, ignore_errors=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    for member in _safe_members(zf):
        target = new / member.filename[len("files/") :]
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(member) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
    new.mkdir(exist_ok=True)
    old.mkdir()
    moved: list[Path] = []
    try:
        for entry in list(data_dir.iterdir()):
            if entry.name not in TEMP_DIRS:
                entry.rename(old / entry.name)
                moved.append(entry)
        for entry in list(new.iterdir()):
            entry.rename(data_dir / entry.name)
    except OSError as exc:
        _put_back(data_dir, old)
        shutil.rmtree(new, ignore_errors=True)
        raise BackupError(
            "Could not replace the bill files. If a bill or scan is open (Excel, PDF viewer), "
            "close it and try again. Nothing was changed."
        ) from exc
    shutil.rmtree(new, ignore_errors=True)
    return old


def _put_back(data_dir: Path, old: Path) -> None:
    """Undo a file swap: remove what came from the backup, return the old files."""
    for entry in list(data_dir.iterdir()):
        if entry.name not in TEMP_DIRS:
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
    for entry in list(old.iterdir()):
        entry.rename(data_dir / entry.name)
    shutil.rmtree(old, ignore_errors=True)


def _restore_database(engine: Engine, zf: zipfile.ZipFile, revision: str) -> None:
    with engine.begin() as conn:
        if _revision(conn) != revision:
            command.downgrade(_alembic(conn), revision)  # the layout the backup was made with
        tables = _tables(conn)
        names = ", ".join(f'"{t.name}"' for t in tables)
        conn.execute(
            text(f"TRUNCATE {names}, user_sessions, password_reset_tokens RESTART IDENTITY CASCADE")
        )
        for table in tables:
            try:
                rows = json.loads(zf.read(f"database/{table.name}.json"))
            except KeyError:
                continue
            if rows:
                cols = {c.name: c.type for c in table.columns}
                conn.execute(
                    table.insert(),
                    [{k: _decode(v, cols[k]) for k, v in row.items() if k in cols} for row in rows],
                )
            if "id" in table.columns:  # new rows continue after the restored ids
                seq = conn.scalar(
                    text("SELECT pg_get_serial_sequence(:t, 'id')"), {"t": table.name}
                )
                if seq:
                    top = conn.scalar(text(f'SELECT COALESCE(MAX(id), 0) FROM "{table.name}"'))
                    conn.execute(
                        text("SELECT setval(:seq, :next, false)"), {"seq": seq, "next": top + 1}
                    )
        command.upgrade(_alembic(conn), "head")


def restore_backup(
    engine: Engine, path: Path, data_dir: Path, backup_dir: Path, timezone: str
) -> Path:
    """Replace the database and the data folder with the backup. Returns the safety backup."""
    manifest = read_manifest(path)
    _check_revision(manifest["revision"])
    with zipfile.ZipFile(path) as zf:
        _safe_members(zf)  # refuse odd paths before touching anything
        safety = create_backup(engine, data_dir, backup_dir, "before-restore", timezone)
        old = _swap_in_files(zf, data_dir)
        try:
            _restore_database(engine, zf, manifest["revision"])
        except Exception as exc:
            _put_back(data_dir, old)
            raise BackupError(
                f"The restore failed, so the files were put back. If anything looks wrong, "
                f"restore {safety.name} (made just now)."
            ) from exc
    shutil.rmtree(old, ignore_errors=True)
    return safety
