"""Bills saved before the template fix lose the stray line through the address."""

import io
import zipfile
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Side

from app.excel import layout
from app.excel.preview import sheet_preview
from app.excel.renderer import render_invoice
from app.excel.repair import repair_bill, repair_saved_bills
from tests.sample_data import ONE_SERVICE, TN_COMPANY, make_invoice

MEDIUM = Side(style="medium")
HEADING_CELLS = {f"{col}{row}" for col in "NOP" for row in (19, 20)}


def _with_left_border(cells: list[str]) -> bytes:
    wb = load_workbook(layout.MASTER_TEMPLATE)
    ws = wb[layout.SHEET]
    for ref in cells:
        old = ws[ref].border
        ws[ref].border = Border(left=MEDIUM, right=old.right, top=old.top, bottom=old.bottom)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _left(content: bytes, ref: str) -> str | None:
    return load_workbook(io.BytesIO(content))[layout.SHEET][ref].border.left.style


def test_stray_line_removed_and_rest_kept() -> None:
    old = _with_left_border(["B14", "J14"])
    fixed = repair_bill(old)
    assert fixed is not None
    assert _left(fixed, "B14") is None and _left(fixed, "J14") is None
    before = load_workbook(io.BytesIO(old))[layout.SHEET]
    after = load_workbook(io.BytesIO(fixed))[layout.SHEET]
    for row in before["A1:P61"]:
        for cell in row:
            if cell.coordinate in ("B14", "J14"):
                continue
            other = after[cell.coordinate]
            if cell.coordinate != layout.SIGNATORY_CELL:  # loses the spaces before it
                assert other.value == cell.value, cell.coordinate
            if cell.coordinate in HEADING_CELLS:
                continue  # merged now: openpyxl reports merged cells' styles its own way
            assert repr(other.border) == repr(cell.border), cell.coordinate
            assert repr(other.font) == repr(cell.font), cell.coordinate
    assert repair_bill(fixed) is None  # already clean


def test_real_vertical_line_kept() -> None:
    fixed = repair_bill(_with_left_border(["B13", "B14", "B15"]))
    assert _left(fixed, "B14") == "medium"


def test_long_names_on_one_line() -> None:
    old = _with_left_border([])  # the old template: names wrap
    fixed = repair_bill(old)
    ws = load_workbook(io.BytesIO(fixed))[layout.SHEET]
    for ref in layout.PARTY_NAME_CELLS:
        a = ws[ref].alignment
        assert a.shrink_to_fit and not a.wrap_text, ref
        before = load_workbook(io.BytesIO(old))[layout.SHEET][ref].alignment
        assert (a.horizontal, a.vertical) == (before.horizontal, before.vertical)
    assert ws["A14"].alignment.horizontal == "left"  # other cells keep their style


def test_clean_bill_untouched() -> None:
    assert repair_bill(render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))) is None
    assert repair_bill(b"not an xlsx") is None


def test_other_parts_unchanged() -> None:
    old = _with_left_border(["B14"])
    fixed = repair_bill(old)
    with zipfile.ZipFile(io.BytesIO(old)) as a, zipfile.ZipFile(io.BytesIO(fixed)) as b:
        assert a.namelist() == b.namelist()
        changed = [n for n in a.namelist() if a.read(n) != b.read(n)]
        assert sorted(changed) == ["xl/styles.xml", "xl/worksheets/sheet1.xml"]
        assert b.testzip() is None


def test_saved_bills_repaired_in_place(tmp_path: Path) -> None:
    bill = tmp_path / "2026" / "Bills" / "Sample Traders" / "001-Sample Traders-001.xlsx"
    bill.parent.mkdir(parents=True)
    bill.write_bytes(_with_left_border(["B14", "J14"]))
    signed = tmp_path / "2026" / "Signed Copies" / "001-Sample Traders-001.xlsx"
    signed.parent.mkdir(parents=True)
    signed.write_bytes(_with_left_border(["B14"]))

    assert repair_saved_bills(tmp_path) == 1
    assert _left(bill.read_bytes(), "B14") is None
    assert _left(signed.read_bytes(), "B14") == "medium"  # only bill files are touched
    assert repair_saved_bills(tmp_path) == 0


def test_only_recent_bills_get_the_spacing_fixes(tmp_path: Path) -> None:
    """Bills older than 6 months are only looked at: their files keep their layout."""
    folder = tmp_path / "2025" / "Bills" / "Sample Traders"
    folder.mkdir(parents=True)
    old_bill = render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))
    untidy = _untidy(old_bill)
    for name in ("001-Sample Traders-001.xlsx", "002-Sample Traders-002.xlsx"):
        (folder / name).write_bytes(untidy)

    assert (
        repair_saved_bills(tmp_path, {"2025/Bills/Sample Traders/002-Sample Traders-002.xlsx"}) == 1
    )
    assert (folder / "001-Sample Traders-001.xlsx").read_bytes() == untidy
    recent = load_workbook(folder / "002-Sample Traders-002.xlsx")[layout.SHEET]
    assert recent["A22"].alignment.horizontal == "center"


def _untidy(content: bytes) -> bytes:
    """The bill as saved before the spacing fixes: S.No against the line."""
    wb = load_workbook(io.BytesIO(content))
    wb[layout.SHEET]["A22"].alignment = Alignment()
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


TEXT_BOX = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"'
    ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><xdr:oneCellAnchor>'
    "<xdr:from><xdr:col>0</xdr:col><xdr:colOff>81273</xdr:colOff><xdr:row>2</xdr:row>"
    '<xdr:rowOff>224117</xdr:rowOff></xdr:from><xdr:ext cx="1431521" cy="937629"/>'
    '<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="3" name="Rectangle 2"/><xdr:cNvSpPr/>'
    '</xdr:nvSpPr><xdr:spPr><a:xfrm><a:off x="81273" y="627529"/><a:ext cx="1431521" cy="937629"/>'
    '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr><xdr:txBody><a:bodyPr/>'
    "<a:p><a:r><a:rPr/><a:t>{text}</a:t></a:r></a:p></xdr:txBody></xdr:sp><xdr:clientData/>"
    "</xdr:oneCellAnchor></xdr:wsDr>"
)


def _old_style_bill(tmp_path: Path, shape_text: str = "ke") -> bytes:
    """A bill as saved before: logo as a text box, spaces typed after the signature line."""
    wb = load_workbook(io.BytesIO(render_invoice(make_invoice(TN_COMPANY, ONE_SERVICE))))
    ws = wb[layout.SHEET]
    ws["J55"].value = f"{ws['J55'].value}{' ' * 255}"
    ws["B2"].value = "Few spaces kept  "
    ws["C2"].value = "Not wrapped" + " " * 30
    path = tmp_path / "plain.xlsx"
    wb.save(path)
    drawing = "xl/drawings/drawing1.xml"
    sheet = "xl/worksheets/sheet1.xml"
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    target = "../drawings/drawing1.xml"
    rels = f'<Relationship Id="rIdLogo1" Type="{rel_ns}/drawing" Target="{target}"/>'
    drawing_type = "application/vnd.openxmlformats-officedocument.drawing+xml"
    override = f'<Override PartName="/{drawing}" ContentType="{drawing_type}"/></Types>'
    tag = f'<drawing xmlns:r="{rel_ns}" r:id="rIdLogo1"/></worksheet>'
    out = io.BytesIO()
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == "[Content_Types].xml":
                data = data.replace(b"</Types>", override.encode())
            if name == sheet:
                data = data.replace(b"</worksheet>", tag.encode())
            dst.writestr(name, data)
        dst.writestr(drawing, TEXT_BOX.format(text=shape_text))
        dst.writestr(
            "xl/worksheets/_rels/sheet1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + rels
            + "</Relationships>",
        )
    return out.getvalue()


def test_text_box_logo_becomes_a_picture_in_the_same_place(tmp_path: Path) -> None:
    fixed = repair_bill(_old_style_bill(tmp_path))
    assert fixed is not None
    with zipfile.ZipFile(io.BytesIO(fixed)) as z:
        drawing = z.read("xl/drawings/drawing1.xml")
        assert b"<xdr:pic>" in drawing and b"<xdr:sp " not in drawing
        assert b"<xdr:colOff>81273</xdr:colOff>" in drawing
        assert b'<a:ext cx="1431521" cy="937629"/>' in drawing
        assert z.read("xl/media/logo_ke.png")[:4] == b"\x89PNG"
        assert b'Extension="png"' in z.read("[Content_Types].xml")
    sheet = sheet_preview_of(fixed, tmp_path)
    assert [d["kind"] for d in sheet["drawings"]] == ["picture"]
    assert repair_bill(fixed) is None  # already clean


def test_other_shapes_are_left_alone(tmp_path: Path) -> None:
    fixed = repair_bill(_old_style_bill(tmp_path, shape_text="Stamp"))
    with zipfile.ZipFile(io.BytesIO(fixed)) as z:
        assert b"<a:t>Stamp</a:t>" in z.read("xl/drawings/drawing1.xml")
        assert "xl/media/logo_ke.png" not in z.namelist()


def test_spaces_after_wrapped_text_are_removed(tmp_path: Path) -> None:
    fixed = repair_bill(_old_style_bill(tmp_path))
    ws = load_workbook(io.BytesIO(fixed))[layout.SHEET]
    assert ws["J55"].value == "For Demo Enterprises"
    assert ws["B2"].value == "Few spaces kept  "
    assert ws["C2"].value == "Not wrapped" + " " * 30  # only long runs on wrapped cells


def sheet_preview_of(content: bytes, tmp_path: Path) -> dict:
    path = tmp_path / "fixed.xlsx"
    path.write_bytes(content)
    return sheet_preview(path)
