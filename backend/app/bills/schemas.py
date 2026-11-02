from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.billing.hsn import check_code
from app.excel.layout import MAX_ITEMS

Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]

# Longer descriptions would run past the SAC column on the printed bill (old bills fit ~75).
MAX_DESCRIPTION = 80


class BillItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION)
    hsn_sac: Annotated[str, AfterValidator(check_code)] = ""
    qty: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)] | None = None
    unit: str = Field(default="", max_length=10)
    rate: Money | None = None
    amount: Money | None = None

    @model_validator(mode="after")
    def _amount_known(self) -> Self:
        if (self.qty is None or self.rate is None) and self.amount is None:
            raise ValueError(f'Enter the amount for "{self.description}" (or quantity and rate)')
        return self


class BillIn(BaseModel):
    company_id: int
    bill_date: date
    gst_rate: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] = Decimal(
        "18"
    )
    items: list[BillItemIn] = Field(min_length=1, max_length=MAX_ITEMS)


class BillItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    line_no: int
    description: str
    hsn_sac: str
    qty: Decimal | None
    unit: str
    rate: Decimal | None
    amount: Decimal


class BillSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fy: int
    number: int
    number_text: str
    bill_date: date
    company_id: int
    company_name: str
    total: Decimal
    status: str
    paid: Decimal
    balance: Decimal
    due_date: date
    payment_status: str  # paid / part_paid / unpaid
    due_now: bool  # the 15th after the bill month has come and money is still due
    overdue_days: int


class BillPayment(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paid_on: date
    amount: Decimal
    mode: str
    reference: str
    notes: str


class BillEmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sent_at: datetime
    to: str
    cc: str
    subject: str
    attachments: str


class BillOut(BillSummary):
    company_address1: str
    company_address2: str
    company_address3: str
    company_state_code: str
    company_state_name: str
    company_gstin: str
    gst_rate: Decimal
    intra_state: bool
    subtotal: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    amount_in_words: str
    items: list[BillItemOut]
    payments: list[BillPayment]
    emails: list[BillEmailOut]
    file_location: str
    signed_copy_name: str  # file name, empty when no signed copy is uploaded
    signed_copy_location: str
    signed_copy_uploaded_at: datetime | None
    pdf_name: str  # file name, empty until "Convert Excel to PDF" is pressed
    pdf_location: str
    can_delete: bool
    created_at: datetime
    updated_at: datetime


class Numbering(BaseModel):
    fy: int
    next_number: int = Field(ge=1, le=99_999)
    last_used: int | None = None


class BillStats(BaseModel):
    month_label: str
    month_total: Decimal
    month_count: int
