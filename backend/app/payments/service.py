"""Payment status of bills: paid amount, balance, due date and overdue.

A bill is due on the 15th of the month after its bill date (March bill -> 15 April).
On that 15th it shows up in the payment reminder; after it, it is overdue.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from app.bills.models import CANCELLED, Bill

DUE_DAY = 15

PAID = "paid"
PART_PAID = "part_paid"
UNPAID = "unpaid"


def due_date(bill_date: date) -> date:
    year, month = (
        (bill_date.year + 1, 1) if bill_date.month == 12 else (bill_date.year, bill_date.month + 1)
    )
    return date(year, month, DUE_DAY)


def paid_amount(bill: Bill) -> Decimal:
    return sum((p.amount for p in bill.payments), Decimal("0.00"))


def balance(bill: Bill) -> Decimal:
    return bill.total - paid_amount(bill)


def payment_fields(bill: Bill, today: date) -> dict[str, Any]:
    """Fields added to every bill in the API."""
    paid = paid_amount(bill)
    left = bill.total - paid
    due = due_date(bill.bill_date)
    if left <= 0:
        state = PAID
    elif paid > 0:
        state = PART_PAID
    else:
        state = UNPAID
    open_ = bill.status != CANCELLED and state != PAID
    return {
        "paid": paid,
        "balance": max(left, Decimal("0.00")),
        "due_date": due,
        "payment_status": state,
        "due_now": open_ and today >= due,
        "overdue_days": (today - due).days if open_ and today > due else 0,
    }
