"""Put the "ke" logo, and the signature on new bills, into a saved workbook as pictures.

The logo in the original bill is a text box. openpyxl drops shapes when it saves, and Gmail,
Google Sheets and phones don't draw them at all, so bills carry a picture of it (see
scripts/build_bill_logo.py) in the same place and size. ``shape_to_picture`` does the same
for bills saved with the text box.
"""

import io
import posixpath
import re
import zipfile
from collections.abc import Callable

from app.excel.fit import column_px
from app.excel.layout import SIGNATURE_BOX_COLUMNS

_SHEET = "xl/worksheets/sheet1.xml"
_SHEET_RELS = "xl/worksheets/_rels/sheet1.xml.rels"
_CONTENT_TYPES = "[Content_Types].xml"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_DRAWING_REL_TYPE = f"{_REL_NS}/drawing"
_DRAWING_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.drawing+xml"
_IMAGE_REL_TYPE = f"{_REL_NS}/image"
_REL_ID = "rIdLogo1"
_IMAGE_REL_ID = "rIdLogoImage"
_MEDIA = "xl/media/logo_ke.png"
_SIGNATURE_REL_ID = "rIdSignatureImage"
_SIGNATURE_MEDIA = "xl/media/signature.png"
_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"

# Where the template's text box sits: row 3, just inside column A.
_COL_OFF, _ROW_OFF, _OFF_Y = 81273, 224117, 627529
_CX, _CY = 1431521, 937629

# The signature: in the box between "For <business>" and "Authorised Signatory" (columns J to P).
_SIGNATURE_ROW, _SIGNATURE_ROW_OFF = 55, 95250
_SIGNATURE_CX = 1838325
_EMU_PER_PX, _EMU_PER_PT = 9525, 12700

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


def _picture(
    off_x: int,
    off_y: int,
    cx: int,
    cy: int,
    shape_id: int = 3,
    name: str = "Logo",
    descr: str = "ke",
    rel_id: str = _IMAGE_REL_ID,
) -> str:
    return (
        f'<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{shape_id}" name="{name}" descr="{descr}"/>'
        '<xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr>'
        f'<xdr:blipFill><a:blip xmlns:r="{_REL_NS}" r:embed="{rel_id}"/>'
        "<a:stretch><a:fillRect/></a:stretch></xdr:blipFill>"
        f'<xdr:spPr><a:xfrm><a:off x="{off_x}" y="{off_y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic>'
    )


def _attrs(tag: str) -> dict[str, str]:
    return dict(re.findall(r'(\w+)="([^"]*)"', tag))


def _sizes(sheet_xml: str) -> tuple[Callable[[int], int], Callable[[int], int]]:
    """A sheet's column widths and row heights in EMU, by index counted from 0."""
    fmt = re.search(r"<sheetFormatPr\b[^>]*>", sheet_xml)
    defaults = _attrs(fmt.group(0)) if fmt else {}
    default_width = float(
        defaults.get("defaultColWidth") or float(defaults.get("baseColWidth", 8)) + 0.71
    )
    default_height = float(defaults.get("defaultRowHeight", 15))
    columns = []
    for tag in re.findall(r"<col\b[^>]*>", sheet_xml):
        a = _attrs(tag)
        hidden = a.get("hidden") in ("1", "true")
        columns.append(
            (
                int(a["min"]) - 1,
                int(a["max"]) - 1,
                0.0 if hidden else float(a.get("width", default_width)),
            )
        )
    heights = {}
    for tag in re.findall(r"<row\b[^>]*>", sheet_xml):
        a = _attrs(tag)
        if a.get("hidden") in ("1", "true"):
            heights[int(a["r"]) - 1] = 0.0
        elif "ht" in a:
            heights[int(a["r"]) - 1] = float(a["ht"])

    def column(i: int) -> int:
        width = next((w for lo, hi, w in columns if lo <= i <= hi), default_width)
        return column_px(width) * _EMU_PER_PX

    def row(i: int) -> int:
        return round(heights.get(i, default_height) * _EMU_PER_PT)

    return column, row


def _walk(size: Callable[[int], int], index: int, distance: int) -> tuple[int, int]:
    """The cell (and offset into it) ``distance`` EMU on from the start of cell ``index``."""
    while distance >= size(index) and index < 16384:
        distance -= size(index)
        index += 1
    return index, distance


def _signature_anchor(signature: bytes, sheet_xml: str) -> str:
    """The signature, centred over "Authorised Signatory" in the box of columns J to P.

    Anchored to cells at both corners: a PDF maker that draws pictures a little smaller than
    Excel does (LibreOffice) would otherwise pull it off the middle.
    """
    # A PNG file gives its width and height at bytes 16 to 24.
    width = int.from_bytes(signature[16:20], "big")
    height = int.from_bytes(signature[20:24], "big")
    cy = _SIGNATURE_CX * height // width
    column, row = _sizes(sheet_xml)
    first, last = (c - 1 for c in SIGNATURE_BOX_COLUMNS)
    box = sum(column(i) for i in range(first, last + 1))
    left = (box - _SIGNATURE_CX) // 2
    c0, x0 = _walk(column, first, left)
    c1, x1 = _walk(column, first, left + _SIGNATURE_CX)
    r1, y1 = _walk(row, _SIGNATURE_ROW, _SIGNATURE_ROW_OFF + cy)
    off_x = sum(column(i) for i in range(c0)) + x0
    off_y = sum(row(i) for i in range(_SIGNATURE_ROW)) + _SIGNATURE_ROW_OFF
    picture = _picture(
        off_x,
        off_y,
        _SIGNATURE_CX,
        cy,
        shape_id=4,
        name="Signature",
        descr="Signature",
        rel_id=_SIGNATURE_REL_ID,
    )
    return (
        '<xdr:twoCellAnchor editAs="twoCell">'
        f"<xdr:from><xdr:col>{c0}</xdr:col><xdr:colOff>{x0}</xdr:colOff>"
        f"<xdr:row>{_SIGNATURE_ROW}</xdr:row><xdr:rowOff>{_SIGNATURE_ROW_OFF}</xdr:rowOff></xdr:from>"
        f"<xdr:to><xdr:col>{c1}</xdr:col><xdr:colOff>{x1}</xdr:colOff>"
        f"<xdr:row>{r1}</xdr:row><xdr:rowOff>{y1}</xdr:rowOff></xdr:to>"
        f"{picture}<xdr:clientData/></xdr:twoCellAnchor>"
    )


def _drawing(sheet_xml: str, signature: bytes | None = None) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<xdr:wsDr xmlns:xdr="{_XDR}" xmlns:a="{_A}"><xdr:oneCellAnchor>'
        f"<xdr:from><xdr:col>0</xdr:col><xdr:colOff>{_COL_OFF}</xdr:colOff>"
        f"<xdr:row>2</xdr:row><xdr:rowOff>{_ROW_OFF}</xdr:rowOff></xdr:from>"
        f'<xdr:ext cx="{_CX}" cy="{_CY}"/>{_picture(_COL_OFF, _OFF_Y, _CX, _CY)}'
        "<xdr:clientData/></xdr:oneCellAnchor>"
        f"{_signature_anchor(signature, sheet_xml) if signature else ''}</xdr:wsDr>"
    ).encode()


def _add_image(
    parts: dict[str, bytes],
    drawing_part: str,
    picture: bytes,
    media: str = _MEDIA,
    rel_id: str = _IMAGE_REL_ID,
) -> None:
    """Add the picture file and link it to the drawing."""
    parts[media] = picture
    folder, name = drawing_part.rsplit("/", 1)
    rels_part = f"{folder}/_rels/{name}.rels"
    rel = (
        f'<Relationship Id="{rel_id}" Type="{_IMAGE_REL_TYPE}" '
        f'Target="../media/{media.rsplit("/", 1)[1]}"/>'
    )
    empty = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        "</Relationships>"
    )
    rels = parts[rels_part].decode("utf-8") if rels_part in parts else empty
    parts[rels_part] = rels.replace("</Relationships>", f"{rel}</Relationships>").encode("utf-8")
    types = parts[_CONTENT_TYPES].decode("utf-8")
    if not re.search(r'<Default\b[^>]*\bExtension="png"', types, re.I):
        # Defaults go before Overrides.
        opening = re.search(r"<Types\b[^>]*>", types).end()
        default = '<Default Extension="png" ContentType="image/png"/>'
        types = types[:opening] + default + types[opening:]
    parts[_CONTENT_TYPES] = types.encode("utf-8")


def shape_to_picture(parts: dict[str, bytes], picture: bytes) -> bool:
    """Swap a lone "ke" text box for the picture, same place and size. False if there is none."""
    swapped = False
    for name in [n for n in parts if re.fullmatch(r"xl/drawings/[^/]+\.xml", n)]:
        xml = parts[name].decode("utf-8")
        shapes = re.findall(r"<xdr:sp[\s>].*?</xdr:sp>", xml, re.S)
        if len(shapes) != 1 or "<xdr:pic" in xml or "AlternateContent" in xml:
            continue
        if [t.strip() for t in re.findall(r"<a:t>([^<]*)</a:t>", shapes[0])] != ["ke"]:
            continue
        off = re.search(r'<a:off x="(-?\d+)" y="(-?\d+)"', shapes[0])
        ext = re.search(r'<a:ext cx="(\d+)" cy="(\d+)"', shapes[0])
        if not off or not ext:
            continue
        new = _picture(int(off[1]), int(off[2]), int(ext[1]), int(ext[2]))
        parts[name] = xml.replace(shapes[0], new).encode("utf-8")
        _add_image(parts, name, picture)
        swapped = True
    return swapped


def restore_logo(xlsx: bytes, picture: bytes, signature: bytes | None = None) -> bytes:
    """Return a copy of ``xlsx`` with the logo (and signature) pictures on the first sheet."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as src:
        parts = {info.filename: src.read(info) for info in src.infolist()}

    drawing_name = _free_drawing_name(set(parts))
    drawing_part = f"xl/drawings/{drawing_name}"
    parts[drawing_part] = _drawing(parts[_SHEET].decode("utf-8"), signature)
    parts[_SHEET] = _add_drawing_ref(parts[_SHEET].decode("utf-8")).encode("utf-8")
    rels = parts[_SHEET_RELS].decode("utf-8") if _SHEET_RELS in parts else None
    parts[_SHEET_RELS] = _add_relationship(rels, f"../drawings/{drawing_name}").encode("utf-8")
    types = parts[_CONTENT_TYPES].decode("utf-8")
    parts[_CONTENT_TYPES] = _add_content_type(types, drawing_part).encode("utf-8")
    _add_image(parts, drawing_part, picture)
    if signature:
        _add_image(parts, drawing_part, signature, _SIGNATURE_MEDIA, _SIGNATURE_REL_ID)

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        dst.writestr(_CONTENT_TYPES, parts.pop(_CONTENT_TYPES))
        for name, data in parts.items():
            dst.writestr(name, data)
    return out.getvalue()


def _drawing_part(parts: dict[str, bytes], sheet_path: str) -> str | None:
    folder, name = posixpath.split(sheet_path)
    rels_part = f"{folder}/_rels/{name}.rels"
    rels = parts[rels_part].decode("utf-8") if rels_part in parts else ""
    tags = re.findall(r"<Relationship\b[^>]*>", rels)
    tag = next((t for t in tags if f'Type="{_DRAWING_REL_TYPE}"' in t), None)
    if tag is None:
        return None
    target = re.search(r'Target="([^"]+)"', tag).group(1)
    return posixpath.normpath(posixpath.join(folder, target)).lstrip("/")


def _own_namespaces(anchor: str) -> str:
    # Not every program writes "xdr:" in its drawings, so the signature names its own prefixes.
    return anchor.replace(
        '<xdr:twoCellAnchor editAs="twoCell">',
        f'<xdr:twoCellAnchor editAs="twoCell" xmlns:xdr="{_XDR}" xmlns:a="{_A}">',
        1,
    )


def centre_signature(parts: dict[str, bytes], sheet_path: str) -> bool:
    """Move a signature added earlier to the middle of its box. False if nothing moved."""
    drawing_part = _drawing_part(parts, sheet_path)
    if _SIGNATURE_MEDIA not in parts or drawing_part is None:
        return False
    xml = parts[drawing_part].decode("utf-8")
    anchors = re.finditer(r"<xdr:(oneCellAnchor|twoCellAnchor)\b.*?</xdr:\1>", xml, re.S)
    old = next((a for a in anchors if f'r:embed="{_SIGNATURE_REL_ID}"' in a.group(0)), None)
    if old is None:
        return False
    new = _signature_anchor(parts[_SIGNATURE_MEDIA], parts[sheet_path].decode("utf-8"))
    if "xmlns:xdr=" in old.group(0)[: old.group(0).index(">")]:
        new = _own_namespaces(new)
    if new == old.group(0):
        return False
    parts[drawing_part] = (xml[: old.start()] + new + xml[old.end() :]).encode("utf-8")
    return True


def add_signature(parts: dict[str, bytes], sheet_path: str, signature: bytes) -> None:
    """Put the signature on a saved bill's sheet, unless it already has it."""
    if _SIGNATURE_MEDIA in parts:
        return
    folder, name = posixpath.split(sheet_path)
    rels_part = f"{folder}/_rels/{name}.rels"
    rels = parts[rels_part].decode("utf-8") if rels_part in parts else None
    drawing_part = _drawing_part(parts, sheet_path)
    if drawing_part:
        xml = parts[drawing_part].decode("utf-8")
    else:
        drawing_name = _free_drawing_name(set(parts))
        drawing_part = f"xl/drawings/{drawing_name}"
        xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<xdr:wsDr xmlns:xdr="{_XDR}" xmlns:a="{_A}"></xdr:wsDr>'
        )
        parts[sheet_path] = _add_drawing_ref(parts[sheet_path].decode("utf-8")).encode("utf-8")
        parts[rels_part] = _add_relationship(rels, f"../drawings/{drawing_name}").encode("utf-8")
        types = parts[_CONTENT_TYPES].decode("utf-8")
        parts[_CONTENT_TYPES] = _add_content_type(types, drawing_part).encode("utf-8")
    end = re.search(r"</(?:\w+:)?wsDr>\s*$", xml)
    if end is None:
        raise ValueError("unexpected drawing")
    anchor = _own_namespaces(_signature_anchor(signature, parts[sheet_path].decode("utf-8")))
    parts[drawing_part] = (xml[: end.start()] + anchor + xml[end.start() :]).encode("utf-8")
    _add_image(parts, drawing_part, signature, _SIGNATURE_MEDIA, _SIGNATURE_REL_ID)


def made_by_app(xlsx: bytes) -> bool:
    """True for bills this app rendered (they carry the logo under our own id)."""
    try:
        with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
            return f'r:id="{_REL_ID}"' in z.read(_SHEET).decode("utf-8")
    except (KeyError, zipfile.BadZipFile):
        return False
