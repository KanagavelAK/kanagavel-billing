from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

MONEY = Numeric(14, 2)

ISSUED = "issued"
CANCELLED = "cancelled"


class Bill(Base):
    """A sales bill. Company details are copied in when the bill is saved."""

    __tablename__ = "bills"
    __table_args__ = (UniqueConstraint("fy", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    fy: Mapped[int]  # financial year start, e.g. 2025 for Apr 2025 - Mar 2026
    number: Mapped[int]
    bill_date: Mapped[date]
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"), index=True
    )
    company_name: Mapped[str] = mapped_column(String(120))
    company_address1: Mapped[str] = mapped_column(String(80))
    company_address2: Mapped[str] = mapped_column(String(80))
    company_address3: Mapped[str] = mapped_column(String(80))
    company_state_code: Mapped[str] = mapped_column(String(2))
    company_gstin: Mapped[str] = mapped_column(String(15))
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    intra_state: Mapped[bool]
    subtotal: Mapped[Decimal] = mapped_column(MONEY)
    cgst: Mapped[Decimal] = mapped_column(MONEY)
    sgst: Mapped[Decimal] = mapped_column(MONEY)
    igst: Mapped[Decimal] = mapped_column(MONEY)
    total: Mapped[Decimal] = mapped_column(MONEY)
    amount_in_words: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20))
    file_path: Mapped[str] = mapped_column(String(500))  # relative to the data folder
    # The printed, hand-signed and scanned bill (PDF or photo), relative to the data folder.
    signed_copy_path: Mapped[str] = mapped_column(String(500), default="")
    signed_copy_uploaded_at: Mapped[datetime | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]

    items: Mapped[list["BillItem"]] = relationship(
        order_by="BillItem.line_no", cascade="all, delete-orphan", lazy="selectin"
    )
    payments: Mapped[list["Payment"]] = relationship(  # noqa: F821 (app.payments.models)
        order_by="Payment.paid_on", lazy="selectin", passive_deletes="all"
    )
    emails: Mapped[list["BillEmail"]] = relationship(
        order_by="BillEmail.sent_at", lazy="selectin", cascade="all, delete-orphan"
    )

    @property
    def number_text(self) -> str:
        return f"{self.number:03d}"


class BillItem(Base):
    __tablename__ = "bill_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id", ondelete="CASCADE"), index=True)
    line_no: Mapped[int]
    description: Mapped[str] = mapped_column(String(1000))  # lines apart by "\n"
    hsn_sac: Mapped[str] = mapped_column(String(20))
    qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str] = mapped_column(String(20))
    rate: Mapped[Decimal | None] = mapped_column(MONEY)
    amount: Mapped[Decimal] = mapped_column(MONEY)


class BillNumberSeries(Base):
    """Next bill number for each financial year (numbers restart every April)."""

    __tablename__ = "bill_number_series"

    fy: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    next_number: Mapped[int]


class BillEmail(Base):
    """A record of each time the bill was emailed."""

    __tablename__ = "bill_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id", ondelete="CASCADE"), index=True)
    sent_at: Mapped[datetime]
    to: Mapped[str] = mapped_column(String(300))
    cc: Mapped[str] = mapped_column(String(300))
    subject: Mapped[str] = mapped_column(String(300))
    attachments: Mapped[str] = mapped_column(String(500))  # file names, comma-separated
