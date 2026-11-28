import zipfile
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.billing.states import state_name
from app.bills import service
from app.bills.models import CANCELLED, ISSUED, Bill
from app.bills.schemas import (
    MAX_DESCRIPTION,
    BillIn,
    BillOut,
    BillStats,
    BillSummary,
    Numbering,
)
from app.business.models import BusinessProfile
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.excel.layout import MAX_ITEMS
from app.excel.preview import sheet_preview
from app.excel.renderer import item_rows_needed
from app.parties.models import Company
from app.payments.service import paid_amount, payment_fields
from app.storage.paths import fy_start_year

router = APIRouter(prefix="/api/bills", tags=["bills"], dependencies=[Depends(current_user)])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def local_today(settings: Settings) -> date:
    return clock.local_today(settings.timezone)


def _business(db: Session) -> BusinessProfile:
    business = db.get(BusinessProfile, 1)
    if business is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Set up the business details first")
    return business


def _company(db: Session, company_id: int) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a company")
    return company


def _bill(db: Session, bill_id: int) -> Bill:
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bill not found")
    return bill


def _out(db: Session, bill: Bill, settings: Settings) -> BillOut:
    pdf = service.current_pdf(settings.data_dir, bill)
    return BillOut.model_validate(
        {
            **{c: getattr(bill, c) for c in BillOut.model_fields if hasattr(bill, c)},
            "company_state_name": state_name(bill.company_state_code),
            "file_location": service.display_path(
                bill.file_path, settings.data_dir, settings.host_data_dir
            ),
            "can_delete": service.is_latest(db, bill) and not bill.payments,
            "items": bill.items,
            "payments": bill.payments,
            "emails": bill.emails,
            "signed_copy_name": bill.signed_copy_path.rsplit("/", 1)[-1]
            if bill.signed_copy_path
            else "",
            "signed_copy_location": service.display_path(
                bill.signed_copy_path, settings.data_dir, settings.host_data_dir
            )
            if bill.signed_copy_path
            else "",
            "pdf_name": pdf.name if pdf else "",
            "pdf_location": service.display_path(
                service.pdf_path(bill), settings.data_dir, settings.host_data_dir
            )
            if pdf
            else "",
            **payment_fields(bill, local_today(settings)),
        }
    )


def _snapshot(bill: Bill) -> dict:
    return {
        "company": bill.company_name,
        "date": bill.bill_date.isoformat(),
        "gst_rate": str(bill.gst_rate),
        "total": str(bill.total),
        "items": [
            {
                "description": i.description,
                "qty": str(i.qty),
                "rate": str(i.rate),
                "amount": str(i.amount),
            }
            for i in bill.items
        ],
    }


def _check_total(bill: Bill) -> None:
    if bill.total <= 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The bill total must be more than zero"
        )
    received = paid_amount(bill)
    if bill.total < received:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"The total can't be less than what is already received (₹{received}). "
            "Remove the payment first if it was entered by mistake.",
        )


def _save_file(bill: Bill, business: BusinessProfile, settings: Settings) -> None:
    try:
        service.save_bill_file(settings.data_dir, bill, business)
    except service.BillFileError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/years")
def list_years(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[int]:
    """Financial years that have bills, plus the current one (newest first)."""
    years = set(db.scalars(select(Bill.fy).distinct()))
    years.add(fy_start_year(local_today(settings)))
    return sorted(years, reverse=True)


@router.get("/stats")
def stats(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> BillStats:
    today = local_today(settings)
    month_start = today.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    # The whole month: bills are often dated ahead, later in the month.
    in_month = (Bill.bill_date >= month_start, Bill.bill_date < next_month, Bill.status == ISSUED)
    total, count = db.execute(
        select(func.coalesce(func.sum(Bill.total), 0), func.count()).where(*in_month)
    ).one()
    return BillStats(
        month_label=today.strftime("%B %Y"), month_total=Decimal(total), month_count=count
    )


@router.get("/numbering")
def get_numbering(
    fy: int | None = None, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Numbering:
    fy = fy or fy_start_year(local_today(settings))
    next_number, last = service.numbering(db, fy)
    return Numbering(fy=fy, next_number=next_number, last_used=last)


@router.put("/numbering")
def set_numbering(body: Numbering, db: Session = Depends(get_db)) -> Numbering:
    try:
        service.set_next_number(db, body.fy, body.next_number)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    audit.record(db, "bills.numbering_set", fy=body.fy, next_number=body.next_number)
    db.commit()
    next_number, last = service.numbering(db, body.fy)
    return Numbering(fy=body.fy, next_number=next_number, last_used=last)


@router.get("")
def list_bills(
    fy: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[BillSummary]:
    today = local_today(settings)
    bills = db.scalars(select(Bill).where(Bill.fy == fy).order_by(Bill.number.desc()))
    return [
        BillSummary.model_validate(
            {
                **{f: getattr(b, f) for f in BillSummary.model_fields if hasattr(b, f)},
                **payment_fields(b, today),
            }
        )
        for b in bills
    ]


def _check_descriptions(body: BillIn, settings: Settings) -> None:
    """Older bills keep one line per item; newer ones must fit the bill's item rows."""
    descriptions = [item.description for item in body.items]
    earliest = service.lines_allowed_from(local_today(settings))
    if body.bill_date < earliest:
        for text in descriptions:
            if "\n" in text or len(text) > MAX_DESCRIPTION:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Bills dated before {earliest:%d/%m/%Y} keep each item to one line of up to "
                    f'{MAX_DESCRIPTION} characters: "{text.splitlines()[0][:40]}…"',
                )
        return
    needed = item_rows_needed(descriptions)
    if needed > MAX_ITEMS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"The items need {needed} lines on the bill, but it has room for {MAX_ITEMS}. "
            "Shorten a description or remove an item.",
        )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_bill(
    body: BillIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> BillOut:
    _check_descriptions(body, settings)
    business = _business(db)
    company = _company(db, body.company_id)
    now = clock.utcnow()
    fy = fy_start_year(body.bill_date)
    bill = Bill(
        fy=fy, number=service.allocate_number(db, fy), status=ISSUED, created_at=now, updated_at=now
    )
    service.apply_bill(bill, body, company, business)
    _check_total(bill)
    bill.file_path = service.relative_path(bill)
    db.add(bill)
    db.flush()
    _save_file(bill, business, settings)  # on failure the whole bill (and its number) is undone
    audit.record(
        db,
        "bill.created",
        entity_type="bill",
        entity_id=str(bill.id),
        number=bill.number_text,
        fy=fy,
    )
    db.commit()
    return _out(db, bill, settings)


@router.get("/{bill_id}")
def get_bill(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> BillOut:
    return _out(db, _bill(db, bill_id), settings)


@router.put("/{bill_id}")
def update_bill(
    bill_id: int,
    body: BillIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BillOut:
    bill = _bill(db, bill_id)
    if bill.status == CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bill is cancelled. Restore it to edit.")
    if fy_start_year(body.bill_date) != bill.fy:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Bill {bill.number_text} belongs to the year {bill.fy} (April {bill.fy} to March "
            f"{bill.fy + 1}); choose a date in that period",
        )
    _check_descriptions(body, settings)
    business = _business(db)
    company = _company(db, body.company_id)
    before = _snapshot(bill)
    old_path = bill.file_path
    old_pdf = service.pdf_path(bill)
    service.apply_bill(bill, body, company, business)
    _check_total(bill)
    bill.file_path = service.relative_path(bill)
    bill.updated_at = clock.utcnow()
    db.flush()
    _save_file(bill, business, settings)
    if old_path != bill.file_path:
        service.remove_bill_file(settings.data_dir, old_path)
    service.remove_file(settings.data_dir, old_pdf)  # no longer matches the bill: make it again
    if bill.signed_copy_path:  # keep the signed copy next to the bill's new name/folder
        new_scan = service.signed_copy_path(bill, "." + bill.signed_copy_path.rsplit(".", 1)[-1])
        try:
            service.move_file(settings.data_dir, bill.signed_copy_path, new_scan)
        except service.BillFileError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
        bill.signed_copy_path = new_scan
    audit.record(db, "bill.updated", entity_type="bill", entity_id=str(bill.id), before=before)
    db.commit()
    return _out(db, bill, settings)


@router.post("/{bill_id}/cancel")
def cancel_bill(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> BillOut:
    bill = _bill(db, bill_id)
    if bill.payments:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This bill has payments recorded. Remove the payments first, then cancel it.",
        )
    bill.status = CANCELLED
    bill.updated_at = clock.utcnow()
    audit.record(db, "bill.cancelled", entity_type="bill", entity_id=str(bill.id))
    db.commit()
    return _out(db, bill, settings)


@router.post("/{bill_id}/restore")
def restore_bill(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> BillOut:
    bill = _bill(db, bill_id)
    bill.status = ISSUED
    bill.updated_at = clock.utcnow()
    audit.record(db, "bill.restored", entity_type="bill", entity_id=str(bill.id))
    db.commit()
    return _out(db, bill, settings)


@router.delete("/{bill_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bill(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Response:
    bill = _bill(db, bill_id)
    if not service.is_latest(db, bill):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only the latest bill of the year can be deleted (so bill numbers have no gaps). "
            "Cancel this bill instead.",
        )
    if bill.payments:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This bill has payments recorded. Remove the payments first, then delete it.",
        )
    service.release_number(db, bill)
    path = bill.file_path
    scan = bill.signed_copy_path
    pdf = service.pdf_path(bill)
    audit.record(db, "bill.deleted", entity_type="bill", entity_id=str(bill.id), **_snapshot(bill))
    db.delete(bill)
    db.commit()
    service.remove_bill_file(settings.data_dir, path)
    service.remove_file(settings.data_dir, pdf)
    if scan:
        service.remove_file(settings.data_dir, scan)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{bill_id}/excel")
def download_excel(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> FileResponse:
    bill = _bill(db, bill_id)
    path = settings.data_dir / bill.file_path
    if not path.is_file():  # e.g. deleted by hand: make it again from the saved bill
        _save_file(bill, _business(db), settings)
    return FileResponse(path, media_type=XLSX, filename=path.name)


@router.get("/{bill_id}/excel-preview")
def preview_excel(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    """The saved Excel file described cell by cell, for drawing it in the browser."""
    bill = _bill(db, bill_id)
    path = settings.data_dir / bill.file_path
    if not path.is_file():
        _save_file(bill, _business(db), settings)
    try:
        return sheet_preview(path)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Could not read the Excel file. Open it in Excel instead."
        ) from exc
