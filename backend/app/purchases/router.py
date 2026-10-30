"""Purchase bills: supplier bills with GST, their scanned copy, and payments to suppliers."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.bills import service as files
from app.business.models import BusinessProfile
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.parties.models import Supplier
from app.payments.router import PaymentIn
from app.purchases import service
from app.purchases.models import PurchaseBill, PurchasePayment
from app.purchases.schemas import (
    OwedSummary,
    PurchaseIn,
    PurchaseOut,
    PurchasePaymentOut,
    PurchaseSummary,
    SupplierOwed,
)
from app.storage.paths import fy_start_year
from app.storage.scans import extension, media_type, read_scan

router = APIRouter(
    prefix="/api/purchases", tags=["purchases"], dependencies=[Depends(current_user)]
)


def _today(settings: Settings) -> date:
    return clock.local_today(settings.timezone)


def _bill(db: Session, bill_id: int) -> PurchaseBill:
    bill = db.get(PurchaseBill, bill_id)
    if bill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Purchase bill not found")
    return bill


def _supplier(db: Session, supplier_id: int) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a supplier")
    return supplier


def _summary_fields(bill: PurchaseBill, today: date) -> dict:
    return {
        **{f: getattr(bill, f) for f in PurchaseSummary.model_fields if hasattr(bill, f)},
        "has_scan": bool(bill.scan_path),
        **service.payment_fields(bill, today),
    }


def _out(db: Session, bill: PurchaseBill, settings: Settings) -> PurchaseOut:
    supplier = db.get(Supplier, bill.supplier_id)
    business = db.get(BusinessProfile, 1)
    state = supplier.state_code if supplier else bill.supplier_gstin[:2]
    return PurchaseOut.model_validate(
        {
            **{f: getattr(bill, f) for f in PurchaseOut.model_fields if hasattr(bill, f)},
            **_summary_fields(bill, _today(settings)),
            "supplier_state_code": state,
            "intra_state": business is not None and business.gstin[:2] == state,
            "payments": bill.payments,
            "scan_name": bill.scan_path.rsplit("/", 1)[-1],
            "scan_location": files.display_path(
                bill.scan_path, settings.data_dir, settings.host_data_dir
            )
            if bill.scan_path
            else "",
        }
    )


def _apply(db: Session, bill: PurchaseBill, body: PurchaseIn, today: date) -> None:
    if body.bill_date > today:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The bill date can't be in the future"
        )
    supplier = _supplier(db, body.supplier_id)
    fy = fy_start_year(body.bill_date)
    clash = db.scalar(
        select(PurchaseBill.id).where(
            PurchaseBill.supplier_id == supplier.id,
            PurchaseBill.fy == fy,
            PurchaseBill.bill_number == body.bill_number,
            PurchaseBill.id != (bill.id or 0),
        )
    )
    if clash:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Bill {body.bill_number} from {supplier.name} is already saved for this year",
        )
    bill.fy = fy
    bill.supplier_id = supplier.id
    bill.supplier_name = supplier.name
    bill.supplier_gstin = supplier.gstin
    for field in (
        "bill_number",
        "bill_date",
        "due_date",
        "description",
        "taxable",
        "gst_rate",
        "cgst",
        "sgst",
        "igst",
        "other_charges",
        "notes",
    ):
        setattr(bill, field, getattr(body, field))
    bill.total = service.total(bill)
    paid = service.paid_amount(bill)
    if bill.total < paid:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"The total can't be less than what is already paid (₹{paid:,.2f})",
        )


def _snapshot(bill: PurchaseBill) -> dict:
    return {
        "supplier": bill.supplier_name,
        "bill_number": bill.bill_number,
        "date": bill.bill_date.isoformat(),
        "taxable": str(bill.taxable),
        "gst": str(service.gst(bill)),
        "total": str(bill.total),
    }


@router.get("/years")
def list_years(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[int]:
    """Financial years that have purchase bills, plus the current one (newest first)."""
    years = set(db.scalars(select(PurchaseBill.fy).distinct()))
    years.add(fy_start_year(_today(settings)))
    return sorted(years, reverse=True)


@router.get("/owed")
def owed(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> OwedSummary:
    """Every supplier we still owe money to, biggest first."""
    today = _today(settings)
    per_supplier: dict[int, SupplierOwed] = {}
    count = overdue = 0
    for bill in db.scalars(select(PurchaseBill).order_by(PurchaseBill.bill_date)):
        fields = service.payment_fields(bill, today)
        if fields["payment_status"] == service.PAID:
            continue
        count += 1
        late = fields["overdue_days"] > 0
        overdue += late
        row = per_supplier.setdefault(
            bill.supplier_id,
            SupplierOwed(
                supplier_id=bill.supplier_id,
                supplier_name=bill.supplier_name,
                bills=0,
                balance=Decimal("0.00"),
                overdue=False,
            ),
        )
        row.bills += 1
        row.balance += fields["balance"]
        row.overdue = row.overdue or late
    suppliers = sorted(per_supplier.values(), key=lambda s: s.balance, reverse=True)
    return OwedSummary(
        bill_count=count,
        total=sum((s.balance for s in suppliers), Decimal("0.00")),
        overdue_count=overdue,
        suppliers=suppliers,
    )


@router.get("")
def list_purchases(
    fy: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[PurchaseSummary]:
    today = _today(settings)
    bills = db.scalars(
        select(PurchaseBill)
        .where(PurchaseBill.fy == fy)
        .order_by(PurchaseBill.bill_date.desc(), PurchaseBill.id.desc())
    )
    return [PurchaseSummary.model_validate(_summary_fields(b, today)) for b in bills]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_purchase(
    body: PurchaseIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> PurchaseOut:
    now = clock.utcnow()
    bill = PurchaseBill(scan_path="", created_at=now, updated_at=now)
    _apply(db, bill, body, _today(settings))
    db.add(bill)
    db.flush()
    audit.record(
        db, "purchase.created", entity_type="purchase", entity_id=str(bill.id), **_snapshot(bill)
    )
    db.commit()
    db.refresh(bill)  # amounts as stored (2 decimals)
    return _out(db, bill, settings)


@router.get("/{bill_id}")
def get_purchase(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> PurchaseOut:
    return _out(db, _bill(db, bill_id), settings)


@router.put("/{bill_id}")
def update_purchase(
    bill_id: int,
    body: PurchaseIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PurchaseOut:
    bill = _bill(db, bill_id)
    before = _snapshot(bill)
    _apply(db, bill, body, _today(settings))
    bill.updated_at = clock.utcnow()
    if bill.scan_path:  # keep the scan named after the (maybe changed) supplier, number, year
        new_scan = service.scan_path(bill, extension(bill.scan_path))
        try:
            files.move_file(settings.data_dir, bill.scan_path, new_scan)
        except files.BillFileError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
        bill.scan_path = new_scan
    audit.record(
        db, "purchase.updated", entity_type="purchase", entity_id=str(bill.id), before=before
    )
    db.commit()
    db.refresh(bill)
    return _out(db, bill, settings)


@router.delete("/{bill_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_purchase(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Response:
    bill = _bill(db, bill_id)
    audit.record(
        db, "purchase.deleted", entity_type="purchase", entity_id=str(bill.id), **_snapshot(bill)
    )
    scan = bill.scan_path
    db.delete(bill)  # its payments go with it
    db.commit()
    if scan:
        files.remove_file(settings.data_dir, scan)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{bill_id}/scan")
async def upload_scan(
    bill_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    bill = _bill(db, bill_id)
    data, ext = await read_scan(file)
    new_path = service.scan_path(bill, ext)
    try:
        files.write_file(settings.data_dir, new_path, data)
    except files.BillFileError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    if bill.scan_path and bill.scan_path != new_path:
        files.remove_file(settings.data_dir, bill.scan_path)  # e.g. PDF replaced by JPG
    bill.scan_path = new_path
    bill.scan_uploaded_at = clock.utcnow()
    audit.record(db, "purchase.scan_uploaded", entity_type="purchase", entity_id=str(bill.id))
    db.commit()
    return {"scan_path": new_path}


@router.get("/{bill_id}/scan")
def view_scan(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> FileResponse:
    bill = _bill(db, bill_id)
    path = settings.data_dir / bill.scan_path if bill.scan_path else None
    if path is None or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No scanned copy uploaded for this bill")
    return FileResponse(
        path,
        media_type=media_type(path.name),
        filename=path.name,
        content_disposition_type="inline",
    )


@router.delete("/{bill_id}/scan", status_code=status.HTTP_204_NO_CONTENT)
def remove_scan(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Response:
    bill = _bill(db, bill_id)
    if bill.scan_path:
        files.remove_file(settings.data_dir, bill.scan_path)
        bill.scan_path = ""
        bill.scan_uploaded_at = None
        audit.record(db, "purchase.scan_removed", entity_type="purchase", entity_id=str(bill.id))
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{bill_id}/payments", status_code=status.HTTP_201_CREATED)
def record_payment(
    bill_id: int,
    body: PaymentIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PurchasePaymentOut:
    bill = _bill(db, bill_id)
    if body.paid_on > _today(settings):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The payment date can't be in the future"
        )
    left = service.balance(bill)
    if body.amount > left:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"That is more than the amount still owed on this bill (₹{left:,.2f})",
        )
    payment = PurchasePayment(
        purchase_bill_id=bill.id, created_at=clock.utcnow(), **body.model_dump()
    )
    db.add(payment)
    db.flush()
    audit.record(
        db,
        "purchase.payment_recorded",
        entity_type="purchase",
        entity_id=str(bill.id),
        amount=str(body.amount),
        paid_on=body.paid_on.isoformat(),
        mode=body.mode,
    )
    db.commit()
    return PurchasePaymentOut.model_validate(payment)


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment(payment_id: int, db: Session = Depends(get_db)) -> Response:
    payment = db.get(PurchasePayment, payment_id)
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found")
    audit.record(
        db,
        "purchase.payment_deleted",
        entity_type="purchase",
        entity_id=str(payment.purchase_bill_id),
        amount=str(payment.amount),
        paid_on=payment.paid_on.isoformat(),
    )
    db.delete(payment)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
