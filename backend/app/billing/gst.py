"""GST calculation for a sales bill.

One GST rate per bill. Same state as the business → CGST + SGST (half each);
different state → IGST (full rate). The state is the first 2 digits of a GSTIN.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

DEFAULT_GST_RATE = Decimal("18")
_PAISE = Decimal("0.01")


@dataclass(frozen=True)
class TaxLine:
    label: str  # as printed on the bill, e.g. "Add:  CGST 9%"
    rate: Decimal
    amount: Decimal


@dataclass(frozen=True)
class GstBreakdown:
    subtotal: Decimal
    tax_lines: tuple[TaxLine, ...]
    total: Decimal


def state_code(gstin: str) -> str:
    code = gstin.strip()[:2]
    if len(code) != 2 or not code.isdigit():
        raise ValueError("GSTIN must start with a 2-digit state code")
    return code


def is_intra_state(business_gstin: str, party_gstin: str) -> bool:
    return state_code(business_gstin) == state_code(party_gstin)


def _money(value: Decimal) -> Decimal:
    return value.quantize(_PAISE, rounding=ROUND_HALF_UP)


def _rate_text(rate: Decimal) -> str:
    return f"{rate.normalize():f}%"


def compute_gst(
    amounts: Iterable[Decimal], *, intra_state: bool, rate: Decimal = DEFAULT_GST_RATE
) -> GstBreakdown:
    subtotal = _money(sum(amounts, Decimal("0")))
    if intra_state:
        half = rate / 2
        tax = _money(subtotal * half / 100)
        lines = (
            TaxLine(f"Add:  CGST {_rate_text(half)}", half, tax),
            TaxLine(f"Add:  SGST {_rate_text(half)}", half, tax),
        )
    else:
        lines = (TaxLine(f"Add:  IGST {_rate_text(rate)}", rate, _money(subtotal * rate / 100)),)
    total = subtotal + sum((line.amount for line in lines), Decimal("0"))
    return GstBreakdown(subtotal=subtotal, tax_lines=lines, total=total)
