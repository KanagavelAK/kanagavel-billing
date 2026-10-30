"""Purchase bill amounts, what is still owed, and where the scanned copy is kept."""

from datetime import date
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Any

from app.purchases.models import PurchaseBill
from app.storage.paths import PURCHASE_BILLS, safe_name

PAID = "paid"
PART_PAID = "part_paid"
UNPAID = "unpaid"


def total(bill: PurchaseBill) -> Decimal:
    return bill.taxable + bill.cgst + bill.sgst + bill.igst + bill.other_charges


def gst(bill: PurchaseBill) -> Decimal:
    """GST paid on this bill (the input credit)."""
    return bill.cgst + bill.sgst + bill.igst


def paid_amount(bill: PurchaseBill) -> Decimal:
    return sum((p.amount for p in bill.payments), Decimal("0.00"))


def balance(bill: PurchaseBill) -> Decimal:
    return bill.total - paid_amount(bill)


def payment_fields(bill: PurchaseBill, today: date) -> dict[str, Any]:
    """Fields added to every purchase bill in the API."""
    paid = paid_amount(bill)
    left = bill.total - paid
    if left <= 0:
        state = PAID
    elif paid > 0:
        state = PART_PAID
    else:
        state = UNPAID
    late = state != PAID and bill.due_date is not None and today > bill.due_date
    return {
        "paid": paid,
        "balance": max(left, Decimal("0.00")),
        "payment_status": state,
        "overdue_days": (today - bill.due_date).days if late else 0,
    }


def scan_path(bill: PurchaseBill, extension: str) -> str:
    """e.g. "2025/Purchase Bills/Steel Mart/INV-045-Steel Mart.pdf"."""
    supplier = safe_name(bill.supplier_name)
    name = f"{safe_name(bill.bill_number)}-{supplier}{extension}"
    return str(PurePosixPath(str(bill.fy), PURCHASE_BILLS, supplier, name))
