"""Write demo bills (made-up data) into <project>/output/ so they can be opened in Excel.

uv run python scripts/render_demo.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.excel.renderer import render_invoice  # noqa: E402
from app.storage.paths import BILLS, bill_filename, document_folder  # noqa: E402
from tests.sample_data import (  # noqa: E402
    KA_COMPANY,
    ONE_SERVICE,
    TN_COMPANY,
    TWELVE_ITEMS,
    make_invoice,
)

OUTPUT = ROOT.parent / "output"


def main() -> None:
    demos = [
        make_invoice(KA_COMPANY, ONE_SERVICE, invoice_no="099"),  # other state → IGST
        make_invoice(TN_COMPANY, TWELVE_ITEMS, invoice_no="100"),  # same state → CGST + SGST
    ]
    for doc in demos:
        folder = document_folder(OUTPUT, BILLS, doc.invoice_date, doc.bill_to.name)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / bill_filename(doc.invoice_no, doc.bill_to.name)
        path.write_bytes(render_invoice(doc))
        print(path)


if __name__ == "__main__":
    main()
