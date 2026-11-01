"""GST-only entries: just the GST amount of a paper purchase bill, with a scan if there is one."""

from datetime import date
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.bills import service as files
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.purchases.models import PurchaseGstEntry
from app.storage.paths import PURCHASE_BILLS, fy_start_year
from app.storage.scans import extension, media_type, read_scan

router = APIRouter(
    prefix="/api/purchase-gst", tags=["purchases"], dependencies=[Depends(current_user)]
)

GST_ONLY_FOLDER = "GST only"


class GstEntryIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    entry_date: date
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    note: str = Field(default="", max_length=200)


class GstEntryOut(BaseModel):
    id: int
    fy: int
    entry_date: date
    amount: Decimal
    note: str
    has_scan: bool


def _entry(db: Session, entry_id: int) -> PurchaseGstEntry:
    entry = db.get(PurchaseGstEntry, entry_id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    return entry


def _out(entry: PurchaseGstEntry) -> GstEntryOut:
    return GstEntryOut(
        id=entry.id,
        fy=entry.fy,
        entry_date=entry.entry_date,
        amount=entry.amount,
        note=entry.note,
        has_scan=bool(entry.scan_path),
    )


def _scan_path(entry: PurchaseGstEntry, ext: str) -> str:
    """e.g. "2026/Purchase Bills/GST only/2026-10-14-7.pdf"."""
    name = f"{entry.entry_date.isoformat()}-{entry.id}{ext}"
    return str(PurePosixPath(str(entry.fy), PURCHASE_BILLS, GST_ONLY_FOLDER, name))


@router.get("")
def list_entries(
    fy: int | None = None,
    start: date | None = None,
    end: date | None = None,
    db: Session = Depends(get_db),
) -> list[GstEntryOut]:
    """Newest first, for one financial year and/or a period."""
    query = select(PurchaseGstEntry).order_by(
        PurchaseGstEntry.entry_date.desc(), PurchaseGstEntry.id.desc()
    )
    if fy is not None:
        query = query.where(PurchaseGstEntry.fy == fy)
    if start is not None:
        query = query.where(PurchaseGstEntry.entry_date >= start)
    if end is not None:
        query = query.where(PurchaseGstEntry.entry_date <= end)
    return [_out(e) for e in db.scalars(query)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_entry(body: GstEntryIn, db: Session = Depends(get_db)) -> GstEntryOut:
    now = clock.utcnow()
    entry = PurchaseGstEntry(
        fy=fy_start_year(body.entry_date),
        entry_date=body.entry_date,
        amount=body.amount,
        note=body.note,
        scan_path="",
        created_at=now,
        updated_at=now,
    )
    db.add(entry)
    db.flush()
    audit.record(
        db,
        "purchase_gst.created",
        entity_type="purchase_gst",
        entity_id=str(entry.id),
        date=body.entry_date.isoformat(),
        amount=str(body.amount),
    )
    db.commit()
    db.refresh(entry)  # the amount as stored (2 decimals)
    return _out(entry)


@router.put("/{entry_id}")
def update_entry(
    entry_id: int,
    body: GstEntryIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GstEntryOut:
    entry = _entry(db, entry_id)
    before = {"date": entry.entry_date.isoformat(), "amount": str(entry.amount), "note": entry.note}
    entry.entry_date = body.entry_date
    entry.fy = fy_start_year(body.entry_date)
    entry.amount = body.amount
    entry.note = body.note
    entry.updated_at = clock.utcnow()
    if entry.scan_path:  # the file is named after the date and kept in that year's folder
        new_scan = _scan_path(entry, extension(entry.scan_path))
        try:
            files.move_file(settings.data_dir, entry.scan_path, new_scan)
        except files.BillFileError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
        entry.scan_path = new_scan
    audit.record(
        db, "purchase_gst.updated", entity_type="purchase_gst", entity_id=str(entry.id), **before
    )
    db.commit()
    db.refresh(entry)
    return _out(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(
    entry_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Response:
    entry = _entry(db, entry_id)
    scan = entry.scan_path
    audit.record(
        db,
        "purchase_gst.deleted",
        entity_type="purchase_gst",
        entity_id=str(entry.id),
        date=entry.entry_date.isoformat(),
        amount=str(entry.amount),
    )
    db.delete(entry)
    db.commit()
    if scan:
        files.remove_file(settings.data_dir, scan)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{entry_id}/scan")
async def upload_scan(
    entry_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GstEntryOut:
    entry = _entry(db, entry_id)
    data, ext = await read_scan(file)
    new_path = _scan_path(entry, ext)
    try:
        files.write_file(settings.data_dir, new_path, data)
    except files.BillFileError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    if entry.scan_path and entry.scan_path != new_path:
        files.remove_file(settings.data_dir, entry.scan_path)  # e.g. PDF replaced by JPG
    entry.scan_path = new_path
    entry.updated_at = clock.utcnow()
    audit.record(
        db, "purchase_gst.scan_uploaded", entity_type="purchase_gst", entity_id=str(entry.id)
    )
    db.commit()
    return _out(entry)


@router.get("/{entry_id}/scan")
def view_scan(
    entry_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> FileResponse:
    entry = _entry(db, entry_id)
    path = settings.data_dir / entry.scan_path if entry.scan_path else None
    if path is None or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No scanned copy for this entry")
    return FileResponse(
        path,
        media_type=media_type(path.name),
        filename=path.name,
        content_disposition_type="inline",
    )
