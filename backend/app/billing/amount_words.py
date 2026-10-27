"""Amount in words using the Indian numbering system (thousand, lakh, crore).

Matches the wording on existing bills: "Twenty nine thousand five hundred Only".
"""

from decimal import ROUND_HALF_UP, Decimal

_ONES = [
    "",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _below_hundred(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return f"{_TENS[tens]} {_ONES[ones]}".strip()


def _below_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        parts.append(f"{_ONES[hundreds]} hundred")
    if rest:
        parts.append(_below_hundred(rest))
    return " ".join(parts)


def _integer_words(n: int) -> str:
    if n == 0:
        return "zero"
    parts = []
    crores, n = divmod(n, 10_000_000)
    if crores:
        parts.append(f"{_integer_words(crores)} crore")
    lakhs, n = divmod(n, 100_000)
    if lakhs:
        parts.append(f"{_below_hundred(lakhs)} lakh")
    thousands, n = divmod(n, 1_000)
    if thousands:
        parts.append(f"{_below_hundred(thousands)} thousand")
    if n:
        parts.append(_below_thousand(n))
    return " ".join(parts)


def amount_in_words(amount: Decimal) -> str:
    """Return e.g. ``"Twenty nine thousand five hundred Only"`` for ``Decimal("29500")``."""
    if amount < 0:
        raise ValueError("amount must not be negative")
    amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rupees = int(amount)
    paise = int((amount - rupees) * 100)
    words = _integer_words(rupees)
    if paise:
        words = f"{words} and {_below_hundred(paise)} paise"
    return f"{words[0].upper()}{words[1:]} Only"
