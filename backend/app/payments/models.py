from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

MODES = ("Bank transfer", "UPI", "Cheque", "Cash", "Other")


class Payment(Base):
    """Money received against a sales bill (a bill can be paid in parts)."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id", ondelete="RESTRICT"), index=True)
    paid_on: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    mode: Mapped[str] = mapped_column(String(30))
    reference: Mapped[str] = mapped_column(String(100))  # cheque no. / UTR / UPI ref
    notes: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime]
