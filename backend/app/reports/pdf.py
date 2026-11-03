"""The sales and purchase registers as a PDF to print: A4 landscape, nothing cut off.

Column widths are measured from the text itself. Every amount stays on one line, and the name
column takes the width that is left and wraps, so a long company name or a GST number is never
cut. Bigger numbers make the text smaller, only as far as needed to fit the page.
"""

import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    LongTable,
    PageTemplate,
    Paragraph,
    Spacer,
    TableStyle,
)

from app.purchases.models import PurchaseGstEntry
from app.reports.schemas import PurchaseRow, SalesRow

# Both come with ReportLab and are embedded in the PDF, so it prints the same on any PC.
FONT, BOLD = "Vera", "Vera-Bold"
pdfmetrics.registerFont(TTFont(FONT, "Vera.ttf"))
pdfmetrics.registerFont(TTFont(BOLD, "VeraBd.ttf"))

PAGE = landscape(A4)
# Printers can't reach the very edge of the paper; 12 mm is safe on all of them.
MARGIN = 12 * mm
TABLE_WIDTH = PAGE[0] - 2 * MARGIN
HEADER_GAP = 4 * mm
FOOTER_HEIGHT = 7 * mm

# Text sizes to try, largest first. The first size at which everything fits is used.
SIZES = [9.5, 9, 8.5, 8, 7.5, 7, 6.5, 6, 5.5, 5, 4.5, 4]
CELL_PADDING = 4
# Rounding inside the PDF library must not push a measured amount onto a second line.
FIT_MARGIN = 0.5
# The name column is at least this many letters wide, however big the numbers are.
MIN_NAME_LETTERS = 16
GRID_LINE = colors.HexColor("#8a8a8a")
HEADER_FILL = colors.HexColor("#e6e6e6")
TOTAL_FILL = colors.HexColor("#f0f0f0")
CANCELLED_TEXT = colors.HexColor("#6a6a6a")


@dataclass(frozen=True)
class Heading:
    business_name: str
    business_gstin: str
    title: str
    period: str
    printed_on: date
    search: str = ""


@dataclass(frozen=True)
class Column:
    title: str
    right: bool = False  # amounts: right-aligned, on one line
    bold: bool = False
    fills: bool = False  # takes the width the other columns leave, and wraps
    wrap_at: int | None = None  # at most this many letters wide, then wraps


@dataclass(frozen=True)
class Grid:
    """A table: its rows and the bottom total row, as plain text."""

    columns: Sequence[Column]
    rows: Sequence[Sequence[str | tuple[str, str]]]  # (name, line under the name) or text
    total_label: str
    total_span: int  # the label takes this many columns
    totals: Sequence[str]  # the columns after the label
    greyed: frozenset[int] = frozenset()  # rows shown fainter: cancelled bills


def money(amount: Decimal) -> str:
    """Indian grouping: 2950000 -> 29,50,000.00"""
    whole, _, paise = f"{abs(amount):.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{'-' if amount < 0 else ''}{whole}.{paise}"


def _money_or_dash(amount: Decimal) -> str:
    return money(amount) if amount else "—"


def _date(day: date) -> str:
    return f"{day:%d/%m/%Y}"


def _bills(count: int) -> str:
    return f"{count} bill{'' if count == 1 else 's'}"


def _gst_line(gstin: str) -> str:
    return f"GST No: {gstin}" if gstin else "No GST no."


def _width(text: str, font: str, size: float) -> float:
    return pdfmetrics.stringWidth(text, font, size)


def _lines(cell: str | tuple[str, str]) -> tuple[str, str]:
    return cell if isinstance(cell, tuple) else (cell, "")


def _widths_at(grid: Grid, size: float) -> list[float] | None:
    """Column widths that fill the table width at this text size; None if it doesn't fit."""
    pad = 2 * CELL_PADDING + FIT_MARGIN
    widths: list[float] = []
    for index, column in enumerate(grid.columns):
        if column.fills:
            widths.append(0)
            continue
        font = BOLD if column.bold else FONT
        cells = [_width(_lines(row[index])[0], font, size) for row in grid.rows]
        if column.wrap_at:
            limit = _width("0" * column.wrap_at, font, size)
            cells = [min(width, limit) for width in cells]
        needed = max([_width(column.title, BOLD, size), *cells])
        if index >= grid.total_span:
            needed = max(needed, _width(grid.totals[index - grid.total_span], BOLD, size))
        widths.append(needed + pad)

    fill = next(i for i, column in enumerate(grid.columns) if column.fills)
    # The line under a name (the GST number) has to fit on one line.
    least = max(
        [
            _width("M" * MIN_NAME_LETTERS, FONT, size),
            _width(grid.columns[fill].title, BOLD, size),
            *(_width(_lines(row[fill])[1], FONT, size) for row in grid.rows),
        ]
    )
    left = TABLE_WIDTH - sum(widths)
    if left < least + pad:
        return None
    widths[fill] = left
    return widths


def _fit(grid: Grid) -> tuple[float, list[float]]:
    for size in SIZES:
        widths = _widths_at(grid, size)
        if widths:
            return size, widths
    raise ValueError("These amounts are too large to fit on the page")


@lru_cache
def _style(
    size: float, right: bool = False, bold: bool = False, grey: bool = False
) -> ParagraphStyle:
    return ParagraphStyle(
        f"{size}-{right}-{bold}-{grey}",
        fontName=BOLD if bold else FONT,
        fontSize=size,
        leading=size * 1.25,
        alignment=TA_RIGHT if right else TA_LEFT,
        textColor=CANCELLED_TEXT if grey else colors.black,
        splitLongWords=1,  # a very long name without spaces wraps instead of running out
    )


def _table(grid: Grid) -> LongTable:
    size, widths = _fit(grid)
    data = [[Paragraph(escape(c.title), _style(size, c.right, True)) for c in grid.columns]]
    for number, row in enumerate(grid.rows):
        grey = number in grid.greyed
        cells = []
        for column, cell in zip(grid.columns, row, strict=True):
            name, under = _lines(cell)
            text = f"{escape(name)}<br/>{escape(under)}" if under else escape(name)
            cells.append(Paragraph(text, _style(size, column.right, column.bold, grey)))
        data.append(cells)
    label = Paragraph(escape(grid.total_label), _style(size, bold=True))
    amounts = [Paragraph(escape(a), _style(size, True, True)) for a in grid.totals]
    data.append([label, *[""] * (grid.total_span - 1), *amounts])

    # LongTable: tables of hundreds of bills are laid out one page at a time.
    table = LongTable(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT),
                ("GRID", (0, 0), (-1, -1), 0.5, GRID_LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_FILL),
                ("LEFTPADDING", (0, 0), (-1, -1), CELL_PADDING),
                ("RIGHTPADDING", (0, 0), (-1, -1), CELL_PADDING),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("SPAN", (0, -1), (grid.total_span - 1, -1)),
                ("BACKGROUND", (0, -1), (-1, -1), TOTAL_FILL),
                ("LINEABOVE", (0, -1), (-1, -1), 1, colors.black),
                # The total never sits alone at the top of a page.
                ("NOSPLIT", (0, -2), (-1, -1)),
            ]
        )
    )
    return table


def _heading_parts(heading: Heading) -> tuple[Paragraph, Paragraph, float]:
    """The business on the left, the report on the right, and the height they take."""
    left_lines = [f'<font name="{BOLD}" size="13">{escape(heading.business_name)}</font>']
    if heading.business_gstin:
        left_lines.append(f"GSTIN: {escape(heading.business_gstin)}")
    right_lines = [
        f'<font name="{BOLD}" size="13">{escape(heading.title)}</font>',
        f"Period: {escape(heading.period)}",
    ]
    if heading.search:
        right_lines.append(f"Only bills matching: {escape(heading.search)}")
    left = Paragraph("<br/>".join(left_lines), ParagraphStyle("left", parent=_style(9), leading=16))
    right = Paragraph(
        "<br/>".join(right_lines), ParagraphStyle("right", parent=_style(9, True), leading=16)
    )
    height = max(
        left.wrap(TABLE_WIDTH * 0.55, PAGE[1])[1],
        right.wrap(TABLE_WIDTH * 0.42, PAGE[1])[1],
    )
    return left, right, height


def _page_counting_canvas(printed_on: date) -> type[Canvas]:
    """A canvas that writes "Page 2 of 5" on each page, once the number of pages is known."""

    class PageCountingCanvas(Canvas):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self._saved_pages: list[dict] = []

        def showPage(self) -> None:
            self._saved_pages.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            for number, state in enumerate(self._saved_pages, start=1):
                self.__dict__.update(state)
                self.setFont(FONT, 8)
                self.setFillColor(colors.black)
                self.drawString(MARGIN, MARGIN, f"Printed on {_date(printed_on)}")
                self.drawRightString(
                    PAGE[0] - MARGIN, MARGIN, f"Page {number} of {len(self._saved_pages)}"
                )
                super().showPage()
            super().save()

    return PageCountingCanvas


def _build(heading: Heading, story: list) -> bytes:
    left, right, height = _heading_parts(heading)

    def on_page(canvas: Canvas, _doc: BaseDocTemplate) -> None:
        top = PAGE[1] - MARGIN
        for part, width, x in (
            (left, TABLE_WIDTH * 0.55, MARGIN),
            (right, TABLE_WIDTH * 0.42, MARGIN + TABLE_WIDTH * 0.58),
        ):
            _, used = part.wrap(width, height)
            part.drawOn(canvas, x, top - used)

    bottom = MARGIN + FOOTER_HEIGHT
    # No padding in the frame: the table starts exactly at the margin.
    frame = Frame(
        MARGIN,
        bottom,
        TABLE_WIDTH,
        PAGE[1] - MARGIN - height - HEADER_GAP - bottom,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=PAGE,
        title=f"{heading.title} {heading.period}",
        author=heading.business_name,
        initialFontName=FONT,
        pageTemplates=[PageTemplate(frames=[frame], onPage=on_page)],
    )
    doc.build(story, canvasmaker=_page_counting_canvas(heading.printed_on))
    return buffer.getvalue()


def _no_bills(what: str, heading: Heading) -> Paragraph:
    matching = f" matching “{heading.search}”" if heading.search else ""
    return Paragraph(escape(f"No {what} in {heading.period}{matching}."), _style(10))


def _total(rows: Sequence, field: str) -> Decimal:
    return sum((getattr(r, field) for r in rows), Decimal("0"))


def _total_gst(rows: Sequence) -> Decimal:
    return _total(rows, "cgst") + _total(rows, "sgst") + _total(rows, "igst")


def sales_register(rows: Sequence[SalesRow], heading: Heading) -> bytes:
    if not rows:
        return _build(heading, [_no_bills("sales bills", heading)])
    counted = [r for r in rows if not r.cancelled]
    label = _bills(len(counted))
    if len(counted) != len(rows):
        label += " (cancelled not counted)"
    grid = Grid(
        columns=[
            Column("Bill no.", bold=True),
            Column("Date"),
            Column("Company", fills=True),
            Column("Taxable", right=True),
            Column("CGST", right=True),
            Column("SGST", right=True),
            Column("IGST", right=True),
            Column("Total GST", right=True, bold=True),
            Column("Total", right=True, bold=True),
            Column("Balance", right=True),
        ],
        rows=[
            [
                r.number_text,
                _date(r.bill_date),
                (
                    r.company_name,
                    f"{_gst_line(r.company_gstin)}{' (Cancelled)' if r.cancelled else ''}",
                ),
                money(r.taxable),
                money(r.cgst),
                money(r.sgst),
                money(r.igst),
                money(r.cgst + r.sgst + r.igst),
                money(r.total),
                _money_or_dash(r.balance),
            ]
            for r in rows
        ],
        greyed=frozenset(i for i, r in enumerate(rows) if r.cancelled),
        total_label=label,
        total_span=3,
        totals=[
            money(_total(counted, "taxable")),
            money(_total(counted, "cgst")),
            money(_total(counted, "sgst")),
            money(_total(counted, "igst")),
            money(_total_gst(counted)),
            money(_total(counted, "total")),
            money(_total(counted, "balance")),
        ],
    )
    return _build(heading, [_table(grid)])


def _purchase_grid(rows: Sequence[PurchaseRow]) -> Grid:
    return Grid(
        columns=[
            Column("Date"),
            Column("Supplier", fills=True),
            Column("Bill no.", bold=True, wrap_at=14),
            Column("Taxable", right=True),
            Column("CGST", right=True),
            Column("SGST", right=True),
            Column("IGST", right=True),
            Column("Total GST", right=True, bold=True),
            Column("Other", right=True),
            Column("Total", right=True, bold=True),
            Column("To pay", right=True),
        ],
        rows=[
            [
                _date(r.bill_date),
                (r.supplier_name, _gst_line(r.supplier_gstin)),
                r.bill_number,
                money(r.taxable),
                money(r.cgst),
                money(r.sgst),
                money(r.igst),
                money(r.cgst + r.sgst + r.igst),
                _money_or_dash(r.other_charges),
                money(r.total),
                _money_or_dash(r.balance),
            ]
            for r in rows
        ],
        total_label=_bills(len(rows)),
        total_span=3,
        totals=[
            money(_total(rows, "taxable")),
            money(_total(rows, "cgst")),
            money(_total(rows, "sgst")),
            money(_total(rows, "igst")),
            money(_total_gst(rows)),
            money(_total(rows, "other_charges")),
            money(_total(rows, "total")),
            money(_total(rows, "balance")),
        ],
    )


def _gst_only_grid(entries: Sequence[PurchaseGstEntry]) -> Grid:
    return Grid(
        columns=[Column("Date"), Column("Note", fills=True), Column("GST", right=True)],
        rows=[[_date(e.entry_date), (e.note, ""), money(e.amount)] for e in entries],
        total_label=f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'}",
        total_span=2,
        totals=[money(_total(entries, "amount"))],
    )


def purchase_register(
    rows: Sequence[PurchaseRow], gst_only: Sequence[PurchaseGstEntry], heading: Heading
) -> bytes:
    story: list = [_table(_purchase_grid(rows)) if rows else _no_bills("purchase bills", heading)]
    if gst_only:
        story += [
            Spacer(1, 6 * mm),
            # The title never stays alone at the bottom of a page.
            CondPageBreak(30 * mm),
            Paragraph(
                "GST-only entries (counted on the GST page, not in the table above)",
                _style(10, bold=True),
            ),
            Spacer(1, 2 * mm),
            _table(_gst_only_grid(gst_only)),
        ]
    return _build(heading, story)
