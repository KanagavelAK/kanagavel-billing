"""Signed copy of a bill (upload / view / remove) and emailing it to the company manager."""

from datetime import datetime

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

router = APIRouter(prefix="/api/bills", tags=["bills"], dependencies=[Depends(current_user)])

MAX_SCAN_BYTES = 15 * 1024 * 1024  # phone photos can be large; Gmail allows 25 MB in total

# extension -> (content type, how the file starts)
SCAN_TYPES = {
    ".pdf": ("application/pdf", (b"%PDF",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".png": ("image/png", (b"\x89PNG",)),
}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _bill(db: Session, bill_id: int) -> Bill:
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bill not found")
    return bill


def _extension(path: str) -> str:
    return "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""


@router.post("/{bill_id}/signed-copy")
async def upload_signed_copy(
    bill_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    bill = _bill(db, bill_id)
    extension = _extension(file.filename or "")
    if extension not in SCAN_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Use a PDF, JPG or PNG file")
    data = await file.read(MAX_SCAN_BYTES + 1)
    if len(data) > MAX_SCAN_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is too big (max 15 MB)")
    if not data.startswith(SCAN_TYPES[extension][1]):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"This doesn't look like a {extension} file"
        )

    new_path = service.signed_copy_path(bill, ".jpg" if extension == ".jpeg" else extension)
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
    media_type = SCAN_TYPES.get(path.suffix.lower(), ("application/octet-stream",))[0]
    return FileResponse(
        path, media_type=media_type, filename=path.name, content_disposition_type="inline"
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


class EmailDraft(BaseModel):
    to: str
    cc: str
    subject: str
    body: str


def _rupees(amount) -> str:
    """Indian grouping: 2950000 -> 29,50,000.00"""
    whole, _, paise = f"{amount:.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{whole}.{paise}"


@router.get("/{bill_id}/email-draft")
def email_draft(bill_id: int, db: Session = Depends(get_db)) -> EmailDraft:
    """The suggested email for this bill; everything can be changed before sending."""
    bill = _bill(db, bill_id)
    company = db.get(Company, bill.company_id)
    business = db.get(BusinessProfile, 1)
    name = business.name if business else ""
    greeting = (
        f"Dear {company.contact_name}," if company and company.contact_name else "Dear Sir/Madam,"
    )
    signature = "\n".join(line for line in (name, business.phone if business else "") if line)
    return EmailDraft(
        to=company.email if company else "",
        cc="",
        subject=f"Invoice {bill.number_text} dated {bill.bill_date:%d/%m/%Y} - {name}",
        body=(
            f"{greeting}\n\n"
            f"Please find attached the signed copy of our invoice no. {bill.number_text} dated "
            f"{bill.bill_date:%d/%m/%Y} for Rs. {_rupees(bill.total)}.\n\n"
            f"Thank you.\n\nRegards,\n{signature}\n"
        ),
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
    if body.attach_signed_copy:
        scan = settings.data_dir / bill.signed_copy_path if bill.signed_copy_path else None
        if scan is None or not scan.is_file():
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Upload the signed copy first (or untick it)."
            )
        attachments.append(
            Attachment(scan.name, scan.read_bytes(), SCAN_TYPES[scan.suffix.lower()][0])
        )
    if body.attach_excel:
        excel = settings.data_dir / bill.file_path
        if not excel.is_file():
            business = db.get(BusinessProfile, 1)
            service.write_file(
                settings.data_dir, bill.file_path, service.render_bill(bill, business)
            )
        attachments.append(Attachment(excel.name, excel.read_bytes(), XLSX))
    if not attachments:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Attach the signed copy or the Excel file"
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
