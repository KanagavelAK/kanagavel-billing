"""Put the "ke" logo into a saved workbook, as a picture.

The logo in the original bill is a text box. openpyxl drops shapes when it saves, and Gmail,
Google Sheets and phones don't draw them at all, so bills carry a picture of it (see
scripts/build_bill_logo.py) in the same place and size. ``shape_to_picture`` does the same
for bills saved with the text box.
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
_IMAGE_REL_TYPE = f"{_REL_NS}/image"
_REL_ID = "rIdLogo1"
_IMAGE_REL_ID = "rIdLogoImage"
_MEDIA = "xl/media/logo_ke.png"
_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"

# Where the template's text box sits: row 3, just inside column A.
_COL_OFF, _ROW_OFF, _OFF_Y = 81273, 224117, 627529
_CX, _CY = 1431521, 937629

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


def _picture(off_x: int, off_y: int, cx: int, cy: int) -> str:
    return (
        '<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="3" name="Logo" descr="ke"/>'
        '<xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr>'
        f'<xdr:blipFill><a:blip xmlns:r="{_REL_NS}" r:embed="{_IMAGE_REL_ID}"/>'
        "<a:stretch><a:fillRect/></a:stretch></xdr:blipFill>"
        f'<xdr:spPr><a:xfrm><a:off x="{off_x}" y="{off_y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic>'
    )


def _drawing() -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<xdr:wsDr xmlns:xdr="{_XDR}" xmlns:a="{_A}"><xdr:oneCellAnchor>'
        f"<xdr:from><xdr:col>0</xdr:col><xdr:colOff>{_COL_OFF}</xdr:colOff>"
        f"<xdr:row>2</xdr:row><xdr:rowOff>{_ROW_OFF}</xdr:rowOff></xdr:from>"
        f'<xdr:ext cx="{_CX}" cy="{_CY}"/>{_picture(_COL_OFF, _OFF_Y, _CX, _CY)}'
        "<xdr:clientData/></xdr:oneCellAnchor></xdr:wsDr>"
    ).encode()


def _add_image(parts: dict[str, bytes], drawing_part: str, picture: bytes) -> None:
    """Add the picture file and link it to the drawing."""
    parts[_MEDIA] = picture
    folder, name = drawing_part.rsplit("/", 1)
    rels_part = f"{folder}/_rels/{name}.rels"
    rel = (
        f'<Relationship Id="{_IMAGE_REL_ID}" Type="{_IMAGE_REL_TYPE}" '
        f'Target="../media/{_MEDIA.rsplit("/", 1)[1]}"/>'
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


def restore_logo(xlsx: bytes, picture: bytes) -> bytes:
    """Return a copy of ``xlsx`` with the logo picture on the first sheet."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as src:
        parts = {info.filename: src.read(info) for info in src.infolist()}

    drawing_name = _free_drawing_name(set(parts))
    drawing_part = f"xl/drawings/{drawing_name}"
    parts[drawing_part] = _drawing()
    parts[_SHEET] = _add_drawing_ref(parts[_SHEET].decode("utf-8")).encode("utf-8")
    rels = parts[_SHEET_RELS].decode("utf-8") if _SHEET_RELS in parts else None
    parts[_SHEET_RELS] = _add_relationship(rels, f"../drawings/{drawing_name}").encode("utf-8")
    types = parts[_CONTENT_TYPES].decode("utf-8")
    parts[_CONTENT_TYPES] = _add_content_type(types, drawing_part).encode("utf-8")
    _add_image(parts, drawing_part, picture)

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
