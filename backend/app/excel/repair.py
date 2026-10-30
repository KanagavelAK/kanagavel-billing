"""Fix two flaws of the original bill template in bills that were saved with it.

1. A left border on B14 and J14 only (row 14, nothing above or below) shows as a
   "cursor" line in the middle of the address.
2. The receiver and consignee names (A13, I13) wrap: a long name takes two lines in a
   one-line box, so only its last word shows. They become one line, shrunk to fit.

The master template no longer has these, but bills saved earlier, and old bills typed by
hand, do. The fix edits only those cells' styles inside the .xlsx's XML. Everything else
(values, logo shape, print setup) stays byte for byte as it was.
"""

import io
import logging
import re
import zipfile
from pathlib import Path

from app.excel import layout

log = logging.getLogger(__name__)

# (cell, side) pairs; the side is stray when the rows above and below don't have it.
STRAY = (("B14", "left"), ("J14", "left"))


class _Workbook:
    def __init__(self, content: bytes) -> None:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            self.infos = z.infolist()
            self.parts = {info.filename: z.read(info.filename) for info in self.infos}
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
        with zipfile.ZipFile(out, "w") as z:
            for info in self.infos:
                z.writestr(info, self.parts[info.filename])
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
    style = _append(wb, "cellXfs", "xf", new_xf)
    tag = _cell_tag(wb.sheet, ref)
    old = tag.group(0)
    if re.search(r'\bs="\d+"', old):
        new = re.sub(r'\bs="\d+"', f's="{style}"', old, count=1)
    else:
        new = re.sub(r"<c\b", f'<c s="{style}"', old, count=1)
    wb.sheet = wb.sheet[: tag.start()] + new + wb.sheet[tag.end() :]


def _neighbours(ref: str) -> tuple[str, str]:
    col, row = re.match(r"([A-Z]+)(\d+)", ref).groups()
    return f"{col}{int(row) - 1}", f"{col}{int(row) + 1}"


def repair_bill(content: bytes) -> bytes | None:
    """The fixed file, or None when there is nothing to fix (or it isn't a normal bill)."""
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
        return wb.save() if fixed else None
    except (KeyError, IndexError, AttributeError, ValueError, zipfile.BadZipFile):
        return None


def repair_saved_bills(data_dir: Path) -> int:
    """Fix every bill already saved under <data_dir>/<year>/Bills/. Returns how many."""
    count = 0
    for path in sorted(data_dir.glob("*/Bills/*/*.xlsx")):
        try:
            fixed = repair_bill(path.read_bytes())
            if fixed is None:
                continue
            temp = path.with_name(path.name + ".saving")
            temp.write_bytes(fixed)
            temp.replace(path)
            count += 1
        except OSError as exc:  # e.g. open in Excel; tried again next start
            log.warning("Could not fix %s: %s", path.name, exc)
    return count
