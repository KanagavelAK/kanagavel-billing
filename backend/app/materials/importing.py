"""Read material names from pasted text or an uploaded .txt / .csv / .xlsx file.

One material per line/row. For .csv and .xlsx, optional 2nd and 3rd columns are the
HSN/SAC code and the unit. A header row ("Name", "Material", ...) is skipped.
"""

import csv
import io
from typing import NamedTuple

from openpyxl import load_workbook

_HEADER_WORDS = {"name", "names", "material", "materials", "material name", "description", "item"}


class MaterialRow(NamedTuple):
    name: str
    hsn_sac: str = ""
    unit: str = ""


class UnsupportedFile(ValueError):
    pass


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # HSN code 7214 stored by Excel as 7214.0
    return " ".join(str(value).split())


def _rows(cells: list[list[object]]) -> list[MaterialRow]:
    rows = []
    for raw in cells:
        values = [_cell_text(v) for v in raw[:3]] + ["", "", ""]
        if values[0]:
            rows.append(MaterialRow(values[0], values[1], values[2]))
    if rows and rows[0].name.casefold() in _HEADER_WORDS:
        rows = rows[1:]
    return rows


def rows_from_text(text: str) -> list[MaterialRow]:
    return _rows([[line] for line in text.splitlines()])


def rows_from_file(filename: str, data: bytes) -> list[MaterialRow]:
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "txt":
        return rows_from_text(data.decode("utf-8-sig", errors="replace"))
    if suffix == "csv":
        text = data.decode("utf-8-sig", errors="replace")
        return _rows([list(r) for r in csv.reader(io.StringIO(text))])
    if suffix == "xlsx":
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise UnsupportedFile("This Excel file could not be read") from exc
        sheet = wb.worksheets[0]
        cells = [list(r) for r in sheet.iter_rows(max_col=3, values_only=True)]
        wb.close()
        return _rows(cells)
    raise UnsupportedFile("Use a .xlsx, .csv or .txt file")
