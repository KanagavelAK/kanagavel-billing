"""Gmail page: the Gmail account used to send signed bills and reset links, and sent emails."""

from datetime import datetime

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as audit
from app.auth.deps import current_user
from app.auth.models import User
from app.bills.models import Bill, BillEmail
from app.business.models import BusinessProfile
from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.mail.models import EmailSettings
from app.mail.sender import (
    MailConfig,
    Mailer,
    MailError,
    OutgoingEmail,
    get_mail_config,
    get_mailer,
    mail_config,
)

router = APIRouter(
    prefix="/api/email-settings", tags=["email"], dependencies=[Depends(current_user)]
)


class EmailSettingsOut(BaseModel):
    configured: bool
    source: str | None  # "app", "env" or None
    gmail_address: str
    from_name: str
    has_password: bool


class EmailSettingsIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    gmail_address: str = Field(max_length=200)
    # Empty keeps the App Password already saved.
    app_password: str = Field(default="", max_length=100)
    from_name: str = Field(default="", max_length=200)

    @field_validator("gmail_address")
    @classmethod
    def _email(cls, value: str) -> str:
        try:
            return validate_email(value, check_deliverability=False).normalized
        except EmailNotValidError:
            raise ValueError("Enter the Gmail address, e.g. name@gmail.com") from None

    @field_validator("app_password")
    @classmethod
    def _app_password(cls, value: str) -> str:
        return value.replace(" ", "")  # Google shows it as "abcd efgh ijkl mnop"


def _out(config: MailConfig | None, saved: EmailSettings | None) -> EmailSettingsOut:
    if saved is not None:
        return EmailSettingsOut(
            configured=config is not None,
            source=config.source if config else None,
            gmail_address=saved.gmail_address,
            from_name=saved.from_name,
            has_password=bool(saved.app_password),
        )
    return EmailSettingsOut(
        configured=config is not None,
        source=config.source if config else None,
        gmail_address=config.username if config else "",
        from_name=config.from_name if config else "",
        has_password=config is not None,
    )


@router.get("")
def get_email_settings(
    db: Session = Depends(get_db), config: MailConfig | None = Depends(get_mail_config)
) -> EmailSettingsOut:
    return _out(config, db.get(EmailSettings, 1))


@router.put("")
def save_email_settings(
    body: EmailSettingsIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> EmailSettingsOut:
    saved = db.get(EmailSettings, 1)
    if saved is None:
        if not body.app_password:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Enter the App Password")
        saved = EmailSettings(
            id=1, gmail_address="", app_password="", from_name="", updated_at=clock.utcnow()
        )
        db.add(saved)
    saved.gmail_address = body.gmail_address
    if body.app_password:
        saved.app_password = body.app_password
    business = db.get(BusinessProfile, 1)
    # Customers see this as the sender: an email address here shows them nothing useful.
    typed = "" if "@" in body.from_name else body.from_name
    saved.from_name = typed or (business.name if business else "")
    saved.updated_at = clock.utcnow()
    audit.record(db, "email_settings.saved", gmail_address=body.gmail_address)
    db.commit()
    return _out(mail_config(db, settings), saved)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def remove_email_settings(db: Session = Depends(get_db)) -> Response:
    saved = db.get(EmailSettings, 1)
    if saved is not None:
        db.delete(saved)
        audit.record(db, "email_settings.removed")
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class TestResult(BaseModel):
    message: str


@router.post("/test")
def send_test_email(
    user: User = Depends(current_user),
    config: MailConfig | None = Depends(get_mail_config),
    mailer: Mailer = Depends(get_mailer),
) -> TestResult:
    if config is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save the Gmail account first")
    try:
        mailer.send(
            OutgoingEmail(
                to=user.recovery_email,
                subject="Kanagavel Billing: test email",
                body="This is a test email from Kanagavel Billing. Email is working.\n",
            )
        )
    except MailError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from None
    return TestResult(message=f"Test email sent to {user.recovery_email}. Check that inbox.")


sent_router = APIRouter(
    prefix="/api/sent-emails", tags=["email"], dependencies=[Depends(current_user)]
)


class SentEmailRow(BaseModel):
    id: int
    sent_at: datetime
    bill_id: int
    bill_number: str
    fy: int
    company_name: str
    to: str
    cc: str
    attachments: str


@sent_router.get("")
def list_sent_emails(
    limit: int = Query(default=50, ge=1, le=500), db: Session = Depends(get_db)
) -> list[SentEmailRow]:
    """Bill emails sent from the app, newest first."""
    rows = db.execute(
        select(BillEmail, Bill)
        .join(Bill, BillEmail.bill_id == Bill.id)
        .order_by(BillEmail.sent_at.desc(), BillEmail.id.desc())
        .limit(limit)
    ).all()
    return [
        SentEmailRow(
            id=email.id,
            sent_at=email.sent_at,
            bill_id=bill.id,
            bill_number=bill.number_text,
            fy=bill.fy,
            company_name=bill.company_name,
            to=email.to,
            cc=email.cc,
            attachments=email.attachments,
        )
        for email, bill in rows
    ]
