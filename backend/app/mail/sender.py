"""Sending email through a normal Gmail account (SMTP + App Password).

The account comes from the Gmail page (saved in the database). If nothing is saved
there, the SMTP_* values from the .env file are used.
"""

import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr
from typing import Protocol

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.mail.models import EmailSettings


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    mime_type: str  # e.g. "application/pdf"


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    body: str
    cc: tuple[str, ...] = ()
    attachments: tuple[Attachment, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class MailConfig:
    host: str
    port: int
    username: str
    password: str
    from_name: str
    source: str  # "app" (Gmail page) or "env" (.env file)


class MailError(Exception):
    """The email could not be sent; the message is meant for the user."""


class Mailer(Protocol):
    def send(self, email: OutgoingEmail) -> None: ...


def mail_config(db: Session, settings: Settings) -> MailConfig | None:
    saved = db.get(EmailSettings, 1)
    if saved and saved.gmail_address and saved.app_password:
        return MailConfig(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=saved.gmail_address,
            password=saved.app_password,
            from_name=saved.from_name,
            source="app",
        )
    if settings.email_configured:
        return MailConfig(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            from_name=settings.smtp_from,
            source="env",
        )
    return None


def get_mail_config(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> MailConfig | None:
    return mail_config(db, settings)


def build_message(config: MailConfig, email: OutgoingEmail) -> EmailMessage:
    message = EmailMessage()
    message["From"] = formataddr((config.from_name, config.username))
    message["To"] = email.to
    if email.cc:
        message["Cc"] = ", ".join(email.cc)
    message["Subject"] = email.subject
    message.set_content(email.body)
    for item in email.attachments:
        maintype, _, subtype = item.mime_type.partition("/")
        message.add_attachment(
            item.content, maintype=maintype, subtype=subtype, filename=item.filename
        )
    return message


class SmtpMailer:
    def __init__(self, config: MailConfig | None) -> None:
        self._config = config

    def send(self, email: OutgoingEmail) -> None:
        config = self._config
        if config is None:
            raise MailError(
                "Email is not set up yet. Add the Gmail account on the Gmail page (left menu)."
            )
        message = build_message(config, email)
        try:
            with smtplib.SMTP(config.host, config.port, timeout=20) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(config.username, config.password)
                smtp.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            raise MailError(
                "Gmail did not accept the login. Check the Gmail address and the App Password "
                "(the 16-letter App Password, not the normal Gmail password)."
            ) from exc
        except smtplib.SMTPServerDisconnected as exc:
            # Gmail hangs up like this when the address isn't a Google account.
            raise MailError(
                "Gmail closed the connection. Check that the address is a real Gmail account "
                "and that the App Password is correct."
            ) from exc
        except smtplib.SMTPException as exc:
            raise MailError(f"Gmail refused the email: {exc}") from exc
        except OSError as exc:
            raise MailError("Could not reach Gmail. Check the internet connection.") from exc


def get_mailer(config: MailConfig | None = Depends(get_mail_config)) -> Mailer:
    return SmtpMailer(config)
