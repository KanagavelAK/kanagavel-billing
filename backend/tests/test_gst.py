from decimal import Decimal

import pytest

from app.billing.gst import compute_gst, is_intra_state


def test_same_state_splits_into_cgst_and_sgst() -> None:
    gst = compute_gst([Decimal("25000")], intra_state=True)
    assert gst.subtotal == Decimal("25000.00")
    assert [(t.label, t.amount) for t in gst.tax_lines] == [
        ("Add:  CGST 9%", Decimal("2250.00")),
        ("Add:  SGST 9%", Decimal("2250.00")),
    ]
    assert gst.total == Decimal("29500.00")


def test_other_state_uses_igst() -> None:
    gst = compute_gst([Decimal("20000"), Decimal("5000")], intra_state=False)
    assert [(t.label, t.amount) for t in gst.tax_lines] == [("Add:  IGST 18%", Decimal("4500.00"))]
    assert gst.total == Decimal("29500.00")


def test_custom_rate() -> None:
    gst = compute_gst([Decimal("1000")], intra_state=True, rate=Decimal("5"))
    assert [t.label for t in gst.tax_lines] == ["Add:  CGST 2.5%", "Add:  SGST 2.5%"]
    assert gst.total == Decimal("1050.00")


def test_rounds_half_up_to_paise() -> None:
    gst = compute_gst([Decimal("100.25")], intra_state=False)  # 18.045 → 18.05
    assert gst.tax_lines[0].amount == Decimal("18.05")


def test_state_from_gstin() -> None:
    assert is_intra_state("33ABCDE1234F1Z5", "33PQRST6789K1Z2")
    assert not is_intra_state("33ABCDE1234F1Z5", "29LMNOP4321Q1Z9")
    with pytest.raises(ValueError):
        is_intra_state("33ABCDE1234F1Z5", "XX")
