from datetime import date
from pathlib import Path

from app.storage.paths import BILLS, bill_filename, document_folder, fy_start_year, safe_name


def test_safe_name_removes_windows_invalid_characters() -> None:
    assert safe_name("M/S.SAMPLE TRADERS") == "M-S.SAMPLE TRADERS"
    assert safe_name("  A:B*C?  ") == "A-B-C-"
    assert safe_name("Trailing dots...") == "Trailing dots"
    assert safe_name("CON") == "CON_"
    assert safe_name("   ") == "Unnamed"


def test_financial_year_starts_in_april() -> None:
    assert fy_start_year(date(2025, 4, 1)) == 2025
    assert fy_start_year(date(2026, 3, 31)) == 2025
    assert fy_start_year(date(2026, 4, 1)) == 2026


def test_bill_file_and_folder() -> None:
    assert bill_filename("014", "M/S.SAMPLE TRADERS") == "014-M-S.SAMPLE TRADERS-014.xlsx"
    folder = document_folder(Path("D:/Data"), BILLS, date(2026, 2, 10), "M/S.SAMPLE TRADERS")
    assert folder == Path("D:/Data/2025/Bills/M-S.SAMPLE TRADERS")
