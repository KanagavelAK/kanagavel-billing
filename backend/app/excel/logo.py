"""Put the template's logo shape back into a saved workbook.

The "ke" logo in the original bill is a drawing shape, not a picture. openpyxl drops
shapes when it saves, so after saving we re-attach the original drawing part.
"""

import io
import re
import zipfile

_SHEET = "xl/worksheets/sheet1.xml"
_SHEET_RELS = "xl/worksheets/_rels/sheet1.xml.rels"
_CONTENT_TYPES = "[Content_Types].xml"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_DRAWING_REL_TYPE = f"{_REL_NS}/drawing"
_DRAWING_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.drawing+xml"
_REL_ID = "rIdLogo1"

# <drawing> must come before these elements in a worksheet (OOXML element order).
_AFTER_DRAWING = (
    "legacyDrawing",
    "legacyDrawingHF",
    "drawingHF",
    "picture",
    "oleObjects",
    "controls",
    "webPublishItems",
    "tableParts",
    "extLst",
)


def _free_drawing_name(names: set[str]) -> str:
    i = 1
    while f"xl/drawings/drawing{i}.xml" in names:
        i += 1
    return f"drawing{i}.xml"


def _add_drawing_ref(sheet_xml: str) -> str:
    root_start = sheet_xml.index("<worksheet")
    root_end = sheet_xml.index(">", root_start)
    if f'xmlns:r="{_REL_NS}"' not in sheet_xml[root_start:root_end]:
        sheet_xml = sheet_xml[:root_end] + f' xmlns:r="{_REL_NS}"' + sheet_xml[root_end:]
    tag = f'<drawing r:id="{_REL_ID}"/>'
    for name in _AFTER_DRAWING:
        match = re.search(rf"<{name}[\s>/]", sheet_xml)
        if match:
            return sheet_xml[: match.start()] + tag + sheet_xml[match.start() :]
    return sheet_xml.replace("</worksheet>", f"{tag}</worksheet>")


def _add_relationship(rels_xml: str | None, target: str) -> str:
    rel = f'<Relationship Id="{_REL_ID}" Type="{_DRAWING_REL_TYPE}" Target="{target}"/>'
    if rels_xml is None:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{rel}</Relationships>"
        )
    return rels_xml.replace("</Relationships>", f"{rel}</Relationships>")


def _add_content_type(types_xml: str, part: str) -> str:
    override = f'<Override PartName="/{part}" ContentType="{_DRAWING_CONTENT_TYPE}"/>'
    return types_xml.replace("</Types>", f"{override}</Types>")


def restore_logo(xlsx: bytes, drawing_xml: bytes) -> bytes:
    """Return a copy of ``xlsx`` with ``drawing_xml`` attached to the first sheet."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as src:
        parts = {info.filename: src.read(info) for info in src.infolist()}

    drawing_name = _free_drawing_name(set(parts))
    drawing_part = f"xl/drawings/{drawing_name}"
    parts[drawing_part] = drawing_xml
    parts[_SHEET] = _add_drawing_ref(parts[_SHEET].decode("utf-8")).encode("utf-8")
    rels = parts[_SHEET_RELS].decode("utf-8") if _SHEET_RELS in parts else None
    parts[_SHEET_RELS] = _add_relationship(rels, f"../drawings/{drawing_name}").encode("utf-8")
    types = parts[_CONTENT_TYPES].decode("utf-8")
    parts[_CONTENT_TYPES] = _add_content_type(types, drawing_part).encode("utf-8")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        dst.writestr(_CONTENT_TYPES, parts.pop(_CONTENT_TYPES))
        for name, data in parts.items():
            dst.writestr(name, data)
    return out.getvalue()


def made_by_app(xlsx: bytes) -> bool:
    """True for bills this app rendered (they carry the logo under our own id)."""
    try:
        with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
            return f'r:id="{_REL_ID}"' in z.read(_SHEET).decode("utf-8")
    except (KeyError, zipfile.BadZipFile):
        return False
