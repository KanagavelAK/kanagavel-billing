"""Backups page: list, back up now, download, copy in a backup file, restore."""

import asyncio
import logging
import shutil
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.auth.models import User
from app.auth.passwords import verify_password
from app.backup import service
from app.backup.service import BackupError
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db, get_engine

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/backups", tags=["backups"], dependencies=[Depends(current_user)])


class BackupOut(BaseModel):
    name: str
    size: int
    created_at: datetime
    label: str
    kind: str  # "Daily", "Back up now", ...
    business_name: str
    bills: int
    purchases: int
    files: int


class BackupList(BaseModel):
    folder: str  # where the zips are, as the user sees it (D:\KanagavelBackups)
    keep: int
    automatic: bool
    backups: list[BackupOut]


class RestoreIn(BaseModel):
    password: str


def _out(info: service.BackupInfo) -> BackupOut:
    return BackupOut(
        name=info.name,
        size=info.size,
        created_at=info.created_at,
        label=info.label,
        kind=service.LABELS.get(info.label, info.label),
        business_name=info.business_name,
        bills=info.counts.get("bills", 0),
        purchases=info.counts.get("purchase_bills", 0),
        files=info.files,
    )


def _folder(settings: Settings) -> str:
    return (settings.host_backup_dir or str(settings.backup_dir)).replace("/", "\\")


def _path(settings: Settings, name: str):
    path = settings.backup_dir / name
    if not service.NAME.match(name) or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Backup not found")
    return path


@router.get("")
def list_backups(settings: Settings = Depends(get_settings)) -> BackupList:
    backups = []
    for name in service.list_names(settings.backup_dir):
        try:
            backups.append(_out(service.info(settings.backup_dir / name)))
        except BackupError:
            continue  # a damaged or foreign zip with a matching name: leave it out
    return BackupList(
        folder=_folder(settings), keep=service.KEEP, automatic=settings.auto_backup, backups=backups
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def back_up_now(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> BackupOut:
    try:
        path = service.create_backup(
            db.get_bind(), settings.data_dir, settings.backup_dir, "manual", settings.timezone
        )
    except OSError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Could not write the backup to {_folder(settings)}. Is the drive connected?",
        ) from exc
    audit.record(db, "backup.created", entity_type="backup", entity_id=path.name)
    db.commit()
    return _out(service.info(path))


@router.get("/{name}")
def download(name: str, settings: Settings = Depends(get_settings)) -> FileResponse:
    return FileResponse(_path(settings, name), media_type="application/zip", filename=name)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload(file: UploadFile, settings: Settings = Depends(get_settings)) -> BackupOut:
    """Copy a backup file (e.g. from another computer) into the backup folder."""
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    partial = settings.backup_dir / "upload.zip.partial"
    try:
        with open(partial, "wb") as out:
            await run_in_threadpool(shutil.copyfileobj, file.file, out)
        manifest = service.read_manifest(partial)
        made = datetime.fromisoformat(manifest["created_at"])
        target = settings.backup_dir / f"kanagavel-{service._stamp(made)}-uploaded.zip"
        partial.replace(target)
    except BackupError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    finally:
        partial.unlink(missing_ok=True)
    return _out(service.info(target))


@router.post("/{name}/restore")
def restore(
    name: str,
    body: RestoreIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    path = _path(settings, name)
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That password is not right")
    engine = db.get_bind()
    db.commit()  # release this request's locks: the restore empties every table
    db.close()
    try:
        safety = service.restore_backup(
            engine, path, settings.data_dir, settings.backup_dir, settings.timezone
        )
    except BackupError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    with Session(engine) as after:
        audit.record(
            after, "backup.restored", entity_type="backup", entity_id=name, safety=safety.name
        )
        after.commit()
    return {
        "message": f"Restored {name}. Log in again with the password from that time.",
        "safety_backup": safety.name,
    }


async def daily_backups(settings: Settings) -> None:
    """While the app runs: one backup per day (checked every hour, first a minute after start)."""
    await asyncio.sleep(60)
    while True:
        try:
            if service.last_backup_day(settings.backup_dir) != clock.local_today(settings.timezone):
                await run_in_threadpool(
                    service.create_backup,
                    get_engine(),
                    settings.data_dir,
                    settings.backup_dir,
                    "daily",
                    settings.timezone,
                )
        except Exception:
            log.exception("Daily backup failed; trying again in an hour")
        await asyncio.sleep(3600)
