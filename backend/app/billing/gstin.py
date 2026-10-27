"""GSTIN format and check-character validation.

A GSTIN is 15 characters: 2-digit state code, 10-character PAN, entity number, "Z", and a
check character computed from the first 14 (mod-36 checksum).
"""

import re

_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def normalize_gstin(value: str) -> str:
    return re.sub(r"\s+", "", value).upper()


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, char in enumerate(first14):
        product = _CHARS.index(char) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return _CHARS[(36 - total % 36) % 36]


def validate_gstin(value: str) -> str:
    """Return the normalized GSTIN, or raise ValueError with a message for the user."""
    gstin = normalize_gstin(value)
    if not _PATTERN.fullmatch(gstin):
        raise ValueError(
            "GSTIN must be 15 characters: 2-digit state code, 10-character PAN, then 3 more"
        )
    if gstin_check_char(gstin[:14]) != gstin[14]:
        raise ValueError("This GSTIN looks mistyped (the last character doesn't match)")
    return gstin
