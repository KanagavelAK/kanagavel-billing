"""Everything the renderer needs to print one sales bill. Amounts are already calculated."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.billing.gst import TaxLine


@dataclass(frozen=True)
class BusinessProfile:
    name: str
    address: str
    email: str
    phone: str
    gstin: str


@dataclass(frozen=True)
class Party:
    name: str
    address_lines: tuple[str, ...]  # up to 3 lines, printed above the state
    state: str
    gstin: str


@dataclass(frozen=True)
class LineItem:
    description: str
    amount: Decimal
    hsn_sac: str = ""
    qty: Decimal | None = None
    unit: str = ""
    rate: Decimal | None = None


@dataclass(frozen=True)
class InvoiceDocument:
    invoice_no: str
    invoice_date: date
    business: BusinessProfile
    bill_to: Party
    ship_to: Party
    items: tuple[LineItem, ...]
    subtotal: Decimal
    tax_lines: tuple[TaxLine, ...]
    total: Decimal
    amount_in_words: str
