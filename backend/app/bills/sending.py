"""A bill's PDF and signed copy (upload / view / remove), and emailing it to the manager."""

from datetime import datetime
from pathlib import Path

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.bills import service
from app.bills.models import CANCELLED, Bill, BillEmail
from app.business.models import BusinessProfile
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.excel.pdf import PdfError, excel_to_pdf
from app.mail.sender import (
    Attachment,
    MailConfig,
    Mailer,
    MailError,
    OutgoingEmail,
    get_mail_config,
    get_mailer,
)
from app.parties.models import Company
from app.storage.scans import media_type, read_scan

router = APIRouter(prefix="/api/bills", tags=["bills"], dependencies=[Depends(current_user)])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

DEFAULT_MESSAGE = (
    "Dear Sir\n"
    "As I'm hereby sending the copy of bill in a attachment file\n"
    "Please refer the same\n"
    "Thanking you\n"
    "With regards\n"
    "Krishnamoorthi A\n"
)


def _bill(db: Session, bill_id: int) -> Bill:
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bill not found")
    return bill


@router.post("/{bill_id}/signed-copy")
async def upload_signed_copy(
    bill_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    bill = _bill(db, bill_id)
    data, extension = await read_scan(file)
    new_path = service.signed_copy_path(bill, extension)
    try:
        service.write_file(settings.data_dir, new_path, data)
    except service.BillFileError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    if bill.signed_copy_path and bill.signed_copy_path != new_path:
        service.remove_file(settings.data_dir, bill.signed_copy_path)  # e.g. PDF replaced by JPG
    bill.signed_copy_path = new_path
    bill.signed_copy_uploaded_at = clock.utcnow()
    audit.record(db, "bill.signed_copy_uploaded", entity_type="bill", entity_id=str(bill.id))
    db.commit()
    return {"signed_copy_path": new_path}


@router.get("/{bill_id}/signed-copy")
def view_signed_copy(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> FileResponse:
    bill = _bill(db, bill_id)
    path = settings.data_dir / bill.signed_copy_path if bill.signed_copy_path else None
    if path is None or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No signed copy uploaded for this bill")
    return FileResponse(
        path,
        media_type=media_type(path.name),
        filename=path.name,
        content_disposition_type="inline",
    )


@router.delete("/{bill_id}/signed-copy", status_code=status.HTTP_204_NO_CONTENT)
def remove_signed_copy(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Response:
    bill = _bill(db, bill_id)
    if bill.signed_copy_path:
        service.remove_file(settings.data_dir, bill.signed_copy_path)
        bill.signed_copy_path = ""
        bill.signed_copy_uploaded_at = None
        audit.record(db, "bill.signed_copy_removed", entity_type="bill", entity_id=str(bill.id))
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _excel_file(bill: Bill, db: Session, settings: Settings) -> Path:
    """The bill's Excel file; made again from the saved bill if it was deleted by hand."""
    excel = settings.data_dir / bill.file_path
    if not excel.is_file():
        try:
            service.save_bill_file(settings.data_dir, bill, db.get(BusinessProfile, 1))
        except service.BillFileError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return excel


@router.post("/{bill_id}/pdf")
def make_pdf(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict[str, str]:
    """Convert the bill's Excel file to a PDF, for checking and emailing."""
    bill = _bill(db, bill_id)
    if bill.status == CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bill is cancelled")
    try:
        signature = service.read_signature(settings.data_dir)
        pdf = excel_to_pdf(_excel_file(bill, db, settings), signature)
        service.write_file(settings.data_dir, service.pdf_path(bill), pdf)
    except PdfError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    except service.BillFileError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Could not save the PDF. If it is open, close it and try again.",
        ) from None
    audit.record(db, "bill.pdf_made", entity_type="bill", entity_id=str(bill.id))
    db.commit()
    return {"pdf_name": service.pdf_path(bill).rsplit("/", 1)[-1]}


@router.get("/{bill_id}/pdf")
def view_pdf(
    bill_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> FileResponse:
    path = service.current_pdf(settings.data_dir, _bill(db, bill_id))
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Make the PDF first")
    return FileResponse(
        path, media_type="application/pdf", filename=path.name, content_disposition_type="inline"
    )


class EmailDraft(BaseModel):
    to: str
    cc: str
    subject: str
    body: str


@router.get("/{bill_id}/email-draft")
def email_draft(bill_id: int, db: Session = Depends(get_db)) -> EmailDraft:
    """The suggested email for this bill; everything can be changed before sending."""
    bill = _bill(db, bill_id)
    company = db.get(Company, bill.company_id)
    business = db.get(BusinessProfile, 1)
    name = business.name if business else ""
    return EmailDraft(
        to=company.email if company else "",
        cc="",
        subject=f"Invoice {bill.number_text} dated {bill.bill_date:%d/%m/%Y} - {name}",
        body=DEFAULT_MESSAGE,
    )


def _addresses(value: str) -> list[str]:
    parts = [p.strip() for p in value.replace(";", ",").split(",") if p.strip()]
    result = []
    for part in parts:
        try:
            result.append(validate_email(part, check_deliverability=False).normalized)
        except EmailNotValidError:
            raise ValueError(f'"{part}" is not a valid email address') from None
    return result


class SendEmail(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    to: str = Field(min_length=1, max_length=300)
    cc: str = Field(default="", max_length=300)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=5000)
    attach_pdf: bool = False
    attach_signed_copy: bool = True
    attach_excel: bool = False

    @field_validator("to")
    @classmethod
    def _to(cls, value: str) -> str:
        if not _addresses(value):
            raise ValueError("Enter at least one email address")
        return value

    @field_validator("cc")
    @classmethod
    def _cc(cls, value: str) -> str:
        _addresses(value)
        return value


class SentEmail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sent_at: datetime
    to: str
    cc: str
    subject: str
    attachments: str


@router.post("/{bill_id}/email")
def send_bill_email(
    bill_id: int,
    body: SendEmail,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    config: MailConfig | None = Depends(get_mail_config),
    mailer: Mailer = Depends(get_mailer),
) -> SentEmail:
    bill = _bill(db, bill_id)
    if config is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Email is not set up yet. Add the Gmail account on the Gmail page (left menu).",
        )
    if bill.status == CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bill is cancelled")

    attachments: list[Attachment] = []
    if body.attach_pdf:
        pdf = service.current_pdf(settings.data_dir, bill)
        if pdf is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Make the PDF first (or untick it).")
        attachments.append(Attachment(pdf.name, pdf.read_bytes(), "application/pdf"))
    if body.attach_signed_copy:
        scan = settings.data_dir / bill.signed_copy_path if bill.signed_copy_path else None
        if scan is None or not scan.is_file():
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Upload the signed copy first (or untick it)."
            )
        attachments.append(Attachment(scan.name, scan.read_bytes(), media_type(scan.name)))
    if body.attach_excel:
        excel = _excel_file(bill, db, settings)
        attachments.append(Attachment(excel.name, excel.read_bytes(), XLSX))
    if not attachments:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Attach the PDF, the signed copy or the Excel file",
        )

    to, cc = _addresses(body.to), _addresses(body.cc)
    try:
        mailer.send(
            OutgoingEmail(
                to=", ".join(to),
                cc=tuple(cc),
                subject=body.subject,
                body=body.body,
                attachments=tuple(attachments),
            )
        )
    except MailError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None

    sent = BillEmail(
        bill_id=bill.id,
        sent_at=clock.utcnow(),
        to=", ".join(to),
        cc=", ".join(cc),
        subject=body.subject,
        attachments=", ".join(a.filename for a in attachments),
    )
    bill.emails.append(sent)
    audit.record(db, "bill.emailed", entity_type="bill", entity_id=str(bill.id), to=sent.to)
    db.commit()
    return SentEmail.model_validate(sent)
