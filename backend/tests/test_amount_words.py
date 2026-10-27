from decimal import Decimal

import pytest

from app.billing.amount_words import amount_in_words


@pytest.mark.parametrize(
    ("amount", "words"),
    [
        ("29500", "Twenty nine thousand five hundred Only"),
        ("0", "Zero Only"),
        ("7", "Seven Only"),
        ("105", "One hundred five Only"),
        ("100000", "One lakh Only"),
        ("250000", "Two lakh fifty thousand Only"),
        (
            "12345678",
            "One crore twenty three lakh forty five thousand six hundred seventy eight Only",
        ),
        ("1050.50", "One thousand fifty and fifty paise Only"),
        ("4500.05", "Four thousand five hundred and five paise Only"),
    ],
)
def test_amount_in_words(amount: str, words: str) -> None:
    assert amount_in_words(Decimal(amount)) == words


def test_negative_amount_rejected() -> None:
    with pytest.raises(ValueError):
        amount_in_words(Decimal("-1"))
