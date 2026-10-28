from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.bills.models import CANCELLED, Bill
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.payments import service
from app.payments.models import MODES, Payment

router = APIRouter(prefix="/api", tags=["payments"], dependencies=[Depends(current_user)])

Mode = Literal["Bank transfer", "UPI", "Cheque", "Cash", "Other"]
assert set(Mode.__args__) == set(MODES)


class PaymentIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    paid_on: date
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    mode: Mode = "Bank transfer"
    reference: str = Field(default="", max_length=100)
    notes: str = Field(default="", max_length=300)


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bill_id: int
    paid_on: date
    amount: Decimal
    mode: str
    reference: str
    notes: str


class ReceivedPayment(PaymentOut):
    bill_number_text: str
    fy: int
    company_name: str


class OpenBill(BaseModel):
    """A bill that still has money to collect."""

    id: int
    fy: int
    number_text: str
    bill_date: date
    company_id: int
    company_name: str
    total: Decimal
    paid: Decimal
    balance: Decimal
    due_date: date
    due_now: bool
    overdue_days: int


class PaymentSummary(BaseModel):
    unpaid_count: int
    unpaid_total: Decimal
    due_count: int
    due_total: Decimal
    due_bills: list[OpenBill]


def _open_bills(db: Session, today: date) -> list[OpenBill]:
    bills = db.scalars(
        select(Bill).where(Bill.status != CANCELLED).order_by(Bill.bill_date, Bill.id)
    )
    result = []
    for bill in bills:
        fields = service.payment_fields(bill, today)
        if fields["payment_status"] == service.PAID:
            continue
        result.append(
            OpenBill(
                id=bill.id,
                fy=bill.fy,
                number_text=bill.number_text,
                bill_date=bill.bill_date,
                company_id=bill.company_id,
                company_name=bill.company_name,
                total=bill.total,
                paid=fields["paid"],
                balance=fields["balance"],
                due_date=fields["due_date"],
                due_now=fields["due_now"],
                overdue_days=fields["overdue_days"],
            )
        )
    return result


@router.get("/payments/outstanding")
def outstanding(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> list[OpenBill]:
    """Every bill with money still to collect, oldest first."""
    return _open_bills(db, clock.local_today(settings.timezone))


@router.get("/payments/summary")
def summary(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> PaymentSummary:
    """For the dashboard and the reminder: unpaid bills, and those due (15th passed)."""
    open_bills = _open_bills(db, clock.local_today(settings.timezone))
    due = [b for b in open_bills if b.due_now]
    return PaymentSummary(
        unpaid_count=len(open_bills),
        unpaid_total=sum((b.balance for b in open_bills), Decimal("0.00")),
        due_count=len(due),
        due_total=sum((b.balance for b in due), Decimal("0.00")),
        due_bills=due,
    )


@router.get("/payments")
def received(limit: int = 100, db: Session = Depends(get_db)) -> list[ReceivedPayment]:
    """Most recent payments first."""
    rows = db.execute(
        select(Payment, Bill)
        .join(Bill, Payment.bill_id == Bill.id)
        .order_by(Payment.paid_on.desc(), Payment.id.desc())
        .limit(min(limit, 500))
    )
    return [
        ReceivedPayment.model_validate(
            {
                **PaymentOut.model_validate(p).model_dump(),
                "bill_number_text": b.number_text,
                "fy": b.fy,
                "company_name": b.company_name,
            }
        )
        for p, b in rows
    ]


@router.post("/bills/{bill_id}/payments", status_code=status.HTTP_201_CREATED)
def record_payment(
    bill_id: int,
    body: PaymentIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PaymentOut:
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bill not found")
    if bill.status == CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bill is cancelled")
    if body.paid_on > clock.local_today(settings.timezone):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The payment date can't be in the future"
        )
    left = service.balance(bill)
    if body.amount > left:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"That is more than the amount still to be paid on this bill (₹{left:,.2f})",
        )
    payment = Payment(bill_id=bill.id, created_at=clock.utcnow(), **body.model_dump())
    db.add(payment)
    db.flush()
    audit.record(
        db,
        "payment.recorded",
        entity_type="bill",
        entity_id=str(bill.id),
        amount=str(body.amount),
        paid_on=body.paid_on.isoformat(),
        mode=body.mode,
    )
    db.commit()
    return PaymentOut.model_validate(payment)


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment(payment_id: int, db: Session = Depends(get_db)) -> Response:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found")
    audit.record(
        db,
        "payment.deleted",
        entity_type="bill",
        entity_id=str(payment.bill_id),
        amount=str(payment.amount),
        paid_on=payment.paid_on.isoformat(),
    )
    db.delete(payment)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
