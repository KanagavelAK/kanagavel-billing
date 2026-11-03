"""GST by month, sales and purchase registers, and customer / supplier analysis."""

import calendar
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.bills.models import CANCELLED, Bill
from app.business.models import BusinessProfile
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.parties.models import Company, Supplier
from app.payments import service as sales_payments
from app.purchases import service as purchase_payments
from app.purchases.models import PurchaseBill, PurchaseGstEntry
from app.reports import pdf, service
from app.reports.schemas import PurchaseRow, SalesRow
from app.storage.paths import fy_start_year

router = APIRouter(prefix="/api/reports", tags=["reports"], dependencies=[Depends(current_user)])

ZERO = Decimal("0.00")


def _today(settings: Settings) -> date:
    return clock.local_today(settings.timezone)


def _period(start: date, end: date) -> None:
    if end < start:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The end date is before the start"
        )
    if (end - start).days > 366 * 10:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose at most 10 years")


# --- GST ---


class GstMonthOut(BaseModel):
    month: str  # "2026-04"
    label: str  # "Apr 2026"
    future: bool
    sales_taxable: Decimal
    sales_cgst: Decimal
    sales_sgst: Decimal
    sales_igst: Decimal
    sales_gst: Decimal
    purchase_taxable: Decimal
    purchase_cgst: Decimal
    purchase_sgst: Decimal
    purchase_igst: Decimal
    purchase_gst_only: Decimal
    purchase_gst: Decimal
    credit_brought: Decimal
    payable: Decimal
    credit_carried: Decimal


class GstYear(BaseModel):
    fy: int
    months: list[GstMonthOut]
    sales_gst: Decimal
    purchase_gst: Decimal
    payable: Decimal
    current_month: str  # today's month, for the dashboard


@router.get("/gst")
def gst(
    fy: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> GstYear:
    """GST collected on sales minus GST paid on purchases, for each month of the year."""
    today = _today(settings)
    keys = service.fy_months(fy)
    by_month = service.gst_by_month(
        list(db.scalars(select(Bill).where(Bill.bill_date < date(fy + 1, 4, 1)))),
        list(db.scalars(select(PurchaseBill).where(PurchaseBill.bill_date < date(fy + 1, 4, 1)))),
        since=keys[0],
        until=keys[-1],
        gst_only=db.scalars(
            select(PurchaseGstEntry).where(PurchaseGstEntry.entry_date < date(fy + 1, 4, 1))
        ),
    )
    now = service.month_key(today)
    months = [
        GstMonthOut(
            **{
                f: getattr(by_month[k], f)
                for f in GstMonthOut.model_fields
                if hasattr(by_month[k], f)
            },
            label=service.month_label(k),
            future=k > now,
        )
        for k in keys
    ]
    return GstYear(
        fy=fy,
        months=months,
        sales_gst=sum((m.sales_gst for m in months), ZERO),
        purchase_gst=sum((m.purchase_gst for m in months), ZERO),
        payable=sum((m.payable for m in months), ZERO),
        current_month=now,
    )


# --- Registers ---


@router.get("/sales")
def sales_register(start: date, end: date, db: Session = Depends(get_db)) -> list[SalesRow]:
    """Every sales bill dated in the period (cancelled ones marked), oldest first.

    A bill without a GST number shows the company's, if one has been added since.
    """
    _period(start, end)
    bills = db.scalars(
        select(Bill)
        .where(Bill.bill_date >= start, Bill.bill_date <= end)
        .order_by(Bill.bill_date, Bill.fy, Bill.number)
    )
    gstins = dict(db.execute(select(Company.id, Company.gstin)).all())
    return [
        SalesRow(
            id=b.id,
            number_text=b.number_text,
            bill_date=b.bill_date,
            company_id=b.company_id,
            company_name=b.company_name,
            company_gstin=b.company_gstin or gstins.get(b.company_id, ""),
            taxable=b.subtotal,
            cgst=b.cgst,
            sgst=b.sgst,
            igst=b.igst,
            total=b.total,
            balance=ZERO if b.status == CANCELLED else max(sales_payments.balance(b), ZERO),
            cancelled=b.status == CANCELLED,
        )
        for b in bills
    ]


@router.get("/purchases")
def purchase_register(start: date, end: date, db: Session = Depends(get_db)) -> list[PurchaseRow]:
    """Every purchase bill dated in the period, oldest first."""
    _period(start, end)
    bills = db.scalars(
        select(PurchaseBill)
        .where(PurchaseBill.bill_date >= start, PurchaseBill.bill_date <= end)
        .order_by(PurchaseBill.bill_date, PurchaseBill.id)
    )
    gstins = dict(db.execute(select(Supplier.id, Supplier.gstin)).all())
    rows = []
    for b in bills:
        fields = {f: getattr(b, f) for f in PurchaseRow.model_fields if hasattr(b, f)}
        fields["supplier_gstin"] = b.supplier_gstin or gstins.get(b.supplier_id, "")
        rows.append(PurchaseRow(**fields, balance=max(purchase_payments.balance(b), ZERO)))
    return rows


# --- The registers as PDFs ---


def _period_name(start: date, end: date) -> str | None:
    """The same names as the Reports page: "October 2026" or "2026-27". None for other dates."""
    last_day = calendar.monthrange(end.year, end.month)[1]
    if (start.year, start.month, start.day, end.day) == (end.year, end.month, 1, last_day):
        return f"{calendar.month_name[start.month]} {start.year}"
    if (start.month, start.day, end.month, end.day) == (4, 1, 3, 31) and end.year == start.year + 1:
        return f"{start.year}-{end.year % 100:02d}"
    return None


def _heading(
    db: Session, settings: Settings, title: str, start: date, end: date, search: str
) -> pdf.Heading:
    business = db.get(BusinessProfile, 1)
    dates = f"{start:%d/%m/%Y} to {end:%d/%m/%Y}"
    name = _period_name(start, end)
    return pdf.Heading(
        business_name=business.name if business else "",
        business_gstin=business.gstin if business else "",
        title=title,
        period=f"{name} ({dates})" if name else dates,
        printed_on=_today(settings),
        search=search.strip(),
    )


def _pdf_response(content: bytes, title: str, start: date, end: date) -> Response:
    period = _period_name(start, end) or f"{start:%d-%m-%Y} to {end:%d-%m-%Y}"
    name = f"{title} {period}.pdf"
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _matches(search: str, *values: str) -> bool:
    """The same search as the box on the Reports page."""
    term = search.strip().lower()
    return not term or any(term in value.lower() for value in values)


@router.get("/sales/pdf")
def sales_register_pdf(
    start: date,
    end: date,
    search: str = Query(default="", max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """The sales register as on the page, with the page's search applied, ready to print."""
    title = "Sales register"
    rows = [
        r
        for r in sales_register(start, end, db)
        if _matches(search, r.number_text, r.company_name, r.company_gstin)
    ]
    content = pdf.sales_register(rows, _heading(db, settings, title, start, end, search))
    return _pdf_response(content, title, start, end)


@router.get("/purchases/pdf")
def purchase_register_pdf(
    start: date,
    end: date,
    search: str = Query(default="", max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """The purchase register as on the page, and the period's GST-only entries below it."""
    title = "Purchase register"
    rows = [
        r
        for r in purchase_register(start, end, db)
        if _matches(search, r.bill_number, r.supplier_name, r.supplier_gstin)
    ]
    gst_only = db.scalars(
        select(PurchaseGstEntry)
        .where(PurchaseGstEntry.entry_date >= start, PurchaseGstEntry.entry_date <= end)
        .order_by(PurchaseGstEntry.entry_date, PurchaseGstEntry.id)
    ).all()
    content = pdf.purchase_register(
        rows, gst_only, _heading(db, settings, title, start, end, search)
    )
    return _pdf_response(content, title, start, end)


# --- Customers and suppliers ---


class MonthTotal(BaseModel):
    month: str
    label: str
    total: Decimal


class PartyRow(BaseModel):
    id: int
    name: str
    bills: int
    total: Decimal
    gst: Decimal
    share: float  # of the period's total, 0..100
    outstanding: Decimal  # all time
    avg_days_to_pay: int | None


class PartyAnalysis(BaseModel):
    total: Decimal
    bills: int
    outstanding: Decimal
    parties: list[PartyRow]
    monthly: list[MonthTotal]


class HistoryBill(BaseModel):
    id: int
    number: str
    bill_date: date
    total: Decimal
    gst: Decimal
    balance: Decimal
    days_to_pay: int | None


class PartyHistory(BaseModel):
    id: int
    name: str
    gstin: str
    state_code: str
    bills: int
    total: Decimal
    gst: Decimal
    outstanding: Decimal
    avg_days_to_pay: int | None
    monthly: list[MonthTotal]
    bill_list: list[HistoryBill]  # in the period, newest first


def _monthly(totals: dict[str, Decimal]) -> list[MonthTotal]:
    return [MonthTotal(month=k, label=service.month_label(k), total=v) for k, v in totals.items()]


def _analysis(
    rows: list[service.Row], names: dict[int, str], start: date, end: date
) -> PartyAnalysis:
    parties, monthly = service.party_analysis(rows, names, start, end)
    total = sum((p.total for p in parties), ZERO)
    return PartyAnalysis(
        total=total,
        bills=sum(p.bills for p in parties),
        outstanding=sum((p.outstanding for p in parties), ZERO),
        parties=[
            PartyRow(
                id=p.id,
                name=p.name,
                bills=p.bills,
                total=p.total,
                gst=p.gst,
                share=round(float(p.total / total * 100), 1) if total else 0.0,
                outstanding=p.outstanding,
                avg_days_to_pay=p.avg_days_to_pay,
            )
            for p in parties
        ],
        monthly=_monthly(monthly),
    )


def _history(
    party: Company | Supplier, rows: list[service.Row], start: date, end: date
) -> PartyHistory:
    mine = [r for r in rows if r.party_id == party.id]
    parties, _ = service.party_analysis(mine, {party.id: party.name}, start, end)
    totals = parties[0] if parties else service.PartyTotals(party.id, party.name)
    return PartyHistory(
        id=party.id,
        name=party.name,
        gstin=party.gstin,
        state_code=party.state_code,
        bills=totals.bills,
        total=totals.total,
        gst=totals.gst,
        outstanding=totals.outstanding,
        avg_days_to_pay=totals.avg_days_to_pay,
        monthly=_monthly(service.monthly_for(mine, party.id, start, end)),
        bill_list=[
            HistoryBill(
                id=r.bill_id,
                number=r.number,
                bill_date=r.bill_date,
                total=r.total,
                gst=r.gst,
                balance=r.balance,
                days_to_pay=r.days,
            )
            for r in sorted(mine, key=lambda r: (r.bill_date, r.bill_id), reverse=True)
            if start <= r.bill_date <= end
        ],
    )


def _sales(db: Session) -> list[service.Row]:
    return service.sales_rows(list(db.scalars(select(Bill))))


def _purchases(db: Session) -> list[service.Row]:
    return service.purchase_rows(list(db.scalars(select(PurchaseBill))))


@router.get("/customers")
def customers(start: date, end: date, db: Session = Depends(get_db)) -> PartyAnalysis:
    """Customer companies by billing in the period (biggest first)."""
    _period(start, end)
    names = {pid: name for pid, name in db.execute(select(Company.id, Company.name))}
    return _analysis(_sales(db), names, start, end)


@router.get("/suppliers")
def suppliers(start: date, end: date, db: Session = Depends(get_db)) -> PartyAnalysis:
    """Suppliers by purchases in the period (biggest first)."""
    _period(start, end)
    names = {pid: name for pid, name in db.execute(select(Supplier.id, Supplier.name))}
    return _analysis(_purchases(db), names, start, end)


@router.get("/customers/{company_id}")
def customer_history(
    company_id: int, start: date, end: date, db: Session = Depends(get_db)
) -> PartyHistory:
    _period(start, end)
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    return _history(company, _sales(db), start, end)


@router.get("/suppliers/{supplier_id}")
def supplier_history(
    supplier_id: int, start: date, end: date, db: Session = Depends(get_db)
) -> PartyHistory:
    _period(start, end)
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found")
    return _history(supplier, _purchases(db), start, end)


@router.get("/years")
def years(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> list[int]:
    """Financial years for the year pickers, newest first: the earliest bill's year up to the
    latest bill's (bills can be dated ahead, even into next year), and always this year."""
    days = [
        _today(settings),
        *(
            d
            for d in (
                db.scalar(select(func.min(Bill.bill_date))),
                db.scalar(select(func.max(Bill.bill_date))),
                db.scalar(select(func.min(PurchaseBill.bill_date))),
                db.scalar(select(func.max(PurchaseBill.bill_date))),
                db.scalar(select(func.min(PurchaseGstEntry.entry_date))),
                db.scalar(select(func.max(PurchaseGstEntry.entry_date))),
            )
            if d is not None
        ),
    ]
    return list(range(fy_start_year(max(days)), fy_start_year(min(days)) - 1, -1))
