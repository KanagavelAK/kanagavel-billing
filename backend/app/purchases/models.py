"""Bills from suppliers (what we buy), and the payments we make against them."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

MONEY = Numeric(14, 2)


class PurchaseBill(Base):
    """A supplier's bill as printed on it. GST paid here is the input credit for the month."""

    __tablename__ = "purchase_bills"
    # A supplier doesn't use the same bill number twice in a year.
    __table_args__ = (UniqueConstraint("supplier_id", "fy", "bill_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    fy: Mapped[int]  # financial year start of bill_date
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(120))  # as when saved (folder name)
    supplier_gstin: Mapped[str] = mapped_column(String(15))
    bill_number: Mapped[str] = mapped_column(String(40))  # the supplier's own number
    bill_date: Mapped[date]
    due_date: Mapped[date | None]  # "pay by", if the supplier gave one
    description: Mapped[str] = mapped_column(String(300))  # what was bought
    taxable: Mapped[Decimal] = mapped_column(MONEY)  # value before GST
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    cgst: Mapped[Decimal] = mapped_column(MONEY)
    sgst: Mapped[Decimal] = mapped_column(MONEY)
    igst: Mapped[Decimal] = mapped_column(MONEY)
    other_charges: Mapped[Decimal] = mapped_column(MONEY)  # freight, round off (can be < 0)
    total: Mapped[Decimal] = mapped_column(MONEY)
    notes: Mapped[str] = mapped_column(String(500))
    scan_path: Mapped[str] = mapped_column(String(500))  # relative to the data folder; "" = none
    scan_uploaded_at: Mapped[datetime | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]

    payments: Mapped[list["PurchasePayment"]] = relationship(
        order_by="PurchasePayment.paid_on, PurchasePayment.id",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PurchaseGstEntry(Base):
    """Only the GST amount of a paper bill, for the month's input credit.

    Deliberately not a PurchaseBill: there is no supplier, bill number or total, so it adds
    to the GST credit but never to what is owed to suppliers. A scan can be attached.
    """

    __tablename__ = "purchase_gst_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    fy: Mapped[int]  # financial year start of entry_date
    entry_date: Mapped[date] = mapped_column(index=True)  # the bill's date: decides the GST month
    amount: Mapped[Decimal] = mapped_column(MONEY)
    note: Mapped[str] = mapped_column(String(200))  # e.g. who it was from
    scan_path: Mapped[str] = mapped_column(String(500))  # relative to the data folder; "" = none
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class PurchasePayment(Base):
    """Money we paid to a supplier against one of their bills (can be in parts)."""

    __tablename__ = "purchase_payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_bill_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_bills.id", ondelete="CASCADE"), index=True
    )
    paid_on: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(MONEY)
    mode: Mapped[str] = mapped_column(String(30))
    reference: Mapped[str] = mapped_column(String(100))
    notes: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime]
