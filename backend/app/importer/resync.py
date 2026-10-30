"""Bring bills imported before the fix back in line with their Excel files.

Earlier imports trimmed trailing commas and full stops from the company name and address
("... PVT LTD.," became "... PVT LTD"), and an old bill matched to an existing company
took that company's text. This puts back the text printed on each old bill. Bills made by
the app are left alone, and a company is only changed when its text differs from the bill
by punctuation and spacing. Run once: ``python -m app.importer.resync``.
"""

import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bills import service
from app.bills.models import Bill
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.text import name_key
from app.excel.logo import made_by_app
from app.importer.parser import NotABill, parse_workbook
from app.importer.router import party_text
from app.parties.models import Company


def _loose(text: str) -> str:
    return re.sub(r"[\s.,;]+", " ", text).strip().casefold()


def _bill_text(bill: Bill) -> tuple[str, ...]:
    return (bill.company_name, bill.company_address1, bill.company_address2, bill.company_address3)


def _company_text(company: Company) -> tuple[str, ...]:
    return (company.name, company.address1, company.address2, company.address3)


def _only_punctuation(old: tuple[str, ...], new: tuple[str, ...]) -> bool:
    return old != new and all(_loose(a) == _loose(b) for a, b in zip(old, new, strict=True))


def resync_bills(db: Session, data_dir: Path) -> int:
    """Fix the bills (and their companies) that differ from their file. Returns how many."""
    fixed = 0
    for bill in db.scalars(select(Bill).order_by(Bill.id)).all():
        path = data_dir / bill.file_path
        try:
            content = path.read_bytes()
            if made_by_app(content):
                continue
            exact = party_text(parse_workbook(content, path.name))
        except (OSError, NotABill):
            continue
        if _bill_text(bill) == exact:
            continue
        company = db.get(Company, bill.company_id)
        if _only_punctuation(_company_text(company), exact):
            company.name, company.address1, company.address2, company.address3 = exact
            company.name_key = name_key(company.name)
        (
            bill.company_name,
            bill.company_address1,
            bill.company_address2,
            bill.company_address3,
        ) = exact
        new_path = service.company_path(bill, company)  # the company folder name may change
        try:
            service.move_file(data_dir, bill.file_path, new_path)
        except service.BillFileError as exc:  # open in Excel: left for the next run
            db.rollback()
            print(exc)
            continue
        bill.file_path = new_path
        db.commit()
        fixed += 1
    return fixed


if __name__ == "__main__":
    with Session(get_engine()) as session:
        count = resync_bills(session, get_settings().data_dir)
    print(f"Updated {count} bill(s) to match their Excel files.")
