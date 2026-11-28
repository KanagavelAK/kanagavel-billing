"""Import old sales bills: pick a year folder of .xlsx bills, review them, then import.

Both steps receive the same files. /preview only reads them; /commit reads them again and
saves the ticked ones: companies are created when new (matched by GSTIN, then by name), the
original Excel file is copied into the data folder, and the next bill number moves past the
imported ones.
"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.billing.gst import compute_gst
from app.bills import service
from app.bills.models import ISSUED, Bill, BillNumberSeries
from app.bills.schemas import MAX_DESCRIPTION, BillIn, BillItemIn
from app.business.models import BusinessProfile
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.text import name_key
from app.excel.repair import repair_bill
from app.importer.parser import NotABill, ParsedBill, parse_workbook
from app.parties.models import Company
from app.payments.models import Payment
from app.storage.paths import fy_start_year

router = APIRouter(prefix="/api/import", tags=["import"], dependencies=[Depends(current_user)])

MAX_FILES = 1000
MAX_FILE_BYTES = 5 * 1024 * 1024
PAID_NOTE = "Old bill, marked paid when imported"

READY = "ready"  # can be imported
CHECK = "check"  # can be imported, but the totals differ from the file (unticked)
EXISTS = "exists"  # this bill number is already in the app
ERROR = "error"  # can't be imported


class PreviewRow(BaseModel):
    file_name: str
    status: str
    message: str
    warnings: list[str]
    fy: int | None = None
    number_text: str = ""
    bill_date: date | None = None
    company_name: str = ""
    company_gstin: str = ""
    company_is_new: bool = False
    items: int = 0
    tax_type: str = ""  # "CGST+SGST", "IGST" or ""
    gst_rate: Decimal | None = None
    total: Decimal | None = None
    file_total: Decimal | None = None


class Choice(BaseModel):
    file_name: str
    paid: bool = True


class ImportResult(BaseModel):
    imported: int
    marked_paid: int
    companies_created: list[str]
    skipped: list[str]  # "file name: reason"


@dataclass
class _Planned:
    """One uploaded file after reading and checking it."""

    row: PreviewRow
    parsed: ParsedBill | None = None
    body: BillIn | None = None
    content: bytes = b""
    company_key: str = ""  # GSTIN, or "name:<name key>" when there is none


def _rupees(value: Decimal) -> str:
    return f"Rs. {value:,.2f}"


def _items(parsed: ParsedBill) -> tuple[list[BillItemIn], list[str]]:
    items, warnings = [], []
    for item in parsed.items:
        description = item.description
        if len(description) > MAX_DESCRIPTION:
            description = description[:MAX_DESCRIPTION].rstrip()
            warnings.append(f"A long item description was shortened to {MAX_DESCRIPTION} letters")
        items.append(
            BillItemIn(
                description=description,
                hsn_sac=item.hsn_sac,
                qty=item.qty,
                unit=item.unit,
                rate=item.rate if item.qty is not None else None,
                amount=item.amount,
            )
        )
    return items, warnings


def _company_key(parsed: ParsedBill) -> str:
    return parsed.gstin or f"name:{name_key(parsed.company_name)}"


def _existing_company(db: Session, parsed: ParsedBill) -> Company | None:
    if parsed.gstin:
        found = db.scalar(select(Company).where(Company.gstin == parsed.gstin).limit(1))
        if found:
            return found
    return db.scalar(select(Company).where(Company.name_key == name_key(parsed.company_name)))


def _plan(db: Session, business: BusinessProfile, files: list[tuple[str, bytes]]) -> list[_Planned]:
    planned: list[_Planned] = []
    seen: dict[tuple[int, int], str] = {}
    for file_name, content in files:
        row = PreviewRow(file_name=file_name, status=ERROR, message="", warnings=[])
        plan = _Planned(row=row, content=content)
        planned.append(plan)
        if not file_name.lower().endswith(".xlsx"):
            row.message = (
                "Not an .xlsx file (open old .xls files in Excel and Save As .xlsx)"
                if file_name.lower().endswith(".xls")
                else "Not an Excel bill"
            )
            continue
        if len(content) > MAX_FILE_BYTES:
            row.message = "File is too big to be a bill"
            continue
        try:
            parsed = parse_workbook(content, file_name)
        except NotABill as exc:
            row.message = str(exc)
            continue
        fy = fy_start_year(parsed.bill_date)
        row.fy = fy
        row.number_text = f"{parsed.number:03d}"
        row.bill_date = parsed.bill_date
        row.company_name = parsed.company_name
        row.company_gstin = parsed.gstin
        row.items = len(parsed.items)
        row.gst_rate = parsed.gst_rate
        row.tax_type = {True: "CGST+SGST", False: "IGST", None: ""}[parsed.intra_state]
        row.file_total = parsed.file_total
        row.warnings = list(parsed.warnings)
        plan.parsed = parsed
        plan.company_key = _company_key(parsed)

        if (fy, parsed.number) in seen:
            row.message = f"Same bill number as {seen[(fy, parsed.number)]}"
            continue
        seen[(fy, parsed.number)] = file_name
        existing = db.scalar(select(Bill).where(Bill.fy == fy, Bill.number == parsed.number))
        if existing:
            row.status = EXISTS
            row.message = (
                f"Bill {row.number_text} of {fy}-{(fy + 1) % 100:02d} is already in the app"
            )
            continue
        if not parsed.gstin and parsed.intra_state is False:
            row.message = "No GSTIN, so the company's state is unknown (IGST bill)"
            continue
        try:
            items, warnings = _items(parsed)
            plan.body = BillIn(
                company_id=0, bill_date=parsed.bill_date, gst_rate=parsed.gst_rate, items=items
            )
        except ValidationError as exc:
            row.message = "; ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())
            continue
        row.warnings += warnings
        row.company_is_new = _existing_company(db, parsed) is None

        intra = (
            parsed.intra_state
            if parsed.intra_state is not None
            else (not parsed.gstin or parsed.gstin[:2] == business.gstin[:2])
        )
        gst = compute_gst(
            (service.line_amount(item) for item in items), intra_state=intra, rate=parsed.gst_rate
        )
        row.total = gst.total
        if parsed.file_total is not None and parsed.file_total != gst.total:
            row.status = CHECK
            row.message = (
                f"The file says {_rupees(parsed.file_total)} but the items add up to "
                f"{_rupees(gst.total)} with GST. Open the file to check before importing."
            )
        else:
            row.status = READY
            row.message = "Ready"
    return planned


async def _read(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    if not files:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose the folder of old bills")
    if len(files) > MAX_FILES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Choose at most {MAX_FILES} files at a time"
        )
    result = []
    for upload in files:
        # Folder uploads send "2025/014 ABC 014.xlsx"; keep the file name only.
        name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        if name.startswith("~$"):
            continue  # Excel's lock file for an open workbook
        result.append((name, await upload.read(MAX_FILE_BYTES + 1)))
    result.sort(key=lambda f: f[0].lower())
    return result


def _business(db: Session) -> BusinessProfile:
    business = db.get(BusinessProfile, 1)
    if business is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish the business details first")
    return business


@router.post("/preview")
async def preview(files: list[UploadFile], db: Session = Depends(get_db)) -> list[PreviewRow]:
    planned = _plan(db, _business(db), await _read(files))
    return [p.row for p in planned]


def party_text(parsed: ParsedBill) -> tuple[str, str, str, str]:
    """Name and 3 address lines exactly as printed on the old bill (cut to the field sizes)."""
    lines = [*parsed.address_lines, "", "", ""][:3]
    return parsed.company_name[:120], lines[0][:80], lines[1][:80], lines[2][:80]


def copy_party_text(bill: Bill, parsed: ParsedBill) -> None:
    """The bill shows the receiver as printed on it, even if the company was matched by GSTIN."""
    (
        bill.company_name,
        bill.company_address1,
        bill.company_address2,
        bill.company_address3,
    ) = party_text(parsed)


def _new_company(parsed: ParsedBill, business: BusinessProfile) -> Company:
    name, address1, address2, address3 = party_text(parsed)
    now = clock.utcnow()
    return Company(
        name=name,
        name_key=name_key(name),
        address1=address1,
        address2=address2,
        address3=address3,
        state_code=parsed.gstin[:2] if parsed.gstin else business.gstin[:2],
        gstin=parsed.gstin,
        contact_name="",
        email="",
        phone="",
        notes="Created when importing old bills.",
        created_at=now,
        updated_at=now,
    )


def _move_numbering_past(db: Session, fy: int) -> None:
    """The next new bill of ``fy`` gets a number after every imported one."""
    last = db.scalar(select(Bill.number).where(Bill.fy == fy).order_by(Bill.number.desc()))
    series = db.get(BillNumberSeries, fy)
    if series is None:
        db.add(BillNumberSeries(fy=fy, next_number=last + 1))
    elif series.next_number <= last:
        series.next_number = last + 1


@router.post("/commit")
async def commit(
    files: list[UploadFile],
    choices: str = Form(),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ImportResult:
    try:
        chosen = {
            c.file_name: c for c in TypeAdapter(list[Choice]).validate_python(json.loads(choices))
        }
    except (ValueError, ValidationError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bad selection") from None
    business = _business(db)
    planned = _plan(db, business, await _read(files))

    companies: dict[str, Company] = {}
    created: list[str] = []
    skipped: list[str] = []
    imported: list[Bill] = []
    paid = 0
    for plan in planned:
        row = plan.row
        if row.file_name not in chosen:
            continue
        if row.status not in (READY, CHECK) or plan.parsed is None or plan.body is None:
            skipped.append(f"{row.file_name}: {row.message}")
            continue
        parsed = plan.parsed
        company = companies.get(plan.company_key) or _existing_company(db, parsed)
        if company is None:
            company = _new_company(parsed, business)
            db.add(company)
            db.flush()
            created.append(company.name)
        companies[plan.company_key] = company

        now = clock.utcnow()
        bill = Bill(
            fy=row.fy,
            number=parsed.number,
            status=ISSUED,
            created_at=now,
            updated_at=now,
        )
        service.apply_bill(bill, plan.body, company, business, intra_state=parsed.intra_state)
        copy_party_text(bill, parsed)
        bill.file_path = service.company_path(bill, company)
        db.add(bill)
        db.flush()
        if chosen[row.file_name].paid:
            db.add(
                Payment(
                    bill_id=bill.id,
                    paid_on=bill.bill_date,
                    amount=bill.total,
                    mode="Other",
                    reference="",
                    notes=PAID_NOTE,
                    created_at=now,
                )
            )
            paid += 1
        imported.append(bill)
        plan.row.status = "imported"

    for fy in {bill.fy for bill in imported}:
        _move_numbering_past(db, fy)

    # Keep the original Excel files as they were typed, minus the stray address line. Bills from
    # the last 6 months also get the spacing fixes; older ones are only looked at.
    since = service.lines_allowed_from(clock.local_today(settings.timezone))

    def recent(plan: _Planned) -> bool:
        return plan.parsed is not None and plan.parsed.bill_date >= since

    contents = {
        p.row.file_name: repair_bill(p.content, tidy=recent(p)) or p.content for p in planned
    }
    written: list[str] = []
    try:
        for plan, bill in zip(
            (p for p in planned if p.row.status == "imported"), imported, strict=True
        ):
            service.write_bill_file(settings.data_dir, bill.file_path, contents[plan.row.file_name])
            written.append(bill.file_path)
    except service.BillFileError as exc:
        db.rollback()
        for path in written:
            service.remove_bill_file(settings.data_dir, path)
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None

    audit.record(
        db,
        "bills.imported",
        count=len(imported),
        marked_paid=paid,
        companies_created=len(created),
    )
    db.commit()
    return ImportResult(
        imported=len(imported), marked_paid=paid, companies_created=created, skipped=skipped
    )
