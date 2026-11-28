"""Saving sales bills: totals, bill numbers and the Excel file in the year/company folder."""

import calendar
import logging
import os
import shutil
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path, PurePosixPath

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.billing.amount_words import amount_in_words
from app.billing.gst import GstBreakdown, compute_gst
from app.billing.states import state_name
from app.bills.models import Bill, BillItem, BillNumberSeries
from app.bills.schemas import LINES_MONTHS, BillIn, BillItemIn
from app.business.models import BusinessProfile
from app.excel import document as doc
from app.excel.renderer import render_invoice
from app.parties.models import Company
from app.storage.paths import (
    ALL_BILLS,
    BILLS,
    PDF_BILLS,
    SIGNATURE_FILE,
    SIGNED_COPIES,
    bill_filename,
    safe_name,
)

log = logging.getLogger(__name__)

_PAISE = Decimal("0.01")


class BillFileError(Exception):
    """The Excel file could not be written (e.g. it is open in Excel)."""


def line_amount(item: BillItemIn) -> Decimal:
    """Quantity x rate when both are given, otherwise the amount typed in."""
    if item.qty is not None and item.rate is not None:
        return (item.qty * item.rate).quantize(_PAISE, rounding=ROUND_HALF_UP)
    assert item.amount is not None  # guaranteed by BillItemIn
    return item.amount.quantize(_PAISE, rounding=ROUND_HALF_UP)


def _gst(bill: Bill) -> GstBreakdown:
    return compute_gst(
        (item.amount for item in bill.items), intra_state=bill.intra_state, rate=bill.gst_rate
    )


def apply_bill(
    bill: Bill,
    body: BillIn,
    company: Company,
    business: BusinessProfile,
    intra_state: bool | None = None,
) -> None:
    """Copy the form, the company details and the calculated totals onto ``bill``.

    CGST+SGST or IGST follows the two states, unless ``intra_state`` says otherwise
    (imported old bills keep the tax type printed on them).
    """
    bill.bill_date = body.bill_date
    bill.company_id = company.id
    bill.company_name = company.name
    bill.company_address1 = company.address1
    bill.company_address2 = company.address2
    bill.company_address3 = company.address3
    bill.company_state_code = company.state_code
    bill.company_gstin = company.gstin
    bill.gst_rate = body.gst_rate
    bill.intra_state = (
        business.gstin[:2] == company.state_code if intra_state is None else intra_state
    )
    bill.items = [
        BillItem(
            line_no=i + 1,
            description=item.description,
            hsn_sac=item.hsn_sac,
            qty=item.qty,
            unit=item.unit,
            rate=item.rate,
            amount=line_amount(item),
        )
        for i, item in enumerate(body.items)
    ]
    gst = _gst(bill)
    taxes = [line.amount for line in gst.tax_lines]
    bill.subtotal = gst.subtotal
    zero = Decimal("0.00")
    bill.cgst, bill.sgst = (taxes[0], taxes[1]) if bill.intra_state else (zero, zero)
    bill.igst = zero if bill.intra_state else taxes[0]
    bill.total = gst.total
    bill.amount_in_words = amount_in_words(gst.total)


def lines_allowed_from(today: date) -> date:
    """Bills dated on or after this day (6 months back) may have items of several lines."""
    year, month = divmod(today.year * 12 + today.month - 1 - LINES_MONTHS, 12)
    month += 1
    return date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


def allocate_number(db: Session, fy: int) -> int:
    """Take the next bill number for ``fy`` (locked until the transaction ends)."""
    db.execute(
        insert(BillNumberSeries)
        .values(fy=fy, next_number=(_max_number(db, fy) or 0) + 1)
        .on_conflict_do_nothing()
    )
    series = db.scalar(select(BillNumberSeries).where(BillNumberSeries.fy == fy).with_for_update())
    number = series.next_number
    series.next_number += 1
    return number


def _max_number(db: Session, fy: int) -> int | None:
    return db.scalar(select(func.max(Bill.number)).where(Bill.fy == fy))


def numbering(db: Session, fy: int) -> tuple[int, int | None]:
    """(next number, last number used) for ``fy``."""
    last = _max_number(db, fy)
    series = db.get(BillNumberSeries, fy)
    return (series.next_number if series else (last or 0) + 1), last


def set_next_number(db: Session, fy: int, next_number: int) -> None:
    last = _max_number(db, fy) or 0
    if next_number <= last:
        raise ValueError(f"Bill {last:03d} already exists in this year, so use {last + 1} or more")
    series = db.get(BillNumberSeries, fy)
    if series is None:
        db.add(BillNumberSeries(fy=fy, next_number=next_number))
    else:
        series.next_number = next_number


def is_latest(db: Session, bill: Bill) -> bool:
    return bill.number == _max_number(db, bill.fy)


def release_number(db: Session, bill: Bill) -> None:
    """After deleting the latest bill, its number is used again by the next bill."""
    series = db.get(BillNumberSeries, bill.fy)
    if series is not None and series.next_number == bill.number + 1:
        series.next_number = bill.number


# --- Excel file -------------------------------------------------------------------------


def relative_path_for(fy: int, number_text: str, company_name: str) -> str:
    """e.g. "2025/Bills/ABC Traders/014-ABC Traders-014.xlsx" (inside the data folder)."""
    folder = PurePosixPath(str(fy), BILLS, safe_name(company_name))
    return str(folder / bill_filename(number_text, company_name))


def relative_path(bill: Bill) -> str:
    return relative_path_for(bill.fy, bill.number_text, bill.company_name)


def company_path(bill: Bill, company: Company) -> str:
    """Path under the company's own name: an imported bill may print the name differently."""
    return relative_path_for(bill.fy, bill.number_text, company.name)


def signed_copy_path(bill: Bill, extension: str) -> str:
    """Named like the bill's Excel file, e.g. "2025/Signed Copies/ABC/014-ABC-014.pdf"."""
    excel = PurePosixPath(bill.file_path)
    return str(
        PurePosixPath(str(bill.fy), SIGNED_COPIES, excel.parent.name, excel.stem + extension)
    )


def all_bills_path(relative: str) -> str:
    """The copy of a bill in its year's common folder, e.g. "2025/All Bills/014-ABC-014.xlsx"."""
    excel = PurePosixPath(relative)
    return str(PurePosixPath(excel.parts[0], ALL_BILLS, excel.name))


def pdf_path(bill: Bill) -> str:
    """Named like the bill's Excel file, e.g. "2025/PDF Bills/ABC/014-ABC-014.pdf"."""
    excel = PurePosixPath(bill.file_path)
    return str(PurePosixPath(str(bill.fy), PDF_BILLS, excel.parent.name, excel.stem + ".pdf"))


def current_pdf(data_dir: Path, bill: Bill) -> Path | None:
    """The bill's PDF, unless the Excel file has changed since (then it must be made again)."""
    pdf, excel = data_dir / pdf_path(bill), data_dir / bill.file_path
    try:
        return pdf if pdf.stat().st_mtime >= excel.stat().st_mtime else None
    except OSError:
        return None


def move_file(data_dir: Path, old: str, new: str) -> None:
    """Move a stored file (e.g. when a bill's company changes); missing files are ignored."""
    if old == new:
        return
    source = data_dir / old
    if not source.is_file():
        return
    target = data_dir / new
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, target)
    except OSError as exc:
        raise BillFileError(
            f"Could not move {source.name}. If it is open, close it and try again."
        ) from exc
    remove_file(data_dir, old)  # tidies the empty folder


def display_path(relative: str, data_dir: Path, host_data_dir: str) -> str:
    """Where the user finds the file on the PC, e.g. D:\\KanagavelData\\2025\\Bills\\..."""
    if host_data_dir:
        return host_data_dir.rstrip("/\\").replace("/", "\\") + "\\" + relative.replace("/", "\\")
    return str(data_dir / relative)


def render_bill(bill: Bill, business: BusinessProfile, signature: bytes | None = None) -> bytes:
    party = doc.Party(
        name=bill.company_name,
        address_lines=(bill.company_address1, bill.company_address2, bill.company_address3),
        state=state_name(bill.company_state_code),
        gstin=bill.company_gstin,
    )
    gst = _gst(bill)
    return render_invoice(
        doc.InvoiceDocument(
            invoice_no=bill.number_text,
            invoice_date=bill.bill_date,
            business=doc.BusinessProfile(
                name=business.name,
                address=business.address,
                email=business.email,
                phone=business.phone,
                gstin=business.gstin,
            ),
            bill_to=party,
            ship_to=party,
            items=tuple(
                doc.LineItem(
                    description=i.description,
                    amount=i.amount,
                    hsn_sac=i.hsn_sac,
                    qty=i.qty,
                    unit=i.unit,
                    rate=i.rate,
                )
                for i in bill.items
            ),
            subtotal=bill.subtotal,
            tax_lines=gst.tax_lines,
            total=bill.total,
            amount_in_words=bill.amount_in_words,
        ),
        signature=signature,
    )


def write_file(data_dir: Path, relative: str, content: bytes) -> None:
    target = data_dir / relative
    temp = target.with_name(target.name + ".saving")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(content)
        os.replace(temp, target)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise BillFileError(
            f"Could not save the Excel file {target.name}. If it is open in Excel, "
            "close it and save again."
        ) from exc


def write_bill_file(data_dir: Path, relative: str, content: bytes) -> None:
    """Save a bill's Excel file and its copy in the year's All Bills folder."""
    write_file(data_dir, relative, content)
    try:
        write_file(data_dir, all_bills_path(relative), content)
    except BillFileError as exc:  # e.g. the copy is open in Excel; put right at the next start
        log.warning("Could not update the All Bills copy: %s", exc)


def read_signature(data_dir: Path) -> bytes | None:
    signature = data_dir / SIGNATURE_FILE
    return signature.read_bytes() if signature.is_file() else None


def save_bill_file(data_dir: Path, bill: Bill, business: BusinessProfile) -> None:
    """Make the bill's Excel file, with the signature when there is one."""
    content = render_bill(bill, business, read_signature(data_dir))
    write_bill_file(data_dir, bill.file_path, content)


def remove_bill_file(data_dir: Path, relative: str) -> None:
    remove_file(data_dir, relative)
    remove_file(data_dir, all_bills_path(relative))


def sync_all_bills(data_dir: Path) -> int:
    """Give every saved bill an up-to-date copy in All Bills. Returns how many were copied."""
    count = 0
    for source in sorted(data_dir.glob(f"*/{BILLS}/*/*.xlsx")):
        if source.name.startswith("~$"):
            continue  # Excel's lock file for an open workbook
        target = source.parents[2] / ALL_BILLS / source.name
        temp = target.with_name(target.name + ".saving")
        try:
            if target.is_file():
                new, old = source.stat(), target.stat()
                if new.st_size == old.st_size and old.st_mtime >= new.st_mtime:
                    continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, temp)
            os.replace(temp, target)
            count += 1
        except OSError as exc:  # e.g. open in Excel; tried again next start
            temp.unlink(missing_ok=True)
            log.warning("Could not copy %s to All Bills: %s", source.name, exc)
    return count


def remove_file(data_dir: Path, relative: str) -> None:
    """Delete a bill file, and its company folder if that is now empty."""
    path = data_dir / relative
    try:
        path.unlink(missing_ok=True)
        if path.parent.is_dir() and not any(path.parent.iterdir()):
            path.parent.rmdir()
    except OSError:
        pass  # a leftover file is harmless; the database is the record
