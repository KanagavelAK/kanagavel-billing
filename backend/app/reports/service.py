"""Numbers behind the GST page and the reports: monthly GST, registers and party analysis.

All amounts come from the saved bills; cancelled sales bills are left out of every total.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.bills.models import CANCELLED, Bill
from app.payments import service as sales_payments
from app.purchases import service as purchase_payments
from app.purchases.models import PurchaseBill, PurchaseGstEntry

ZERO = Decimal("0.00")
MONTH_NAMES = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def month_key(day: date) -> str:
    return f"{day.year}-{day.month:02d}"


def month_label(key: str) -> str:
    year, month = key.split("-")
    return f"{MONTH_NAMES[int(month) - 1]} {year}"


def months_between(start: date, end: date) -> list[str]:
    """Every month from start to end, e.g. ["2026-04", "2026-05", ...]."""
    keys = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        keys.append(f"{year}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return keys


def fy_months(fy: int) -> list[str]:
    return months_between(date(fy, 4, 1), date(fy + 1, 3, 1))


# --- GST ---


@dataclass
class GstMonth:
    month: str
    sales_taxable: Decimal = ZERO
    sales_cgst: Decimal = ZERO
    sales_sgst: Decimal = ZERO
    sales_igst: Decimal = ZERO
    purchase_taxable: Decimal = ZERO
    purchase_cgst: Decimal = ZERO
    purchase_sgst: Decimal = ZERO
    purchase_igst: Decimal = ZERO
    purchase_gst_only: Decimal = ZERO  # GST-only entries (not split into CGST, SGST, IGST)
    credit_brought: Decimal = ZERO  # input credit left over from earlier months
    payable: Decimal = ZERO
    credit_carried: Decimal = ZERO  # left over for next month

    @property
    def sales_gst(self) -> Decimal:
        return self.sales_cgst + self.sales_sgst + self.sales_igst

    @property
    def purchase_gst(self) -> Decimal:
        return self.purchase_cgst + self.purchase_sgst + self.purchase_igst + self.purchase_gst_only


def gst_by_month(
    bills: list[Bill],
    purchases: list[PurchaseBill],
    since: str,
    until: str,
    gst_only: Iterable[PurchaseGstEntry] = (),
) -> dict[str, GstMonth]:
    """GST collected minus GST paid, for every month from ``since`` to ``until``.

    Earlier bills only count through the credit they leave over.

    Input credit that is more than a month's GST is carried to the next month. This works on
    the total GST (not CGST/SGST/IGST separately), so it is a close guide, not the return.
    """
    months: dict[str, GstMonth] = {}

    def get(day: date) -> GstMonth:
        key = month_key(day)
        return months.setdefault(key, GstMonth(key))

    for bill in bills:
        if bill.status == CANCELLED:
            continue
        m = get(bill.bill_date)
        m.sales_taxable += bill.subtotal
        m.sales_cgst += bill.cgst
        m.sales_sgst += bill.sgst
        m.sales_igst += bill.igst
    for bill in purchases:
        m = get(bill.bill_date)
        m.purchase_taxable += bill.taxable
        m.purchase_cgst += bill.cgst
        m.purchase_sgst += bill.sgst
        m.purchase_igst += bill.igst
    for entry in gst_only:
        get(entry.entry_date).purchase_gst_only += entry.amount

    first = min(months, default=since)
    credit = ZERO
    out = {}
    for key in months_between(
        date.fromisoformat(f"{min(first, since)}-01"), date.fromisoformat(f"{until}-01")
    ):
        m = months.get(key, GstMonth(key))
        m.credit_brought = credit
        left = m.sales_gst - m.purchase_gst - credit
        m.payable = max(left, ZERO)
        credit = max(-left, ZERO)
        m.credit_carried = credit
        out[key] = m
    return out


# --- Party analysis (customers and suppliers) ---


@dataclass
class PartyTotals:
    id: int
    name: str
    bills: int = 0
    total: Decimal = ZERO  # billed (or bought) in the period
    gst: Decimal = ZERO
    outstanding: Decimal = ZERO  # still to collect (or pay), all time
    paid_days: list[int] = field(default_factory=list)

    @property
    def avg_days_to_pay(self) -> int | None:
        return round(sum(self.paid_days) / len(self.paid_days)) if self.paid_days else None


def days_to_pay(bill_date: date, payments: list, total: Decimal) -> int | None:
    """Days from the bill date to the payment that cleared it (None while not fully paid)."""
    paid = ZERO
    for payment in sorted(payments, key=lambda p: p.paid_on):
        paid += payment.amount
        if paid >= total:
            return max((payment.paid_on - bill_date).days, 0)
    return None


@dataclass
class Row:
    """One sales or purchase bill, normalised for the analysis."""

    bill_id: int
    number: str
    party_id: int
    party_name: str
    bill_date: date
    total: Decimal
    gst: Decimal
    balance: Decimal
    days: int | None


def sales_rows(bills: list[Bill]) -> list[Row]:
    return [
        Row(
            b.id,
            b.number_text,
            b.company_id,
            b.company_name,
            b.bill_date,
            b.total,
            b.cgst + b.sgst + b.igst,
            max(sales_payments.balance(b), ZERO),
            days_to_pay(b.bill_date, b.payments, b.total),
        )
        for b in bills
        if b.status != CANCELLED
    ]


def purchase_rows(bills: list[PurchaseBill]) -> list[Row]:
    return [
        Row(
            b.id,
            b.bill_number,
            b.supplier_id,
            b.supplier_name,
            b.bill_date,
            b.total,
            purchase_payments.gst(b),
            max(purchase_payments.balance(b), ZERO),
            days_to_pay(b.bill_date, b.payments, b.total),
        )
        for b in bills
    ]


def party_analysis(
    rows: list[Row], names: dict[int, str], start: date, end: date
) -> tuple[list[PartyTotals], dict[str, Decimal]]:
    """Per party: bills and total in the period, outstanding (all time), average days to pay.

    Returns the parties (biggest total first) and the monthly totals of the period.
    """
    parties = {pid: PartyTotals(pid, name) for pid, name in names.items()}
    monthly: dict[str, Decimal] = {key: ZERO for key in months_between(start, end)}
    for row in rows:
        party = parties.setdefault(row.party_id, PartyTotals(row.party_id, row.party_name))
        party.outstanding += row.balance
        if start <= row.bill_date <= end:
            party.bills += 1
            party.total += row.total
            party.gst += row.gst
            monthly[month_key(row.bill_date)] += row.total
            if row.days is not None:
                party.paid_days.append(row.days)
    ranked = sorted(
        (p for p in parties.values() if p.bills or p.outstanding),
        key=lambda p: (p.total, p.outstanding),
        reverse=True,
    )
    return ranked, monthly


def monthly_for(rows: list[Row], party_id: int, start: date, end: date) -> dict[str, Decimal]:
    totals = defaultdict(lambda: ZERO)
    for row in rows:
        if row.party_id == party_id and start <= row.bill_date <= end:
            totals[month_key(row.bill_date)] += row.total
    return {key: totals[key] for key in months_between(start, end)}
