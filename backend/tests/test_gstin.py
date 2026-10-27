import pytest

from app.billing.gstin import gstin_check_char, validate_gstin

VALID = "33ABCDE1234F1Z" + gstin_check_char("33ABCDE1234F1Z")


def test_valid_gstin_is_normalized() -> None:
    assert validate_gstin(f"  {VALID.lower()[:7]} {VALID.lower()[7:]} ") == VALID


@pytest.mark.parametrize("value", ["", "33ABCDE1234F1Z", "33ABCDE1234F1ZZ5", "AAABCDE1234F1Z5"])
def test_wrong_format_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="15 characters"):
        validate_gstin(value)


def test_wrong_check_character_rejected() -> None:
    wrong_last = "0" if VALID[-1] != "0" else "1"
    with pytest.raises(ValueError, match="mistyped"):
        validate_gstin(VALID[:-1] + wrong_last)
