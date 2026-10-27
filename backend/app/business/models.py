from datetime import datetime

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class BusinessProfile(Base):
    """Our own business details, printed at the top of every bill (id is always 1)."""

    __tablename__ = "business_profile"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300))
    email: Mapped[str] = mapped_column(String(200))  # website / email line on the bill
    phone: Mapped[str] = mapped_column(String(100))
    gstin: Mapped[str] = mapped_column(String(15))
    updated_at: Mapped[datetime]
