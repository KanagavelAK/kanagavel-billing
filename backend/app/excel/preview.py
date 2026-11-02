"""Describe a saved .xlsx bill so the browser can draw it the way Excel shows it.

Returns plain data: column widths and row heights in pixels, merged cells, each cell's
displayed text (with its number format applied) and style, plus shapes/pictures such as the
"ke" logo. Works for bills made by the app and for imported old bills alike.
"""

import base64
import posixpath
import re
import zipfile
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from openpyxl import load_workbook
from openpyxl.cell.cell import Cell, MergedCell
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.styles.borders import Side
from openpyxl.styles.colors import COLOR_INDEX, Color
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.worksheet.worksheet import Worksheet

from app.excel import layout

MAX_ROWS = 120
MAX_COLS = 30
EMU_PER_PX = 9525

# Default Office theme colours, by theme index (lt1, dk1, lt2, dk2, accent1-6, links).
THEME = [
    "FFFFFF", "000000", "E7E6E6", "44546A", "4472C4", "ED7D31",
    "A5A5A5", "FFC000", "5B9BD5", "70AD47", "0563C1", "954F72",
]  # fmt: skip

NS = {
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


# --- colours, sizes ------------------------------------------------------------------


def _tint(hex6: str, tint: float) -> str:
    if not tint:
        return hex6
    rgb = [int(hex6[i : i + 2], 16) for i in (0, 2, 4)]
    if tint < 0:
        rgb = [round(c * (1 + tint)) for c in rgb]
    else:
        rgb = [round(c + (255 - c) * tint) for c in rgb]
    return "".join(f"{c:02X}" for c in rgb)


def _color(color: Color | None) -> str | None:
    """ "#RRGGBB", or None for automatic / unset."""
    if color is None:
        return None
    try:
        if color.type == "rgb" and isinstance(color.rgb, str):
            value = color.rgb[-6:]
            if color.rgb.upper() in ("00000000",) and len(color.rgb) == 8:
                return None  # openpyxl's "no colour"
        elif color.type == "theme" and color.theme is not None and color.theme < len(THEME):
            value = THEME[color.theme]
        elif color.type == "indexed" and color.indexed is not None:
            if color.indexed >= len(COLOR_INDEX) or color.indexed in (64, 65):
                return None  # system foreground / background
            value = COLOR_INDEX[color.indexed][-6:]
        else:
            return None
    except (TypeError, ValueError):
        return None
    return "#" + _tint(value.upper(), float(color.tint or 0))


MAX_DIGIT_PX = 7  # widest digit of Calibri 11 at 100% zoom


def _col_px(width: float) -> int:
    """Stored Excel column width to screen pixels, as Excel itself converts it.

    The stored width already includes the cell padding (Excel shows 9.140625 as "8.43,
    64 pixels"), so no padding is added here.
    """
    if width <= 0:
        return 0
    return int((256 * width + int(128 / MAX_DIGIT_PX)) / 256 * MAX_DIGIT_PX)


def _row_px(points: float) -> int:
    return round(points * 96 / 72)


# --- number formats --------------------------------------------------------------------

_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"]  # fmt: skip
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _date_text(value: date | datetime | time, fmt: str) -> str:
    fmt = re.sub(r'\[[^\]]*\]|\\|"', "", fmt.split(";")[0]).lower()
    if not re.search(r"[dmyhs]", fmt):
        fmt = "hh:mm" if isinstance(value, time) else "dd-mm-yyyy"
    day = value if isinstance(value, date) else None
    clock = value if isinstance(value, (datetime, time)) else None
    out = ""
    for token in re.findall(r"y+|m+|d+|h+|s+|am/pm|.", fmt):
        letter = token[0]
        if letter == "y" and day:
            out += str(day.year) if len(token) > 2 else f"{day.year % 100:02d}"
        elif letter == "m" and (out.rstrip(":").endswith(("h", ":")) or ":" in out[-1:]) and clock:
            out += f"{clock.minute:02d}"
        elif letter == "m" and day:
            n = day.month
            out += [str(n), f"{n:02d}", _MONTHS[n - 1][:3], _MONTHS[n - 1]][min(len(token), 4) - 1]
        elif letter == "d" and day:
            d = day.day
            names = _DAYS[day.weekday()]
            out += [str(d), f"{d:02d}", names[:3], names][min(len(token), 4) - 1]
        elif letter == "h" and clock:
            out += f"{clock.hour:02d}" if len(token) > 1 else str(clock.hour)
        elif letter == "s" and clock:
            out += f"{clock.second:02d}"
        elif token == "am/pm" and clock:
            out += "AM" if clock.hour < 12 else "PM"
        else:
            out += token
    return out


def _general(value: float) -> str:
    if float(value).is_integer() and abs(value) < 1e15:
        return str(int(value))
    text = f"{value:.10g}"
    return text if "e" not in text else f"{value:.5E}"


def _number_text(value: float, fmt: str) -> str:
    if not fmt or fmt == "General":
        return _general(value)
    sections = fmt.split(";")
    section = sections[0]
    if value < 0 and len(sections) > 1:
        section, value = sections[1], -value
    elif value == 0 and len(sections) > 2:
        section = sections[2]
    # Unquote literal text, drop colours/conditions, padding (_x) and fill (*x) codes.
    plain = re.sub(r"\[[^\]]*\]|_.|\*.", "", section)
    plain = re.sub(r'"([^"]*)"', lambda m: m.group(1), plain).replace("\\", "")
    digits = re.search(r"[0#?][0#?,]*(?:\.[0#?]+)?|\.[0#?]+", plain)
    if not digits:
        return plain or _general(value)
    if "%" in plain:
        value *= 100
    pattern = digits.group()
    decimals = len(pattern.split(".")[1]) if "." in pattern else 0
    text = f"{value:,.{decimals}f}" if "," in pattern else f"{value:.{decimals}f}"
    return (plain[: digits.start()] + text + plain[digits.end() :]).strip()


def display_text(value: Any, fmt: str) -> tuple[str, str]:
    """(text as Excel shows it, kind) where kind is "s", "n", "b" or "d"."""
    if value is None:
        return "", "s"
    if isinstance(value, CellRichText):
        return str(value), "s"
    if isinstance(value, bool):
        return ("TRUE" if value else "FALSE"), "b"
    if isinstance(value, (datetime, date, time)):
        return _date_text(value, fmt), "d"
    if isinstance(value, (int, float)):
        return _number_text(float(value), fmt), "n"
    return str(value), "s"


# --- cells ------------------------------------------------------------------------------


def _side(side: Side | None) -> list[str] | None:
    if side is None or not side.style:
        return None
    return [side.style, _color(side.color) or "#000000"]


def _font_style(font: Any) -> dict[str, Any]:
    """The font settings of one part of a cell with mixed formatting (only those it sets)."""
    style: dict[str, Any] = {}
    if font is None:
        return style
    if getattr(font, "rFont", None):
        style["font"] = font.rFont
    if font.sz:
        style["size"] = float(font.sz)
    if font.b is not None:
        style["bold"] = bool(font.b)
    if font.i is not None:
        style["italic"] = bool(font.i)
    if font.u is not None:
        style["underline"] = bool(font.u)
    if font.strike is not None:
        style["strike"] = bool(font.strike)
    color = _color(font.color)
    if color:
        style["color"] = color
    return style


def _runs(value: CellRichText) -> list[dict[str, Any]]:
    """Mixed formatting in one cell: each part with its own font (plain parts use the cell's)."""
    return [
        {"text": part.text, **_font_style(part.font)}
        if isinstance(part, TextBlock)
        else {"text": str(part)}
        for part in value
    ]


def _as_excel_shows(text: str, wrap: bool) -> str:
    """Wrapped: spaces at the end of a line don't count (Excel lets them hang), so centred
    text stays centred. Not wrapped: Excel ignores line breaks and shows one line."""
    if wrap:
        return "\n".join(line.rstrip(" ") for line in text.split("\n"))
    return text.replace("\r", "").replace("\n", "")


def _style(cell: Cell | MergedCell, kind: str) -> dict[str, Any]:
    font, align, fill = cell.font, cell.alignment, cell.fill
    style: dict[str, Any] = {
        "font": font.name or "Calibri",
        "size": float(font.sz or 11),
    }
    if font.b:
        style["bold"] = True
    if font.i:
        style["italic"] = True
    if font.u:
        style["underline"] = True
    if font.strike:
        style["strike"] = True
    color = _color(font.color)
    if color and color != "#000000":
        style["color"] = color
    if fill is not None and fill.fill_type == "solid":
        bg = _color(fill.fgColor) or _color(fill.start_color)
        if bg:
            style["fill"] = bg
    h = align.horizontal or "general"
    if h == "general":
        h = "right" if kind in ("n", "d") else "center" if kind == "b" else "left"
    style["h"] = {"centerContinuous": "center", "fill": "left", "distributed": "center"}.get(h, h)
    style["v"] = {"center": "middle", "distributed": "middle", "justify": "middle"}.get(
        align.vertical or "bottom", align.vertical or "bottom"
    )
    if align.wrap_text:
        style["wrap"] = True
    if align.shrink_to_fit:
        style["shrink"] = True
    if align.indent:
        style["indent"] = int(align.indent)
    return style


def _print_area(ws: Worksheet) -> tuple[int, int, int, int]:
    """(min_col, min_row, max_col, max_row) of the print area, or of the used cells."""
    area = ws.print_area
    if area:
        first = area.split(",")[0] if isinstance(area, str) else area[0]
        ref = first.split("!")[-1].replace("$", "")
        try:
            min_col, min_row, max_col, max_row = range_boundaries(ref)
            if None not in (min_col, min_row, max_col, max_row):
                return min_col, min_row, max_col, max_row  # type: ignore[return-value]
        except ValueError:
            pass
    return 1, 1, max(ws.max_column, 1), max(ws.max_row, 1)


def _column_widths(ws: Worksheet, first: int, last: int) -> list[int]:
    default = ws.sheet_format.defaultColWidth or (ws.sheet_format.baseColWidth or 8) + 0.71
    widths = {c: float(default) for c in range(first, last + 1)}
    for dim in ws.column_dimensions.values():
        lo, hi = dim.min or 0, dim.max or 0
        for col in range(max(lo, first), min(hi, last) + 1):
            if dim.hidden:
                widths[col] = 0
            elif dim.customWidth or dim.width:
                widths[col] = float(dim.width or default)
    return [_col_px(widths[c]) for c in range(first, last + 1)]


def _row_heights(ws: Worksheet, first: int, last: int) -> list[int]:
    default = float(ws.sheet_format.defaultRowHeight or 15)
    heights = []
    for row in range(first, last + 1):
        dim = ws.row_dimensions.get(row)
        if dim is not None and dim.hidden:
            heights.append(0)
        else:
            heights.append(_row_px(dim.height if dim is not None and dim.height else default))
    return heights


# --- shapes and pictures ----------------------------------------------------------------


def _sheet_xml_path(archive: zipfile.ZipFile, index: int) -> str | None:
    try:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    except (KeyError, ElementTree.ParseError):
        return None
    sheets = workbook.findall(".//{*}sheets/{*}sheet")
    if index >= len(sheets):
        return None
    rid = sheets[index].get(f"{{{NS['r']}}}id")
    for rel in rels.findall("rel:Relationship", NS):
        if rel.get("Id") == rid:
            target = rel.get("Target", "")
            return target.lstrip("/") if target.startswith("/") else posixpath.join("xl", target)
    return None


def _rels(archive: zipfile.ZipFile, part: str) -> dict[str, str]:
    folder, name = posixpath.split(part)
    try:
        root = ElementTree.fromstring(archive.read(f"{folder}/_rels/{name}.rels"))
    except (KeyError, ElementTree.ParseError):
        return {}
    return {
        rel.get("Id", ""): posixpath.normpath(posixpath.join(folder, rel.get("Target", "")))
        for rel in root.findall("rel:Relationship", NS)
    }


def _hex(element: ElementTree.Element | None) -> str | None:
    if element is None:
        return None
    srgb = element.find("a:srgbClr", NS)
    if srgb is not None:
        return "#" + srgb.get("val", "000000")
    sys_color = element.find("a:sysClr", NS)
    if sys_color is not None:
        return "#" + sys_color.get("lastClr", "000000")
    return None


def _anchor_box(anchor: ElementTree.Element) -> dict[str, Any] | None:
    def point(tag: str) -> dict[str, int] | None:
        node = anchor.find(f"xdr:{tag}", NS)
        if node is None:
            return None
        return {
            key: int(node.findtext(f"xdr:{key}", "0", NS))
            for key in ("col", "colOff", "row", "rowOff")
        }

    start, end = point("from"), point("to")
    ext = anchor.find("xdr:ext", NS)
    if start is None:
        return None
    box: dict[str, Any] = {"from": start}
    if end is not None:
        box["to"] = end
    elif ext is not None:
        box["cx"], box["cy"] = int(ext.get("cx", "0")), int(ext.get("cy", "0"))
    else:
        return None
    return box


_MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif"}


def _shape(shape: ElementTree.Element) -> dict[str, Any]:
    sp_pr = shape.find("xdr:spPr", NS)
    paragraphs = shape.iter(f"{{{NS['a']}}}p")
    texts = ["".join(t.text or "" for t in p.iter(f"{{{NS['a']}}}t")) for p in paragraphs]
    run = shape.find(".//a:rPr", NS)
    para = shape.find(".//a:pPr", NS)

    def fill(node: ElementTree.Element | None, path: str) -> str | None:
        return _hex(node.find(path, NS)) if node is not None else None

    return {
        "kind": "shape",
        "text": "\n".join(t for t in texts if t),
        "size": int(run.get("sz", "1100")) / 100 if run is not None else 11,
        "bold": run is not None and run.get("b") == "1",
        "color": fill(run, "a:solidFill"),
        "outline": fill(run, "a:ln/a:solidFill"),
        "align": (para.get("algn") if para is not None else None) or "l",
        "fill": fill(sp_pr, "a:solidFill"),
        "border": fill(sp_pr, "a:ln/a:solidFill"),
    }


def _picture(
    picture: ElementTree.Element, archive: zipfile.ZipFile, media: dict[str, str]
) -> dict[str, Any] | None:
    blip = picture.find(".//a:blip", NS)
    target = media.get(blip.get(f"{{{NS['r']}}}embed", "")) if blip is not None else None
    mime = _MIME.get(target.rsplit(".", 1)[-1].lower()) if target else None
    if not target or not mime:
        return None
    try:
        data = archive.read(target)
    except KeyError:
        return None
    if len(data) > 2_000_000:
        return None
    return {"kind": "picture", "src": f"data:{mime};base64,{base64.b64encode(data).decode()}"}


def _drawings(path: Path, sheet_index: int) -> list[dict[str, Any]]:
    """Shapes (with their text) and pictures on the sheet, positioned by cell anchors."""
    items: list[dict[str, Any]] = []
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        return items
    with archive:
        sheet = _sheet_xml_path(archive, sheet_index)
        if not sheet:
            return items
        for drawing in (t for t in _rels(archive, sheet).values() if "/drawings/" in t):
            try:
                root = ElementTree.fromstring(archive.read(drawing))
            except (KeyError, ElementTree.ParseError):
                continue
            media = _rels(archive, drawing)
            for anchor in root:
                box = _anchor_box(anchor)
                shape, picture = anchor.find("xdr:sp", NS), anchor.find("xdr:pic", NS)
                item = None
                if shape is not None:
                    item = _shape(shape)
                elif picture is not None:
                    item = _picture(picture, archive, media)
                if box is not None and item is not None:
                    items.append({**item, **box})
    return items


def _px_from_anchor(point: dict[str, int], cols: list[int], rows: list[int], c0: int, r0: int):
    col, row = point["col"] - (c0 - 1), point["row"] - (r0 - 1)
    x = sum(cols[: max(col, 0)]) + point["colOff"] / EMU_PER_PX
    y = sum(rows[: max(row, 0)]) + point["rowOff"] / EMU_PER_PX
    return round(x), round(y)


# --- the whole sheet --------------------------------------------------------------------


def sheet_preview(path: Path) -> dict[str, Any]:
    wb = load_workbook(path, data_only=True, rich_text=True)
    ws = wb.active
    sheet_index = wb.worksheets.index(ws)
    min_col, min_row, max_col, max_row = _print_area(ws)
    max_col = min(max_col, min_col + MAX_COLS - 1)
    max_row = min(max_row, min_row + MAX_ROWS - 1)
    cols = _column_widths(ws, min_col, max_col)
    rows = _row_heights(ws, min_row, max_row)

    spans: dict[tuple[int, int], tuple[int, int]] = {}
    covered: set[tuple[int, int]] = set()
    for merged in ws.merged_cells.ranges:
        c1, r1, c2, r2 = merged.bounds
        if c1 > max_col or r1 > max_row or c2 < min_col or r2 < min_row:
            continue
        c1, r1, c2, r2 = max(c1, min_col), max(r1, min_row), min(c2, max_col), min(r2, max_row)
        spans[(r1, c1)] = (r2 - r1 + 1, c2 - c1 + 1)
        covered.update((r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1))
        covered.discard((r1, c1))

    cells: list[dict[str, Any]] = []
    for r in range(min_row, max_row + 1):
        for c in range(min_col, max_col + 1):
            if (r, c) in covered:
                continue
            cell = ws.cell(r, c)
            rowspan, colspan = spans.get((r, c), (1, 1))
            text, kind = display_text(cell.value, cell.number_format)
            borders = {
                "top": _side(cell.border.top),
                "left": _side(cell.border.left),
                "bottom": _side(ws.cell(r + rowspan - 1, c).border.bottom),
                "right": _side(ws.cell(r, c + colspan - 1).border.right),
            }
            if cell.coordinate == layout.DATE_LINE_CELL:
                borders["right"] = None
            borders = {k: v for k, v in borders.items() if v}
            has_fill = cell.fill is not None and cell.fill.fill_type == "solid"
            if not text and not borders and not has_fill and (rowspan, colspan) == (1, 1):
                continue
            style = _style(cell, kind)
            wrap = bool(style.get("wrap"))
            item: dict[str, Any] = {
                "r": r - min_row,
                "c": c - min_col,
                "text": _as_excel_shows(text, wrap),
                "kind": kind,
                "style": style,
            }
            if isinstance(cell.value, CellRichText):
                runs = _runs(cell.value)
                for run in runs:
                    if not wrap:
                        run["text"] = _as_excel_shows(run["text"], wrap)
                if wrap and runs:  # spaces at the very end hang, as in _as_excel_shows
                    runs[-1]["text"] = runs[-1]["text"].rstrip(" ")
                item["runs"] = runs
            if cell.comment is not None:
                item["note"] = (cell.comment.text or "").strip()
            if rowspan > 1:
                item["rowspan"] = rowspan
            if colspan > 1:
                item["colspan"] = colspan
            if borders:
                item["borders"] = borders
            cells.append(item)

    drawings = []
    for item in _drawings(path, sheet_index):
        x, y = _px_from_anchor(item.pop("from"), cols, rows, min_col, min_row)
        if "to" in item:
            x2, y2 = _px_from_anchor(item.pop("to"), cols, rows, min_col, min_row)
        else:
            x2, y2 = x + round(item.pop("cx") / EMU_PER_PX), y + round(item.pop("cy") / EMU_PER_PX)
        drawings.append({**item, "x": x, "y": y, "w": max(x2 - x, 1), "h": max(y2 - y, 1)})

    view = ws.sheet_view
    return {
        "sheet": ws.title,
        "sheets": [s.title for s in wb.worksheets if s.sheet_state == "visible"],
        "first_col": get_column_letter(min_col),
        "first_row": min_row,
        "cols": cols,
        "rows": rows,
        "cells": cells,
        "drawings": drawings,
        "gridlines": view.showGridLines is not False,
        "zoom": int(view.zoomScale or 100),
    }
