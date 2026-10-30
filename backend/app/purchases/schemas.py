from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class PurchaseIn(BaseModel):
    """A supplier's bill, typed in from the paper copy."""

    model_config = ConfigDict(str_strip_whitespace=True)

    supplier_id: int
    bill_number: str = Field(min_length=1, max_length=40)
    bill_date: date
    due_date: date | None = None
    description: str = Field(default="", max_length=300)
    taxable: Money
    gst_rate: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] = Decimal(
        "18"
    )
    cgst: Money = Decimal("0")
    sgst: Money = Decimal("0")
    igst: Money = Decimal("0")
    # Freight, packing or round off, as printed on the bill (round off can be negative).
    other_charges: Annotated[Decimal, Field(max_digits=14, decimal_places=2)] = Decimal("0")
    notes: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.due_date is not None and self.due_date < self.bill_date:
            raise ValueError("The pay-by date can't be before the bill date")
        if self.taxable + self.cgst + self.sgst + self.igst + self.other_charges <= 0:
            raise ValueError("The bill total must be more than zero")
        return self


class PurchasePaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paid_on: date
    amount: Decimal
    mode: str
    reference: str
    notes: str


class PurchaseSummary(BaseModel):
    id: int
    fy: int
    supplier_id: int
    supplier_name: str
    bill_number: str
    bill_date: date
    due_date: date | None
    description: str
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal
    paid: Decimal
    balance: Decimal
    payment_status: str  # paid / part_paid / unpaid
    overdue_days: int  # days past the pay-by date, while money is still owed
    has_scan: bool


class PurchaseOut(PurchaseSummary):
    supplier_gstin: str
    supplier_state_code: str
    intra_state: bool  # supplier in our state: CGST + SGST, otherwise IGST
    gst_rate: Decimal
    other_charges: Decimal
    notes: str
    payments: list[PurchasePaymentOut]
    scan_name: str  # file name, empty when no scan is uploaded
    scan_location: str
    scan_uploaded_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SupplierOwed(BaseModel):
    supplier_id: int
    supplier_name: str
    bills: int
    balance: Decimal
    overdue: bool


class OwedSummary(BaseModel):
    """Money still to pay to suppliers, for the dashboard and the purchase bills page."""

    bill_count: int
    total: Decimal
    overdue_count: int
    suppliers: list[SupplierOwed]
