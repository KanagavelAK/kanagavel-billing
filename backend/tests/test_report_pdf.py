"""The registers as PDFs, read back and measured: nothing cut, everything aligned (made-up data)."""

import io
import random
import re
import string
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal as D

import pymupdf
import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from app.reports import pdf
from app.reports.schemas import PurchaseRow, SalesRow
from tests.conftest import make_gstin
from tests.test_bills import KA, TN, _bill, _company
from tests.test_purchases import _supplier
from tests.test_reports import _pay, _purchase

HEADING = pdf.Heading(
    business_name="Demo Enterprises",
    business_gstin=make_gstin("33ABCDE1234F1Z"),
    title="Sales register",
    period="October 2026 (01/10/2026 to 31/10/2026)",
    printed_on=date(2026, 11, 3),
)
PURCHASE_HEADING = pdf.Heading(
    business_name="Demo Enterprises",
    business_gstin=make_gstin("33ABCDE1234F1Z"),
    title="Purchase register",
    period="October 2026 (01/10/2026 to 31/10/2026)",
    printed_on=date(2026, 11, 3),
)
GSTIN_A = make_gstin("33PQRST6789K1Z")
GSTIN_B = make_gstin("29LMNOP4321Q1Z")
MM_10 = 28.3
SALES_TITLES = [
    "Bill no.",
    "Date",
    "Company",
    "Taxable",
    "CGST",
    "SGST",
    "IGST",
    "Total GST",
    "Total",
    "Balance",
]
PURCHASE_TITLES = [
    "Date",
    "Supplier",
    "Bill no.",
    "Taxable",
    "CGST",
    "SGST",
    "IGST",
    "Total GST",
    "Other",
    "Total",
    "To pay",
]


# --- Making made-up rows ------------------------------------------------------------------


def sale(number: int = 1, name: str = "M/S.Sample Traders", gstin: str = GSTIN_A, **kw) -> SalesRow:
    taxable = D(kw.pop("taxable", "25000"))
    igst = D(kw.pop("igst", "0"))
    cgst = D(kw.pop("cgst", "2250" if not igst else "0"))
    sgst = D(kw.pop("sgst", cgst))
    return SalesRow(
        id=number,
        number_text=f"{number:03d}",
        bill_date=kw.pop("day", date(2026, 10, 1)),
        company_id=1,
        company_name=name,
        company_gstin=gstin,
        taxable=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        total=D(kw.pop("total", taxable + cgst + sgst + igst)),
        balance=D(kw.pop("balance", "0")),
        cancelled=kw.pop("cancelled", False),
    )


def purchase(number: str = "P1", name: str = "Sample Steel Mart", gstin: str = GSTIN_A, **kw):
    taxable = D(kw.pop("taxable", "10000"))
    igst = D(kw.pop("igst", "0"))
    cgst = D(kw.pop("cgst", "900" if not igst else "0"))
    sgst = D(kw.pop("sgst", cgst))
    other = D(kw.pop("other", "0"))
    return PurchaseRow(
        id=1,
        bill_number=number,
        bill_date=kw.pop("day", date(2026, 10, 1)),
        supplier_id=1,
        supplier_name=name,
        supplier_gstin=gstin,
        taxable=taxable,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        other_charges=other,
        total=D(kw.pop("total", taxable + cgst + sgst + igst + other)),
        balance=D(kw.pop("balance", "0")),
    )


@dataclass
class GstOnly:
    entry_date: date = date(2026, 10, 14)
    amount: D = D("1800")
    note: str = "Paper bill from a made-up shop"


# --- Reading a PDF back -------------------------------------------------------------------


@dataclass
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def x_mid(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def y_mid(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Span:
    x0: float
    baseline: float
    size: float
    text: str
    y_mid: float
    x_mid: float


@dataclass
class Cell:
    left: float
    right: float
    words: list[Word] = field(default_factory=list)
    spans: list[Span] = field(default_factory=list)

    @property
    def lines(self) -> list[str]:
        rows: dict[int, list[Word]] = {}
        for word in sorted(self.words, key=lambda w: (w.y0, w.x0)):
            key = next((k for k in rows if abs(k - word.y0) < 1), None)
            rows.setdefault(word.y0 if key is None else key, []).append(word)
        return [" ".join(w.text for w in rows[k]) for k in sorted(rows)]

    @property
    def text(self) -> str:
        return " ".join(self.lines)


@dataclass
class Band:
    """One row of a table, between two horizontal lines."""

    top: float
    bottom: float
    cells: list[Cell]

    @property
    def texts(self) -> list[str]:
        return [c.text for c in self.cells]


class Sheet:
    def __init__(self, page: pymupdf.Page) -> None:
        self.page = page
        self.words = [Word(*w[:5]) for w in page.get_text("words")]
        self.text = page.get_text()
        self.spans = [
            Span(
                span["bbox"][0],
                span["origin"][1],
                span["size"],
                span["text"],
                (span["bbox"][1] + span["bbox"][3]) / 2,
                (span["bbox"][0] + span["bbox"][2]) / 2,
            )
            for block in page.get_text("dict")["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
            if span["text"].strip()
        ]
        self.vertical: list[tuple[float, float, float]] = []
        self.horizontal: list[tuple[float, float, float]] = []
        for drawing in page.get_drawings():
            for item in drawing["items"]:
                if item[0] != "l":
                    continue
                a, b = item[1], item[2]
                if abs(a.x - b.x) < 0.01:
                    self.vertical.append((a.x, min(a.y, b.y), max(a.y, b.y)))
                elif abs(a.y - b.y) < 0.01:
                    self.horizontal.append((a.y, min(a.x, b.x), max(a.x, b.x)))
        self.bands = self._bands()

    def _bands(self) -> list[Band]:
        ys = sorted({round(y, 1) for y, _, _ in self.horizontal})
        bands = []
        for top, bottom in zip(ys, ys[1:], strict=False):
            mid = (top + bottom) / 2
            edges = sorted({round(x, 1) for x, y0, y1 in self.vertical if y0 <= mid <= y1})
            if len(edges) < 2:
                continue  # the gap between two tables
            cells = [Cell(a, b) for a, b in zip(edges, edges[1:], strict=False)]
            for word in self.words:
                if top <= word.y_mid <= bottom:
                    next(c for c in cells if c.left <= word.x_mid <= c.right).words.append(word)
            for span in self.spans:
                if top <= span.y_mid <= bottom:
                    next(c for c in cells if c.left <= span.x_mid <= c.right).spans.append(span)
            bands.append(Band(top, bottom, cells))
        return bands


class Report:
    def __init__(self, content: bytes) -> None:
        assert content.startswith(b"%PDF-")
        self.doc = pymupdf.open(stream=content, filetype="pdf")
        self.sheets = [Sheet(page) for page in self.doc]
        self.text = "\n".join(sheet.text for sheet in self.sheets)
        self.bands = [band for sheet in self.sheets for band in sheet.bands]

    def body(self, titles: list[str]) -> list[Band]:
        """Bill rows only: not the repeated title rows, not the total row."""
        return [b for b in self.bands if len(b.cells) == len(titles) and b.texts != titles]

    def total(self) -> Band:
        return self.bands[-1]


def squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


def assert_tidy(content: bytes) -> Report:
    """What must hold for every PDF: on the paper, nothing cut, crossing or overlapping."""
    report = Report(content)
    assert not report.doc.is_repaired and not report.doc.needs_pass
    total = len(report.sheets)
    assert total >= 1
    for number, sheet in enumerate(report.sheets, start=1):
        # A4 landscape.
        assert abs(sheet.page.rect.width - 841.89) < 0.1
        assert abs(sheet.page.rect.height - 595.28) < 0.1
        assert f"Page {number} of {total}" in sheet.text
        assert "Printed on " in sheet.text
        width, height = sheet.page.rect.width, sheet.page.rect.height
        # Everything stays inside what any printer can print.
        for word in sheet.words:
            assert word.x0 >= MM_10 and word.x1 <= width - MM_10, word.text
            assert word.y0 >= MM_10 and word.y1 <= height - MM_10 + 3, word.text
        for x, y0, y1 in sheet.vertical:
            assert MM_10 <= x <= width - MM_10 and MM_10 <= y0 <= y1 <= height - MM_10
        for y, x0, x1 in sheet.horizontal:
            assert MM_10 <= x0 <= x1 <= width - MM_10 and MM_10 <= y <= height - MM_10
        # No word runs across a table line.
        for word in sheet.words:
            for x, y0, y1 in sheet.vertical:
                crosses = word.x0 + 0.3 < x < word.x1 - 0.3 and y0 <= word.y_mid <= y1
                assert not crosses, f"{word.text} crosses a column line"
            for y, x0, x1 in sheet.horizontal:
                crosses = word.y0 + 1.5 < y < word.y1 - 1.5 and x0 < word.x_mid < x1
                assert not crosses, f"{word.text} crosses a row line"
        # No two words sit on top of each other.
        words = sorted(sheet.words, key=lambda w: w.y0)
        for i, a in enumerate(words):
            for b in words[i + 1 :]:
                if b.y0 > a.y1 - 1:
                    break
                overlaps = a.x0 + 0.2 < b.x1 and b.x0 + 0.2 < a.x1
                assert not overlaps, f"{a.text} overlaps {b.text}"
        # Every word keeps its distance from the lines of its cell, and each row starts level.
        for band in sheet.bands:
            for cell in band.cells:
                for word in cell.words:
                    assert word.x0 >= cell.left + pdf.CELL_PADDING - 0.6, word.text
                    assert word.x1 <= cell.right - pdf.CELL_PADDING + 0.6, word.text
                    assert word.y0 >= band.top - 0.5 and word.y1 <= band.bottom + 0.5, word.text
            first_lines = [min(s.baseline for s in c.spans) for c in band.cells if c.spans]
            assert max(first_lines) - min(first_lines) < 0.3, "row isn't level"
    return report


def assert_aligned(report: Report, titles: list[str], text_columns: int = 3) -> None:
    """Numbers end exactly on the same line down each column, on every page."""
    rows = [b for b in report.bands if len(b.cells) == len(titles)]
    assert rows
    edges = {(c.left, c.right) for c in rows[0].cells}
    for band in rows:
        assert {(c.left, c.right) for c in band.cells} == edges, "columns moved between rows"
        for index, cell in enumerate(band.cells):
            if not cell.words:
                continue
            line_ends = {}
            for word in cell.words:
                key = round(word.y0)
                line_ends[key] = max(line_ends.get(key, 0), word.x1)
            line_starts = {}
            for word in cell.words:
                key = round(word.y0)
                line_starts[key] = min(line_starts.get(key, 9999), word.x0)
            if index < text_columns:
                for start in line_starts.values():
                    assert abs(start - (cell.left + pdf.CELL_PADDING)) < 0.3, cell.text
            else:
                for end in line_ends.values():
                    assert abs(end - (cell.right - pdf.CELL_PADDING)) < 0.3, cell.text
    total = report.bands[report.bands.index(rows[-1]) + 1]  # the total row of this table
    for k in range(1, len(titles) - text_columns + 1):
        end = max(w.x1 for w in total.cells[-k].words)
        assert abs(end - (total.cells[-k].right - pdf.CELL_PADDING)) < 0.3


# --- The checks themselves ----------------------------------------------------------------


def _bad_pdf(draw) -> bytes:
    """A hand-drawn page with the footer in place and one thing wrong."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=pdf.PAGE)
    canvas.setFont(pdf.FONT, 8)
    canvas.drawString(pdf.MARGIN, pdf.MARGIN, "Printed on 03/11/2026")
    canvas.drawRightString(pdf.PAGE[0] - pdf.MARGIN, pdf.MARGIN, "Page 1 of 1")
    canvas.setFont(pdf.FONT, 10)
    draw(canvas)
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def _cut_at_the_right_edge(canvas: Canvas) -> None:
    canvas.drawString(pdf.PAGE[0] - 40, 300, "CUT-OFF-COMPANY-NAME")


def _too_close_to_the_left_edge(canvas: Canvas) -> None:
    canvas.drawString(5, 300, "Name")


def _across_a_column_line(canvas: Canvas) -> None:
    canvas.line(200, 250, 200, 350)
    canvas.drawString(150, 300, "NAME-ACROSS-THE-COLUMN-LINE")


def _across_a_row_line(canvas: Canvas) -> None:
    canvas.line(100, 303, 500, 303)
    canvas.drawString(150, 300, "Name")


def _words_on_top_of_each_other(canvas: Canvas) -> None:
    canvas.drawString(150, 300, "First")
    canvas.drawString(160, 300, "Second")


def _line_off_the_paper(canvas: Canvas) -> None:
    canvas.line(5, 300, 500, 300)


@pytest.mark.parametrize(
    "draw",
    [
        _cut_at_the_right_edge,
        _too_close_to_the_left_edge,
        _across_a_column_line,
        _across_a_row_line,
        _words_on_top_of_each_other,
        _line_off_the_paper,
    ],
)
def test_the_checks_notice_a_bad_page(draw) -> None:
    with pytest.raises(AssertionError):
        assert_tidy(_bad_pdf(draw))


def test_the_checks_accept_a_good_page() -> None:
    assert_tidy(_bad_pdf(lambda canvas: canvas.drawString(150, 300, "Name")))


def test_the_checks_notice_a_wrong_page_size() -> None:
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=A4)  # standing up, not landscape
    canvas.drawString(100, 100, "Page 1 of 1 Printed on 03/11/2026")
    canvas.showPage()
    canvas.save()
    with pytest.raises(AssertionError):
        assert_tidy(buffer.getvalue())


# --- Amounts in Indian style --------------------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        ("0", "0.00"),
        ("0.5", "0.50"),
        ("7", "7.00"),
        ("999", "999.00"),
        ("999.99", "999.99"),
        ("1000", "1,000.00"),
        ("12345.6", "12,345.60"),
        ("99999.99", "99,999.99"),
        ("100000", "1,00,000.00"),
        ("344265", "3,44,265.00"),
        ("2950000", "29,50,000.00"),
        ("10000000", "1,00,00,000.00"),
        ("123456789.12", "12,34,56,789.12"),
        ("999999999999.99", "9,99,99,99,99,999.99"),
        ("-1500", "-1,500.00"),
        ("-0.5", "-0.50"),
    ],
)
def test_money_in_indian_style(amount: str, text: str) -> None:
    assert pdf.money(D(amount)) == text


# --- Sales register: what it says ---------------------------------------------------------


def test_every_value_is_in_its_own_column() -> None:
    rows = [
        sale(64, "M/S.Sample Traders", GSTIN_A, day=date(2026, 10, 1)),
        sale(65, "Example Packaging", GSTIN_B, taxable="40000.50", igst="7200.09", balance="100"),
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert report.bands[0].texts == SALES_TITLES
    assert report.bands[1].texts == [
        "064",
        "01/10/2026",
        f"M/S.Sample Traders GST No: {GSTIN_A}",
        "25,000.00",
        "2,250.00",
        "2,250.00",
        "0.00",
        "4,500.00",
        "29,500.00",
        "—",
    ]
    assert report.bands[2].texts == [
        "065",
        "01/10/2026",
        f"Example Packaging GST No: {GSTIN_B}",
        "40,000.50",
        "0.00",
        "0.00",
        "7,200.09",
        "7,200.09",
        "47,200.59",
        "100.00",
    ]


def test_gst_number_sits_just_below_the_company_name() -> None:
    report = assert_tidy(pdf.sales_register([sale()], HEADING))
    company = report.bands[1].cells[2]
    assert company.lines == ["M/S.Sample Traders", f"GST No: {GSTIN_A}"]
    name, number = sorted(company.spans, key=lambda s: s.baseline)
    assert number.baseline > name.baseline
    assert abs(number.x0 - name.x0) < 0.3


def test_a_bill_without_a_gst_number_says_so() -> None:
    report = assert_tidy(pdf.sales_register([sale(gstin="")], HEADING))
    assert report.bands[1].cells[2].lines == ["M/S.Sample Traders", "No GST no."]


def test_total_gst_of_each_bill_and_of_the_month() -> None:
    rows = [
        sale(1, taxable="25000", cgst="2250", sgst="2250"),
        sale(2, taxable="25000", igst="4500"),
        sale(3, taxable="1234.50", cgst="111.11", sgst="111.11"),
        sale(4, taxable="999.99", igst="180"),
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert [b.cells[7].text for b in report.body(SALES_TITLES)] == [
        "4,500.00",
        "4,500.00",
        "222.22",
        "180.00",
    ]
    assert report.total().texts == [
        "4 bills",
        "52,234.49",
        "2,361.11",
        "2,361.11",
        "4,680.00",
        "9,402.22",
        "61,636.71",
        "0.00",
    ]


def test_a_cancelled_bill_is_marked_and_not_counted() -> None:
    rows = [
        sale(1),
        sale(2, taxable="50000", cgst="4500", balance="59000", cancelled=True),
        sale(3),
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert report.bands[2].cells[2].lines == [
        "M/S.Sample Traders",
        f"GST No: {GSTIN_A} (Cancelled)",
    ]
    assert report.total().texts == [
        "2 bills (cancelled not counted)",
        "50,000.00",
        "4,500.00",
        "4,500.00",
        "0.00",
        "9,000.00",
        "59,000.00",
        "0.00",
    ]


def test_only_cancelled_bills_add_up_to_nothing() -> None:
    report = assert_tidy(pdf.sales_register([sale(cancelled=True)], HEADING))
    assert report.total().cells[0].text == "0 bills (cancelled not counted)"
    assert report.total().texts[1:] == ["0.00"] * 7


def test_one_bill_says_bill_not_bills() -> None:
    report = assert_tidy(pdf.sales_register([sale()], HEADING))
    assert report.total().cells[0].text == "1 bill"


def test_heading_says_whose_report_it_is() -> None:
    report = assert_tidy(pdf.sales_register([sale()], HEADING))
    for text in (
        "Demo Enterprises",
        f"GSTIN: {HEADING.business_gstin}",
        "Sales register",
        "Period: October 2026 (01/10/2026 to 31/10/2026)",
        "Printed on 03/11/2026",
        "Page 1 of 1",
    ):
        assert text in report.text
    assert report.doc.metadata["title"] == "Sales register October 2026 (01/10/2026 to 31/10/2026)"
    assert report.doc.metadata["author"] == "Demo Enterprises"


def test_the_search_is_named_in_the_heading() -> None:
    heading = pdf.Heading(**{**HEADING.__dict__, "search": "packaging"})
    report = assert_tidy(pdf.sales_register([sale()], heading))
    assert "Only bills matching: packaging" in report.text


def test_no_bills_says_so() -> None:
    report = assert_tidy(pdf.sales_register([], HEADING))
    assert len(report.sheets) == 1
    assert "No sales bills in October 2026" in report.text
    assert not report.bands


def test_no_bills_for_a_search_says_so() -> None:
    heading = pdf.Heading(**{**HEADING.__dict__, "search": "nothing like this"})
    report = assert_tidy(pdf.sales_register([], heading))
    assert "matching “nothing like this”" in report.text


# --- Nothing cut off: long names ----------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "A VERY LONG MADE UP COMPANY NAME THAT GOES ON AND ON PRIVATE LIMITED, INDUSTRIAL ESTATE",
        "M/S. " + "WORD " * 23 + "END",
        "X" * 120,  # no spaces at all
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ-" * 4,
        "W" * 60 + " " + "M" * 60,  # the widest letters
        "i" * 120,  # the narrowest letters
        "A B C D E F G H I J K L M N O P Q R S T U V W X Y Z " * 2,
    ],
)
def test_a_long_company_name_is_complete(name: str) -> None:
    report = assert_tidy(pdf.sales_register([sale(1, name), sale(2)], HEADING))
    assert_aligned(report, SALES_TITLES)
    company = report.bands[1].cells[2]
    assert squeeze(company.text) == squeeze(name) + squeeze(f"GST No: {GSTIN_A}")
    assert company.lines[-1] == f"GST No: {GSTIN_A}", "the GST number stays on one line"
    # The amounts of the long row stay on one line, level with the top of the name.
    assert report.bands[1].cells[3].lines == ["25,000.00"]


@pytest.mark.parametrize("count", [1, 2, 5, 15])
def test_many_long_names_stay_complete(count: int) -> None:
    names = [f"MADE UP COMPANY NUMBER {i} " + "VERY LONG NAME " * 6 for i in range(count)]
    rows = [sale(i + 1, name) for i, name in enumerate(names)]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert_aligned(report, SALES_TITLES)
    body = report.body(SALES_TITLES)
    assert [squeeze(b.cells[2].text) for b in body] == [
        squeeze(n) + squeeze(f"GST No: {GSTIN_A}") for n in names
    ]


@pytest.mark.parametrize(
    "name",
    [
        "A & B Traders",
        "A&B Traders",
        'Tom\'s "Best" Works',
        "50% Metal Works",
        "<b>Not bold</b> Works",
        "x<y>z Traders",
        "Line<br/>Break Traders",
        "a&amp;b Traders",
        "Works (P) Ltd., [Unit-2] #4 {North} @Chennai",
        "M/S.X-Y_Z;Works:Unit=1+2*3",
        "Café Ünited Traders",
        "Traders — North – South",
    ],
)
def test_special_letters_in_a_name_print_as_typed(name: str) -> None:
    report = assert_tidy(pdf.sales_register([sale(1, name)], HEADING))
    assert report.bands[1].cells[2].lines == [name, f"GST No: {GSTIN_A}"]


@pytest.mark.parametrize(
    "name",
    [
        "தமிழ் Traders",  # Tamil: this font has no such letters, but the bill must still print
        "हिन्दी Traders",
        "Emoji 😀 Traders",
        "Tab\tTraders",
        "Non\xa0breaking Traders",
        "Control\x0bTraders",
        " Spaces   around ",
    ],
)
def test_unusual_letters_never_stop_the_pdf(name: str) -> None:
    report = assert_tidy(pdf.sales_register([sale(1, name), sale(2)], HEADING))
    assert f"GST No: {GSTIN_A}" in report.bands[1].cells[2].text
    assert report.body(SALES_TITLES)[1].cells[0].text == "002"


def test_a_long_business_name_and_search_stay_above_the_table() -> None:
    heading = pdf.Heading(
        business_name="A VERY LONG MADE UP BUSINESS NAME " * 5,
        business_gstin=make_gstin("33ABCDE1234F1Z"),
        title="Sales register",
        period="01/10/2026 to 31/10/2026",
        printed_on=date(2026, 11, 3),
        search="searching for something rather long & <odd> " * 4,
    )
    report = assert_tidy(pdf.sales_register([sale(i + 1) for i in range(40)], heading))
    for sheet in report.sheets:
        table_top = min(y for y, _, _ in sheet.horizontal)
        above = [w for w in sheet.words if w.y1 <= table_top]
        assert squeeze("Sales register") in squeeze(" ".join(w.text for w in above))
        assert squeeze(heading.business_name) in squeeze(sheet.text)
        assert squeeze(heading.search) in squeeze(sheet.text)
        assert sheet.bands[0].texts == SALES_TITLES


# --- Nothing cut off: big amounts ---------------------------------------------------------


@pytest.mark.parametrize(
    "amount",
    ["1", "999.99", "99999.99", "1234567.89", "99999999.99", "999999999.99", "999999999999.99"],
)
@pytest.mark.parametrize("count", [1, 12])
def test_every_amount_stays_whole_on_one_line(amount: str, count: int) -> None:
    value = D(amount)
    rows = [
        sale(i + 1, taxable=value, cgst=value, sgst=value, igst=value, total=value, balance=value)
        for i in range(count)
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert_aligned(report, SALES_TITLES)
    for band in report.body(SALES_TITLES):
        for index in (3, 4, 5, 6, 9):
            assert band.cells[index].lines == [pdf.money(value)]
        assert band.cells[7].lines == [pdf.money(value * 3)]
        assert band.cells[2].lines[-1] == f"GST No: {GSTIN_A}"
    for index, amount_total in enumerate(
        [value, value, value, value, value * 3, value, value], start=1
    ):
        assert report.total().cells[index].lines == [pdf.money(amount_total * count)]


def _body_size(report: Report) -> float:
    return min(s.size for band in report.bands for cell in band.cells for s in cell.spans)


def test_usual_bills_print_large() -> None:
    rows = [sale(i + 1, taxable="60000", cgst="5400", balance="70800") for i in range(30)]
    assert _body_size(assert_tidy(pdf.sales_register(rows, HEADING))) >= 9


def test_crores_still_print_readable() -> None:
    rows = [
        sale(i + 1, taxable="12345678.90", cgst="1111111.11", balance="14567890.12")
        for i in range(40)
    ]
    assert _body_size(assert_tidy(pdf.sales_register(rows, HEADING))) >= 8


def test_text_only_shrinks_as_far_as_needed() -> None:
    small = pdf.sales_register([sale(taxable="100", cgst="9", balance="118")], HEADING)
    huge_value = D("999999999999.99")
    huge = pdf.sales_register(
        [sale(taxable=huge_value, cgst=huge_value, igst=huge_value, total=huge_value)],
        HEADING,
    )
    assert _body_size(Report(small)) == pdf.SIZES[0]
    assert _body_size(Report(huge)) < pdf.SIZES[0]
    assert _body_size(Report(huge)) >= 5


# --- Paper: margins, fonts, page breaks ---------------------------------------------------


def test_fonts_travel_inside_the_pdf() -> None:
    report = Report(pdf.sales_register([sale()], HEADING))
    fonts = report.doc[0].get_fonts()
    assert fonts
    assert all(font[1] == "ttf" for font in fonts), fonts  # "n/a" would mean not embedded


def test_table_runs_from_margin_to_margin() -> None:
    report = Report(pdf.sales_register([sale()], HEADING))
    sheet = report.sheets[0]
    xs = [x for x, _, _ in sheet.vertical]
    assert abs(min(xs) - pdf.MARGIN) < 0.1
    assert abs(max(xs) - (sheet.page.rect.width - pdf.MARGIN)) < 0.1


@pytest.mark.parametrize("count", range(1, 51))
def test_every_page_break_is_clean(count: int) -> None:
    """Whatever the number of bills, wherever the page breaks fall."""
    rows = [
        sale(i + 1, f"MADE UP COMPANY {i + 1}", day=date(2026, 10, 1 + i % 28))
        for i in range(count)
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert_aligned(report, SALES_TITLES)
    for sheet in report.sheets:
        assert sheet.bands[0].texts == SALES_TITLES, "each page starts with the column titles"
    assert [b.cells[0].text for b in report.body(SALES_TITLES)] == [
        f"{i + 1:03d}" for i in range(count)
    ]
    # The total comes once, at the very end, and never alone on its page.
    assert sum("bills" in b.texts[0] or "bill" == b.texts[0][-4:] for b in report.bands) == 1
    last = report.sheets[-1].bands
    assert last[-1].texts[0] == (f"{count} bill{'' if count == 1 else 's'}")
    assert len(last) >= 3, "the last page has at least one bill above the total"


def test_a_row_never_breaks_across_two_pages() -> None:
    name = "MADE UP COMPANY WITH A LONG NAME " * 3
    rows = [sale(i + 1, name) for i in range(60)]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert len(report.sheets) > 1
    for band in report.body(SALES_TITLES):
        assert squeeze(band.cells[2].text) == squeeze(name) + squeeze(f"GST No: {GSTIN_A}")


def test_pages_line_up_with_each_other() -> None:
    rows = [sale(i + 1) for i in range(60)]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert len(report.sheets) > 2
    first = report.sheets[0].bands[0]
    for sheet in report.sheets[1:]:
        title_row = sheet.bands[0]
        assert [(c.left, c.right) for c in title_row.cells] == [
            (c.left, c.right) for c in first.cells
        ]
        assert abs(title_row.top - first.top) < 0.1


def test_a_whole_year_of_bills() -> None:
    start = date(2026, 4, 1)
    rows = [
        sale(
            i + 1,
            f"MADE UP COMPANY NUMBER {i % 15} PVT LTD.,",
            make_gstin(f"33PQRST{6000 + i}K1Z") if i % 7 else "",
            day=start + timedelta(days=i * 3),
            taxable=D(10000 + i * 137),
            cgst=D(900 + i),
            cancelled=i % 50 == 49,
        )
        for i in range(120)
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert_aligned(report, SALES_TITLES)
    assert len(report.body(SALES_TITLES)) == 120
    counted = [r for r in rows if not r.cancelled]
    gst = sum((r.cgst + r.sgst + r.igst for r in counted), D("0"))
    assert report.total().cells[5].text == pdf.money(gst)


def test_a_thousand_and_more_bills_do_not_take_too_long() -> None:
    rows = [sale(i % 999 + 1, f"MADE UP COMPANY {i}") for i in range(1500)]
    started = time.perf_counter()
    content = pdf.sales_register(rows, HEADING)
    assert time.perf_counter() - started < 60
    report = Report(content)
    assert len(report.body(SALES_TITLES)) == 1500
    assert len(report.sheets) > 50


# --- Purchase register --------------------------------------------------------------------


def test_purchase_columns() -> None:
    rows = [
        purchase("P1", "Sample Steel Mart", GSTIN_A),
        purchase("P2", "Other Supplier", "", taxable="50000", igst="9000", other="250.50"),
        purchase("P3", "Third Supplier", GSTIN_B, other="-0.50", balance="118"),
    ]
    report = assert_tidy(pdf.purchase_register(rows, [], PURCHASE_HEADING))
    assert_aligned(report, PURCHASE_TITLES)
    assert report.bands[0].texts == PURCHASE_TITLES
    assert report.bands[1].texts == [
        "01/10/2026",
        f"Sample Steel Mart GST No: {GSTIN_A}",
        "P1",
        "10,000.00",
        "900.00",
        "900.00",
        "0.00",
        "1,800.00",
        "—",
        "11,800.00",
        "—",
    ]
    assert report.bands[2].cells[1].lines == ["Other Supplier", "No GST no."]
    assert report.bands[2].cells[8].text == "250.50"
    assert report.bands[3].cells[8].text == "-0.50"
    assert report.total().texts == [
        "3 bills",
        "70,000.00",
        "1,800.00",
        "1,800.00",
        "9,000.00",
        "12,600.00",
        "250.00",
        "82,850.00",
        "118.00",
    ]


@pytest.mark.parametrize(
    "number",
    [
        "A",
        "INV/2026-27/000123",
        "INV-2026-27-000123456789-UNIT-2-NORTH",
        "X" * 40,
        "INV 2026 27 000123 UNIT 2 NORTH BRANCH",
    ],
)
def test_a_long_supplier_bill_number_is_complete(number: str) -> None:
    rows = [purchase(number), purchase("P2")]
    report = assert_tidy(pdf.purchase_register(rows, [], PURCHASE_HEADING))
    assert squeeze(report.bands[1].cells[2].text) == squeeze(number)
    for sheet in report.sheets:
        assert sheet.bands[0].texts == PURCHASE_TITLES


def test_a_long_supplier_name_is_complete() -> None:
    name = "A VERY LONG MADE UP SUPPLIER NAME THAT GOES ON PRIVATE LIMITED " * 2
    report = assert_tidy(pdf.purchase_register([purchase("P1", name)], [], PURCHASE_HEADING))
    assert squeeze(report.bands[1].cells[1].text) == squeeze(name) + squeeze(f"GST No: {GSTIN_A}")
    assert report.bands[1].cells[1].lines[-1] == f"GST No: {GSTIN_A}"


def test_gst_only_entries_come_below_the_bills() -> None:
    entries = [GstOnly(note="Paper bill & receipt"), GstOnly(date(2026, 10, 20), D("200.50"), "")]
    report = assert_tidy(pdf.purchase_register([purchase()], entries, PURCHASE_HEADING))
    assert "GST-only entries" in report.text
    bands = report.bands
    assert bands[-4].texts == ["Date", "Note", "GST"]
    assert bands[-3].texts == ["14/10/2026", "Paper bill & receipt", "1,800.00"]
    assert bands[-2].texts == ["20/10/2026", "", "200.50"]
    assert bands[-1].texts == ["2 entries", "2,000.50"]
    # Above them, the bills' own total does not include them.
    assert bands[2].texts[5] == "1,800.00"


def test_one_gst_only_entry_says_entry() -> None:
    report = assert_tidy(pdf.purchase_register([], [GstOnly()], PURCHASE_HEADING))
    assert report.bands[-1].texts == ["1 entry", "1,800.00"]
    assert "No purchase bills in October 2026" in report.text


def test_a_long_gst_only_note_is_complete() -> None:
    note = "A LONG NOTE ABOUT A MADE UP PAPER BILL " * 5
    report = assert_tidy(pdf.purchase_register([], [GstOnly(note=note)], PURCHASE_HEADING))
    assert squeeze(report.bands[1].cells[1].text) == squeeze(note)


@pytest.mark.parametrize("bills", [0, 1, 10, 13, 14, 15, 16, 17, 18, 30])
@pytest.mark.parametrize("entries", [1, 3, 25, 60])
def test_gst_only_entries_across_page_breaks(bills: int, entries: int) -> None:
    rows = [purchase(f"P{i}") for i in range(bills)]
    notes = [GstOnly(note=f"Made up note {i}") for i in range(entries)]
    report = assert_tidy(pdf.purchase_register(rows, notes, PURCHASE_HEADING))
    found = [b for b in report.bands if len(b.cells) == 3 and b.texts != ["Date", "Note", "GST"]]
    assert [b.texts[1] for b in found] == [f"Made up note {i}" for i in range(entries)]
    for sheet in report.sheets:
        lines = sheet.text.splitlines()
        if "GST-only entries (counted on the GST page, not in the table above)" in lines:
            # The title has its table right below it, on the same page.
            assert any(b.texts == ["Date", "Note", "GST"] for b in sheet.bands)
    assert report.bands[-1].texts[0] == f"{entries} entr{'y' if entries == 1 else 'ies'}"


def test_gst_only_title_is_never_left_alone_at_a_page_bottom() -> None:
    """Long names change the bills' height, so the title lands at every height on the page."""
    title = "GST-only entries (counted on the GST page, not in the table above)"
    long_name = "A MADE UP SUPPLIER WITH A LONG NAME " * 6
    for bills in range(8, 17):
        for long_rows in range(bills):
            rows = [
                purchase(f"P{i}", long_name if i < long_rows else "Short name")
                for i in range(bills)
            ]
            report = assert_tidy(pdf.purchase_register(rows, [GstOnly()], PURCHASE_HEADING))
            sheet = next(s for s in report.sheets if title in s.text.replace("\n", " "))
            y = max(w.y1 for w in sheet.words if w.text == "GST-only")
            below = [b for b in sheet.bands if b.top >= y]
            assert [b.texts for b in below[:3]] == [
                ["Date", "Note", "GST"],
                ["14/10/2026", "Paper bill from a made-up shop", "1,800.00"],
                ["1 entry", "1,800.00"],
            ]


def test_no_purchases_at_all() -> None:
    report = assert_tidy(pdf.purchase_register([], [], PURCHASE_HEADING))
    assert "No purchase bills in October 2026" in report.text


# --- Random bills: whatever the data, the same promises hold ------------------------------


def _random_name(rng: random.Random) -> str:
    length = rng.choice([1, 5, 12, 25, 40, 60, 90, 120])
    kind = rng.choice(["words", "words", "words", "solid", "odd"])
    if kind == "solid":
        return "".join(rng.choices(string.ascii_uppercase + string.digits, k=length))
    letters = string.ascii_letters + (" &<>'\"%/.,-()" if kind == "odd" else "")
    words = []
    while sum(len(w) + 1 for w in words) < length:
        words.append("".join(rng.choices(letters, k=rng.randint(1, 14))))
    return " ".join(words)[:length].strip() or "X"


def _random_amount(rng: random.Random, top: int = 12) -> D:
    digits = rng.randint(0, top)
    return D(rng.randint(0, 10**digits)) + D(rng.randint(0, 99)) / 100


def _random_gstin(rng: random.Random) -> str:
    return rng.choice(["", make_gstin("33PQRST6789K1Z"), make_gstin("29LMNOP4321Q1Z")])


def _random_day(rng: random.Random) -> date:
    return date(2026, 4, 1) + timedelta(days=rng.randint(0, 364))


@pytest.mark.parametrize("seed", range(60))
def test_random_sales_registers(seed: int) -> None:
    rng = random.Random(seed)
    top = rng.choice([5, 7, 9, 12])
    count = rng.choice([1, 2, 3, 8, 14, 15, 16, 17, 30, 60])
    rows = [
        sale(
            i + 1,
            _random_name(rng),
            _random_gstin(rng),
            taxable=_random_amount(rng, top),
            cgst=_random_amount(rng, top),
            sgst=_random_amount(rng, top),
            igst=_random_amount(rng, top),
            total=_random_amount(rng, top),
            balance=_random_amount(rng, top),
            cancelled=rng.random() < 0.1,
            day=_random_day(rng),
        )
        for i in range(count)
    ]
    report = assert_tidy(pdf.sales_register(rows, HEADING))
    assert_aligned(report, SALES_TITLES)
    body = report.body(SALES_TITLES)
    assert [b.cells[0].text for b in body] == [r.number_text for r in rows]
    for band, row in zip(body, rows, strict=True):
        expected = pdf._gst_line(row.company_gstin)
        assert squeeze(band.cells[2].text).startswith(squeeze(row.company_name))
        assert expected in band.cells[2].lines[-1], "the GST number stays on one line"
        assert band.cells[3].lines == [pdf.money(row.taxable)]
        assert band.cells[7].lines == [pdf.money(row.cgst + row.sgst + row.igst)]
    counted = [r for r in rows if not r.cancelled]
    assert report.total().cells[5].text == pdf.money(
        sum((r.cgst + r.sgst + r.igst for r in counted), D("0"))
    )


@pytest.mark.parametrize("seed", range(40))
def test_random_purchase_registers(seed: int) -> None:
    rng = random.Random(1000 + seed)
    top = rng.choice([5, 7, 9, 12])
    rows = [
        purchase(
            _random_name(rng)[:40],
            _random_name(rng),
            _random_gstin(rng),
            taxable=_random_amount(rng, top),
            cgst=_random_amount(rng, top),
            sgst=_random_amount(rng, top),
            igst=_random_amount(rng, top),
            other=_random_amount(rng, 5) * rng.choice([-1, 0, 1]),
            total=_random_amount(rng, top),
            balance=_random_amount(rng, top),
            day=_random_day(rng),
        )
        for _ in range(rng.choice([0, 1, 2, 8, 14, 15, 16, 30]))
    ]
    entries = [
        GstOnly(_random_day(rng), _random_amount(rng, top), _random_name(rng)[:200])
        for _ in range(rng.choice([0, 0, 1, 3, 20]))
    ]
    report = assert_tidy(pdf.purchase_register(rows, entries, PURCHASE_HEADING))
    body = [b for b in report.bands if len(b.cells) == 11 and b.texts != PURCHASE_TITLES]
    assert len(body) == len(rows)
    for band, row in zip(body, rows, strict=True):
        assert squeeze(band.cells[2].text) == squeeze(row.bill_number)
        assert band.cells[7].lines == [pdf.money(row.cgst + row.sgst + row.igst)]


# --- The download itself ------------------------------------------------------------------

OCTOBER = {"start": "2026-10-01", "end": "2026-10-31"}


@pytest.fixture
def bills(logged_in: TestClient) -> dict:
    tn = _company(logged_in, TN)
    ka = _company(logged_in, KA)
    first = _bill(logged_in, tn, bill_date="2026-10-05")  # 25000 + 2250 + 2250
    second = _bill(logged_in, ka, bill_date="2026-10-20")  # 25000 + 4500 IGST
    cancelled = _bill(logged_in, tn, bill_date="2026-10-21")
    assert logged_in.post(f"/api/bills/{cancelled['id']}/cancel").status_code == 200
    _bill(logged_in, tn, bill_date="2026-09-30")  # the month before
    _bill(logged_in, tn, bill_date="2026-11-01")  # the month after
    _pay(logged_in, first["id"], "2026-10-24", "29500")
    return {"tn": tn, "ka": ka, "first": first, "second": second}


def _download(client: TestClient, kind: str = "sales", **params) -> tuple[Report, str]:
    response = client.get(f"/api/reports/{kind}/pdf", params={**OCTOBER, **params})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    return assert_tidy(response.content), response.headers["content-disposition"]


def test_download_needs_login(client: TestClient) -> None:
    assert client.get("/api/reports/sales/pdf", params=OCTOBER).status_code == 401
    assert client.get("/api/reports/purchases/pdf", params=OCTOBER).status_code == 401


@pytest.mark.parametrize("kind", ["sales", "purchases"])
def test_download_refuses_a_wrong_period(logged_in: TestClient, kind: str) -> None:
    url = f"/api/reports/{kind}/pdf"
    assert (
        logged_in.get(url, params={"start": "2026-10-31", "end": "2026-10-01"}).status_code == 422
    )
    assert (
        logged_in.get(url, params={"start": "2010-01-01", "end": "2026-10-01"}).status_code == 422
    )
    assert logged_in.get(url, params={"start": "oops", "end": "2026-10-01"}).status_code == 422
    assert logged_in.get(url, params={**OCTOBER, "search": "x" * 201}).status_code == 422


@pytest.mark.parametrize(
    ("start", "end", "name", "period"),
    [
        ("2026-10-01", "2026-10-31", "October 2026", "October 2026 (01/10/2026 to 31/10/2026)"),
        ("2024-02-01", "2024-02-29", "February 2024", "February 2024 (01/02/2024 to 29/02/2024)"),
        ("2026-04-01", "2027-03-31", "2026-27", "2026-27 (01/04/2026 to 31/03/2027)"),
        ("2026-10-05", "2026-10-20", "05-10-2026 to 20-10-2026", "05/10/2026 to 20/10/2026"),
        ("2026-10-01", "2026-10-30", "01-10-2026 to 30-10-2026", "01/10/2026 to 30/10/2026"),
        ("2026-04-01", "2028-03-31", "01-04-2026 to 31-03-2028", "01/04/2026 to 31/03/2028"),
    ],
)
@pytest.mark.parametrize(("kind", "title"), [("sales", "Sales"), ("purchases", "Purchase")])
def test_file_name_and_period(
    logged_in: TestClient, kind: str, title: str, start: str, end: str, name: str, period: str
) -> None:
    report, disposition = _download(logged_in, kind, start=start, end=end)
    assert disposition == f'attachment; filename="{title} register {name}.pdf"'
    assert f"Period: {period}" in report.text


def test_download_lists_the_period_as_on_the_page(logged_in: TestClient, bills: dict) -> None:
    report, _ = _download(logged_in)
    assert "Demo Enterprises" in report.text
    body = report.body(SALES_TITLES)
    screen = logged_in.get("/api/reports/sales", params=OCTOBER).json()
    assert [b.cells[0].text for b in body] == [r["number_text"] for r in screen]
    assert [b.cells[1].text for b in body] == ["05/10/2026", "20/10/2026", "21/10/2026"]
    assert body[0].cells[3].text == "25,000.00" and body[0].cells[9].text == "—"
    assert body[1].cells[6].text == "4,500.00" and body[1].cells[9].text == "29,500.00"
    assert "(Cancelled)" in body[2].cells[2].text
    assert report.total().texts == [
        "2 bills (cancelled not counted)",
        "50,000.00",
        "2,250.00",
        "2,250.00",
        "4,500.00",
        "9,000.00",
        "59,000.00",
        "29,500.00",
    ]


def test_month_total_matches_the_gst_page(logged_in: TestClient, bills: dict) -> None:
    report, _ = _download(logged_in)
    months = logged_in.get("/api/reports/gst", params={"fy": 2026}).json()["months"]
    october = next(m for m in months if m["month"] == "2026-10")
    assert report.total().cells[5].text == pdf.money(D(october["sales_gst"]))


def test_bills_dated_in_the_future_are_listed(logged_in: TestClient) -> None:
    tn = _company(logged_in, TN)
    day = date.today() + timedelta(days=200)
    _bill(logged_in, tn, bill_date=day.isoformat())
    report, _ = _download(logged_in, start=day.isoformat(), end=day.isoformat())
    assert [b.cells[1].text for b in report.body(SALES_TITLES)] == [f"{day:%d/%m/%Y}"]


@pytest.mark.parametrize(
    ("search", "numbers"),
    [
        ("", ["001", "002", "003"]),
        ("  ", ["001", "002", "003"]),
        ("001", ["001"]),
        ("sample", ["001", "003"]),
        ("SAMPLE", ["001", "003"]),
        ("  sample  ", ["001", "003"]),
        ("example packaging", ["002"]),
        ("29LMNOP", ["002"]),
        ("29lmnop", ["002"]),
        ("no such company", []),
    ],
)
def test_search_finds_the_same_as_the_page(
    logged_in: TestClient, bills: dict, search: str, numbers: list[str]
) -> None:
    report, _ = _download(logged_in, search=search)
    assert [b.cells[0].text for b in report.body(SALES_TITLES)] == numbers
    term = search.strip().lower()
    screen = logged_in.get("/api/reports/sales", params=OCTOBER).json()
    assert numbers == [
        r["number_text"]
        for r in screen
        if not term
        or any(term in r[k].lower() for k in ("number_text", "company_name", "company_gstin"))
    ]
    if search.strip():
        assert f"Only bills matching: {search.strip()}" in report.text
    if not numbers:
        assert f"matching “{search.strip()}”" in report.text


def test_gst_number_added_to_a_company_later_shows_on_old_bills(logged_in: TestClient) -> None:
    """The bill stays as it was saved; only the report shows the number."""
    details = {**TN, "gstin": ""}
    company = _company(logged_in, details)
    bill = _bill(logged_in, company, bill_date="2026-10-05")
    assert logged_in.get("/api/reports/sales", params=OCTOBER).json()[0]["company_gstin"] == ""
    report, _ = _download(logged_in)
    assert report.bands[1].cells[2].lines[-1] == "No GST no."

    updated = logged_in.put(f"/api/companies/{company}", json=details | {"gstin": TN["gstin"]})
    assert updated.status_code == 200, updated.text

    row = logged_in.get("/api/reports/sales", params=OCTOBER).json()[0]
    assert row["company_gstin"] == TN["gstin"]
    report, _ = _download(logged_in)
    assert report.bands[1].cells[2].lines[-1] == f"GST No: {TN['gstin']}"
    report, _ = _download(logged_in, search=TN["gstin"][:8])
    assert len(report.body(SALES_TITLES)) == 1
    assert logged_in.get(f"/api/bills/{bill['id']}").json()["company_gstin"] == ""


def test_a_bill_keeps_the_gst_number_it_was_saved_with(logged_in: TestClient) -> None:
    company = _company(logged_in, TN)
    _bill(logged_in, company, bill_date="2026-10-05")
    new_number = make_gstin("33ZZZZZ1111Z1Z")
    updated = logged_in.put(f"/api/companies/{company}", json=TN | {"gstin": new_number})
    assert updated.status_code == 200, updated.text
    row = logged_in.get("/api/reports/sales", params=OCTOBER).json()[0]
    assert row["company_gstin"] == TN["gstin"]


def test_a_supplier_number_added_later_shows_too(logged_in: TestClient) -> None:
    details = {**TN, "name": "Sample Steel Mart", "gstin": ""}
    steel = _supplier(logged_in, details)
    _purchase(logged_in, steel, "P1", "2026-10-05", taxable="10000", cgst="900", sgst="900")
    report, _ = _download(logged_in, "purchases")
    assert report.bands[1].cells[1].lines[-1] == "No GST no."
    updated = logged_in.put(f"/api/suppliers/{steel}", json=details | {"gstin": TN["gstin"]})
    assert updated.status_code == 200, updated.text
    report, _ = _download(logged_in, "purchases")
    assert report.bands[1].cells[1].lines[-1] == f"GST No: {TN['gstin']}"


def test_purchase_download_with_gst_only_entries(logged_in: TestClient) -> None:
    steel = _supplier(logged_in, {**TN, "name": "Sample Steel Mart"})
    other = _supplier(logged_in, {**KA, "name": "Other Supplier"})
    _purchase(logged_in, steel, "P1", "2026-10-05", taxable="10000", cgst="900", sgst="900")
    _purchase(logged_in, other, "P2", "2026-10-06", taxable="50000", igst="9000")
    _purchase(logged_in, other, "P3", "2026-09-30", taxable="50000", igst="9000")
    for day, amount, note in (
        ("2026-10-20", "1800", "Second paper bill"),
        ("2026-10-14", "200.50", "First paper bill"),
        ("2026-09-14", "999", "The month before"),
    ):
        response = logged_in.post(
            "/api/purchase-gst", json={"entry_date": day, "amount": amount, "note": note}
        )
        assert response.status_code == 201, response.text

    report, _ = _download(logged_in, "purchases")
    assert [b.texts[2] for b in report.body(PURCHASE_TITLES)] == ["P1", "P2"]
    assert report.bands[3].texts == [
        "2 bills",
        "60,000.00",
        "900.00",
        "900.00",
        "9,000.00",
        "10,800.00",
        "0.00",
        "70,800.00",
        "70,800.00",
    ]
    assert report.bands[-3].texts == ["14/10/2026", "First paper bill", "200.50"]
    assert report.bands[-2].texts == ["20/10/2026", "Second paper bill", "1,800.00"]
    assert report.bands[-1].texts == ["2 entries", "2,000.50"]
    assert "The month before" not in report.text

    # A search narrows the bills; GST-only entries stay, as they do on the page.
    report, _ = _download(logged_in, "purchases", search="steel")
    assert [b.texts[2] for b in report.body(PURCHASE_TITLES)] == ["P1"]
    assert "First paper bill" in report.text


def test_only_gst_only_entries_in_the_period(logged_in: TestClient) -> None:
    response = logged_in.post(
        "/api/purchase-gst", json={"entry_date": "2026-10-20", "amount": "1800"}
    )
    assert response.status_code == 201, response.text
    report, _ = _download(logged_in, "purchases")
    assert "No purchase bills in October 2026" in report.text
    assert report.bands[-1].texts == ["1 entry", "1,800.00"]


def test_download_after_setup_with_no_bills(logged_in: TestClient) -> None:
    report, _ = _download(logged_in)
    assert "No sales bills in October 2026" in report.text
