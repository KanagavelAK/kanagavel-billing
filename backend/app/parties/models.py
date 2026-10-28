"""Customer companies (we bill them) and suppliers (they bill us). Same details for both."""

from datetime import datetime

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class PartyColumns:
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120), unique=True)
    address1: Mapped[str] = mapped_column(String(80))
    address2: Mapped[str] = mapped_column(String(80), default="")
    address3: Mapped[str] = mapped_column(String(80), default="")
    state_code: Mapped[str] = mapped_column(String(2))
    gstin: Mapped[str] = mapped_column(String(15), default="")
    contact_name: Mapped[str] = mapped_column(String(100), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(100), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class Company(PartyColumns, Base):
    """A customer company. ``contact_name``/``email`` are the manager who gets signed bills."""

    __tablename__ = "companies"


class Supplier(PartyColumns, Base):
    __tablename__ = "suppliers"
