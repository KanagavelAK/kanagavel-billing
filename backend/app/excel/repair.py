"""Fix flaws of the original bill template in bills that were saved with it.

1. A left border on B14 and J14 only (row 14, nothing above or below) shows as a
   "cursor" line in the middle of the address.
2. The receiver and consignee names (A13, I13) wrap: a long name takes two lines in a
   one-line box, so only its last word shows. They become one line, shrunk to fit.
3. The "ke" logo is a text box, which Gmail, Google Sheets and phones don't draw. It
   becomes a picture of itself, in the same place and size.
4. The "For <business>" line has hundreds of spaces typed after it. Excel ignores them on
   wrapped text; Gmail's viewer centres them too, which pushes the words out of the cell.
5. Text pressed against lines: S.No, HSN/SAC, Qty and unit are centred; rates, amounts and
   totals keep a step of space from the line on their right. "unit", "Rate" and "AMOUNT"
   are centred over both heading rows like the other headings, "Authorised Signatory" loses
   the spaces typed before it, and the signature is centred over it.

The master template no longer has 1-4; 5 is applied to new bills as they are made. Bills
saved earlier, and old bills typed by hand, get the same. The fix edits only those parts
inside the .xlsx's XML. Everything else (print setup, other values) stays byte for byte as
it was.
"""

import io
import logging
import re
import zipfile
from pathlib import Path

from openpyxl.utils import range_boundaries

from app.excel import layout
from app.excel.logo import add_signature, centre_signature, shape_to_picture

log = logging.getLogger(__name__)

# (cell, side) pairs; the side is stray when the rows above and below don't have it.
STRAY = (("B14", "left"), ("J14", "left"))
# Fewer spaces than this after the text are left alone: they push nothing out of view.
MANY_SPACES = 20
_SHARED = "xl/sharedStrings.xml"


class _Workbook:
    def __init__(self, content: bytes) -> None:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            self.infos = z.infolist()
            self.parts = {info.filename: z.read(info.filename) for info in self.infos}
        self.added_styles: dict[str, int] = {}  # cells given the same new style share it
        self.sheet_path = self._sheet_path()
        self.sheet = self.parts[self.sheet_path].decode("utf-8")
        self.styles = self.parts["xl/styles.xml"].decode("utf-8")

    def _sheet_path(self) -> str:
        workbook = self.parts["xl/workbook.xml"].decode("utf-8")
        sheets = re.findall(r"<sheet\b[^>]*>", workbook)
        chosen = next((s for s in sheets if f'name="{layout.SHEET}"' in s), sheets[0])
        rel_id = re.search(r'r:id="([^"]+)"', chosen).group(1)
        rels = self.parts["xl/_rels/workbook.xml.rels"].decode("utf-8")
        rel = re.search(rf'<Relationship\b[^>]*\bId="{re.escape(rel_id)}"[^>]*>', rels).group(0)
        target = re.search(r'Target="([^"]+)"', rel).group(1)
        return target.lstrip("/") if target.startswith("/") else f"xl/{target}"

    def save(self) -> bytes:
        self.parts[self.sheet_path] = self.sheet.encode("utf-8")
        self.parts["xl/styles.xml"] = self.styles.encode("utf-8")
        out = io.BytesIO()
        known = {info.filename for info in self.infos}
        with zipfile.ZipFile(out, "w") as z:
            for info in self.infos:
                z.writestr(info, self.parts[info.filename])
            for name, data in self.parts.items():
                if name not in known:
                    z.writestr(name, data, zipfile.ZIP_DEFLATED)
        return out.getvalue()


def _element(tag: str) -> str:
    """Regex for one <tag .../> or <tag ...>...</tag> element."""
    return rf"<{tag}\b[^>]*/>|<{tag}\b(?:[^>]*[^/>])?>.*?</{tag}>"


def _elements(section: str, tag: str) -> list[str]:
    return re.findall(_element(tag), section, re.S)


def _section(xml: str, tag: str) -> re.Match:
    return re.search(rf"(<{tag}\b[^>]*>)(.*?)(</{tag}>)", xml, re.S)


def _cell_tag(sheet: str, ref: str) -> re.Match | None:
    return re.search(rf'<c\b[^>]*\br="{ref}"[^>]*?/?>', sheet)


def _style_index(sheet: str, ref: str) -> int:
    tag = _cell_tag(sheet, ref)
    found = tag and re.search(r'\bs="(\d+)"', tag.group(0))
    return int(found.group(1)) if found else 0


def _xf(wb: _Workbook, index: int) -> str:
    return _elements(_section(wb.styles, "cellXfs").group(2), "xf")[index]


def _border(wb: _Workbook, xf: str) -> str:
    found = re.search(r'\bborderId="(\d+)"', xf)
    borders = _elements(_section(wb.styles, "borders").group(2), "border")
    return borders[int(found.group(1)) if found else 0]


def _has_side(wb: _Workbook, ref: str, side: str) -> bool:
    border = _border(wb, _xf(wb, _style_index(wb.sheet, ref)))
    edge = re.search(rf"<{side}\b[^>]*>", border)
    return bool(edge and 'style="' in edge.group(0))


def _append(wb: _Workbook, tag: str, child: str, element: str) -> int:
    """Add an element to <borders> or <cellXfs> and return its index."""
    section = _section(wb.styles, tag)
    index = len(_elements(section.group(2), child))
    opening = re.sub(r'\bcount="\d+"', f'count="{index + 1}"', section.group(1))
    wb.styles = (
        wb.styles[: section.start()]
        + opening
        + section.group(2)
        + element
        + section.group(3)
        + wb.styles[section.end() :]
    )
    return index


def _remove_side(wb: _Workbook, ref: str, side: str) -> None:
    xf = _xf(wb, _style_index(wb.sheet, ref))
    border = _border(wb, xf)
    plain = re.sub(_element(side), f"<{side}/>", border, count=1, flags=re.S)
    border_id = _append(wb, "borders", "border", plain)
    if re.search(r'\bborderId="\d+"', xf):
        new_xf = re.sub(r'\bborderId="\d+"', f'borderId="{border_id}"', xf, count=1)
    else:
        new_xf = re.sub(r"<xf\b", f'<xf borderId="{border_id}"', xf, count=1)
    if "applyBorder=" not in new_xf:
        new_xf = re.sub(r"<xf\b", '<xf applyBorder="1"', new_xf, count=1)
    _restyle(wb, ref, new_xf)


def _one_line(wb: _Workbook, ref: str) -> bool:
    """Wrapped text -> one line, shrunk to fit. False when the cell doesn't wrap."""
    xf = _xf(wb, _style_index(wb.sheet, ref))
    alignment = re.search(r"<alignment\b[^>]*?/?>", xf)
    if not alignment or not re.search(r'\bwrapText="(1|true)"', alignment.group(0)):
        return False
    new = re.sub(r'\s*\bwrapText="[^"]*"', "", alignment.group(0))
    if "shrinkToFit=" not in new:
        new = re.sub(r"<alignment\b", '<alignment shrinkToFit="1"', new, count=1)
    new_xf = xf[: alignment.start()] + new + xf[alignment.end() :]
    if "applyAlignment=" not in new_xf:
        new_xf = re.sub(r"<xf\b", '<xf applyAlignment="1"', new_xf, count=1)
    _restyle(wb, ref, new_xf)
    return True


def _restyle(wb: _Workbook, ref: str, new_xf: str) -> None:
    """Give the cell a new style (a copy of its own with the change); others keep theirs."""
    style = wb.added_styles.get(new_xf)
    if style is None:
        style = wb.added_styles[new_xf] = _append(wb, "cellXfs", "xf", new_xf)
    tag = _cell_tag(wb.sheet, ref)
    old = tag.group(0)
    if re.search(r'\bs="\d+"', old):
        new = re.sub(r'\bs="\d+"', f's="{style}"', old, count=1)
    else:
        new = re.sub(r"<c\b", f'<c s="{style}"', old, count=1)
    wb.sheet = wb.sheet[: tag.start()] + new + wb.sheet[tag.end() :]


def _wraps(wb: _Workbook, style: int) -> bool:
    alignment = re.search(r"<alignment\b[^>]*?/?>", _xf(wb, style))
    return bool(alignment and re.search(r'\bwrapText="(1|true)"', alignment.group(0)))


def _cell_wraps(wb: _Workbook, attrs: str) -> bool:
    style = re.search(r'\bs="(\d+)"', attrs)
    return _wraps(wb, int(style.group(1)) if style else 0)


def _without_spaces(item: str) -> str | None:
    """A string's XML without the spaces after its text; None when it should stay as it is."""
    # The last <t>: with mixed formatting, the spaces end the last part.
    text = re.search(r"<t\b[^>]*>([^<]*)</t>(?!.*</t>)", item, re.S)
    if not text or not text.group(1).strip():
        return None
    kept = text.group(1).rstrip(" ")
    if len(text.group(1)) - len(kept) < MANY_SPACES:
        return None
    return item[: text.start(1)] + kept + item[text.end(1) :]


def _trim_spaces(wb: _Workbook) -> bool:
    """Remove long runs of spaces typed after the text of wrapped cells.

    Excel keeps text in a shared list; bills saved by openpyxl keep it in the cell itself.
    """
    trimmed = False

    def in_cell(found: re.Match) -> str:
        nonlocal trimmed
        kept = _without_spaces(found.group(2)) if _cell_wraps(wb, found.group(1)) else None
        if kept is None:
            return found.group(0)
        trimmed = True
        return f"<c{found.group(1)}>{kept}</c>"

    inline = r'<c\b([^>]*\bt="inlineStr"[^>]*)>(.*?)</c>'
    wb.sheet = re.sub(inline, in_cell, wb.sheet, flags=re.S)

    if _SHARED in wb.parts:
        used = {
            int(index)
            for attrs, index in re.findall(r'<c\b([^>]*\bt="s"[^>]*)>\s*<v>(\d+)</v>', wb.sheet)
            if _cell_wraps(wb, attrs)
        }
        counter = iter(range(len(wb.parts[_SHARED])))

        def in_list(found: re.Match) -> str:
            nonlocal trimmed
            kept = _without_spaces(found.group(0)) if next(counter) in used else None
            if kept is None:
                return found.group(0)
            trimmed = True
            return kept

        shared = wb.parts[_SHARED].decode("utf-8")
        wb.parts[_SHARED] = re.sub(_element("si"), in_list, shared, flags=re.S).encode("utf-8")
    return trimmed


_ALIGNMENT = r"<alignment\b[^>]*?(?:/>|>\s*</alignment>)"


_CENTRED = {"horizontal": "center"}
_CENTRED_NUMBER = {"horizontal": "center", "shrinkToFit": "1"}
# A step of space from the line, and smaller text rather than "####" when that leaves too
# little room (Excel won't shrink wrapped text).
_SPACED = {"horizontal": "right", "indent": "1", "shrinkToFit": "1"}


def _align(wb: _Workbook, ref: str, want: dict[str, str], drop: tuple[str, ...] = ()) -> bool:
    """Set a cell's alignment settings (``drop`` the others). False when it already has them."""
    if not _cell_tag(wb.sheet, ref):
        return False
    xf = _xf(wb, _style_index(wb.sheet, ref))
    found = re.search(_ALIGNMENT, xf)
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', found.group(0))) if found else {}
    if all(attrs.get(k) == v for k, v in want.items()) and not any(k in attrs for k in drop):
        return False
    for key in drop:
        attrs.pop(key, None)
    attrs.update(want)
    new = "<alignment " + " ".join(f'{k}="{v}"' for k, v in attrs.items()) + "/>"
    if found:
        new_xf = xf[: found.start()] + new + xf[found.end() :]
    elif xf.endswith("/>"):
        new_xf = xf[:-2].rstrip() + ">" + new + "</xf>"
    else:
        opening = re.match(r"<xf\b[^>]*>", xf).end()
        new_xf = xf[:opening] + new + xf[opening:]
    if "applyAlignment=" not in new_xf:
        new_xf = re.sub(r"<xf\b", '<xf applyAlignment="1"', new_xf, count=1)
    _restyle(wb, ref, new_xf)
    return True


def _merge(wb: _Workbook, ref: str) -> bool:
    """Merge a range, unless it (or a cell of it) is merged already or the sheet has no merges."""
    section = _section(wb.sheet, "mergeCells")
    if not section or not all(_cell_tag(wb.sheet, cell) for cell in ref.split(":")):
        return False
    c0, r0, c1, r1 = range_boundaries(ref)
    for existing in re.findall(r'<mergeCell\b[^>]*\bref="([^"]+)"', section.group(2)):
        e0, f0, e1, f1 = range_boundaries(existing)
        if e0 <= c1 and c0 <= e1 and f0 <= r1 and r0 <= f1:
            return False
    count = len(re.findall(r"<mergeCell\b", section.group(2))) + 1
    opening = re.sub(r'\bcount="\d+"', f'count="{count}"', section.group(1))
    wb.sheet = (
        wb.sheet[: section.start()]
        + opening
        + section.group(2)
        + f'<mergeCell ref="{ref}"/>'
        + section.group(3)
        + wb.sheet[section.end() :]
    )
    return True


def _without_leading_spaces(item: str) -> str | None:
    text = re.search(r"<t\b[^>]*>([^<]*)</t>", item)
    if not text or not text.group(1).strip() or text.group(1) == text.group(1).lstrip(" "):
        return None
    return item[: text.start(1)] + text.group(1).lstrip(" ") + item[text.end(1) :]


def _strip_leading_spaces(wb: _Workbook, ref: str) -> bool:
    """Spaces typed before a centred label push it off the middle."""
    cell = re.search(rf'<c\b([^>]*\br="{ref}"[^>]*?)(?<!/)>(.*?)</c>', wb.sheet, re.S)
    if not cell:
        return False
    if 't="inlineStr"' in cell.group(1):
        kept = _without_leading_spaces(cell.group(2))
        if kept is None:
            return False
        wb.sheet = wb.sheet[: cell.start(2)] + kept + wb.sheet[cell.end(2) :]
        return True
    index = re.search(r"<v>(\d+)</v>", cell.group(2))
    if 't="s"' not in cell.group(1) or not index or _SHARED not in wb.parts:
        return False
    shared = wb.parts[_SHARED].decode("utf-8")
    items = list(re.finditer(_element("si"), shared, re.S))
    item = items[int(index.group(1))]
    kept = _without_leading_spaces(item.group(0))
    if kept is None:
        return False
    uses = re.findall(rf'<c\b[^>]*\bt="s"[^>]*>\s*<v>{index.group(1)}</v>', wb.sheet)
    if len(uses) == 1:
        shared = shared[: item.start()] + kept + shared[item.end() :]
        wb.parts[_SHARED] = shared.encode("utf-8")
    else:  # the same text is used elsewhere too: this cell gets its own copy
        inline = re.sub(r"</?si\b[^>]*>", "", kept)
        attrs = cell.group(1).replace('t="s"', 't="inlineStr"')
        new = f"<c{attrs}><is>{inline}</is></c>"
        wb.sheet = wb.sheet[: cell.start()] + new + wb.sheet[cell.end() :]
    return True


def _tidy_layout(wb: _Workbook) -> bool:
    """Spacing fixes that apply to every bill, old or new. True when something changed."""
    changed = False
    for ref in layout.CENTRED_CELLS:
        changed |= _align(wb, ref, _CENTRED, drop=("indent",))
    for ref in layout.CENTRED_NUMBER_CELLS:
        changed |= _align(wb, ref, _CENTRED_NUMBER, drop=("indent", "wrapText"))
    for ref in layout.SPACED_NUMBER_CELLS:
        changed |= _align(wb, ref, _SPACED, drop=("wrapText",))
    for ref in layout.HEADING_MERGES:
        changed |= _merge(wb, ref)
    changed |= _strip_leading_spaces(wb, layout.SIGNATORY_CELL)
    wb.parts[wb.sheet_path] = wb.sheet.encode("utf-8")
    changed |= centre_signature(wb.parts, wb.sheet_path)
    wb.sheet = wb.parts[wb.sheet_path].decode("utf-8")
    return changed


def tidy_layout(content: bytes) -> bytes:
    """A newly made bill with the spacing fixes (the same as saved bills get)."""
    try:
        wb = _Workbook(content)
        return wb.save() if _tidy_layout(wb) else content
    except (KeyError, IndexError, AttributeError, ValueError, zipfile.BadZipFile):
        return content


def _neighbours(ref: str) -> tuple[str, str]:
    col, row = re.match(r"([A-Z]+)(\d+)", ref).groups()
    return f"{col}{int(row) - 1}", f"{col}{int(row) + 1}"


def repair_bill(content: bytes, tidy: bool = True) -> bytes | None:
    """The fixed file, or None when there is nothing to fix (or it isn't a normal bill).

    ``tidy=False`` leaves out the spacing fixes (5.): bills older than 6 months are only looked
    at, so their files keep their layout (their PDFs still get the fixes, see ``for_pdf``).
    """
    try:
        wb = _Workbook(content)
        fixed = False
        for ref, side in STRAY:
            if not _cell_tag(wb.sheet, ref) or not _has_side(wb, ref, side):
                continue
            if any(_has_side(wb, other, side) for other in _neighbours(ref)):
                continue  # a real vertical line, not the one-row stray
            _remove_side(wb, ref, side)
            fixed = True
        for ref in layout.PARTY_NAME_CELLS:
            if _cell_tag(wb.sheet, ref) and _one_line(wb, ref):
                fixed = True
        if shape_to_picture(wb.parts, layout.LOGO_PICTURE.read_bytes()):
            fixed = True
        if _trim_spaces(wb):
            fixed = True
        if tidy and _tidy_layout(wb):
            fixed = True
        return wb.save() if fixed else None
    except (KeyError, IndexError, AttributeError, ValueError, zipfile.BadZipFile):
        return None


def _hide_other_sheets(wb: _Workbook) -> None:
    """Old bills have a second sheet with text on it. A PDF maker prints every visible sheet."""
    workbook = wb.parts["xl/workbook.xml"].decode("utf-8")
    sheets = re.findall(r"<sheet\b[^>]*>", workbook)
    bill = next((s for s in sheets if f'name="{layout.SHEET}"' in s), sheets[0])
    for sheet in sheets:
        if sheet != bill:
            plain = re.sub(r'\s*\bstate="[^"]*"', "", sheet)
            hidden = re.sub(r"<sheet\b", '<sheet state="hidden"', plain, count=1)
            workbook = workbook.replace(sheet, hidden)
    wb.parts["xl/workbook.xml"] = workbook.encode("utf-8")


def for_pdf(content: bytes, signature: bytes | None) -> bytes:
    """A bill as it should look in its PDF; the saved file itself stays as it is.

    Keeps only the bill's own sheet, takes away the line through "DATE:", applies the spacing
    fixes and adds the signature, which bills saved before the signature don't have. If the
    file isn't a normal bill, it is used as it is.
    """
    try:
        wb = _Workbook(content)
        _hide_other_sheets(wb)
        cell = layout.DATE_LINE_CELL
        if _cell_tag(wb.sheet, cell) and _has_side(wb, cell, "right"):
            _remove_side(wb, cell, "right")
        _tidy_layout(wb)  # in case the saved file couldn't be fixed yet (open in Excel)
        if signature:
            wb.parts[wb.sheet_path] = wb.sheet.encode("utf-8")
            add_signature(wb.parts, wb.sheet_path, signature)
            wb.sheet = wb.parts[wb.sheet_path].decode("utf-8")
        return wb.save()
    except (KeyError, IndexError, AttributeError, ValueError, zipfile.BadZipFile):
        return content


def repair_saved_bills(data_dir: Path, recent: set[str] | None = None) -> int:
    """Fix every bill already saved under <data_dir>/<year>/Bills/. Returns how many.

    The spacing fixes go only into the ``recent`` bills (paths relative to ``data_dir``, as the
    bills table keeps them); None gives them to every bill.
    """
    count = 0
    for path in sorted(data_dir.glob("*/Bills/*/*.xlsx")):
        try:
            read_at = path.stat().st_mtime_ns
            tidy = recent is None or path.relative_to(data_dir).as_posix() in recent
            fixed = repair_bill(path.read_bytes(), tidy=tidy)
            if fixed is None:
                continue
            if path.stat().st_mtime_ns != read_at:
                continue  # saved again meanwhile (the app is already open): keep that version
            temp = path.with_name(path.name + ".saving")
            temp.write_bytes(fixed)
            temp.replace(path)
            count += 1
        except OSError as exc:  # e.g. open in Excel; tried again next start
            log.warning("Could not fix %s: %s", path.name, exc)
    return count
