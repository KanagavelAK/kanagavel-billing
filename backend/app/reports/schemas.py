"""One line of the sales or purchase register, on the Reports page and in its PDF."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class SalesRow(BaseModel):
    id: int
    number_text: str
    bill_date: date
    company_id: int
    company_name: str
    company_gstin: str
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal
    balance: Decimal
    cancelled: bool


class PurchaseRow(BaseModel):
    id: int
    bill_number: str
    bill_date: date
    supplier_id: int
    supplier_name: str
    supplier_gstin: str
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    other_charges: Decimal
    total: Decimal
    balance: Decimal
