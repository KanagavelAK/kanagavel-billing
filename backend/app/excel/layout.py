"""Where data goes in the master invoice template (assets/master_template.xlsx).

Header, party and total cells use ``{{placeholder}}`` text inside the template itself.
Item rows have no placeholders; they are written by position using the values below.
"""

from pathlib import Path

ASSETS = Path(__file__).parent / "assets"
MASTER_TEMPLATE = ASSETS / "master_template.xlsx"
LOGO_PICTURE = ASSETS / "logo.png"

SHEET = "Sheet1"

# Receiver and consignee names: one line, shrunk to fit (wrapped, only the last line showed).
PARTY_NAME_CELLS = ("A13", "I13")

ITEM_FIRST_ROW = 22
MAX_ITEMS = 12
ITEM_COLUMNS = {
    "sno": "A",
    "description": "B",
    "hsn_sac": "L",
    "qty": "M",
    "unit": "N",
    "rate": "O",
    "amount": "P",
}

# "HSN/SAC code" is longer than the old heading: smaller text keeps "HSN/SAC" on one line.
HSN_HEADING_CELL = "L19"
HSN_HEADING_SIZE = 11

# "DATE:" is typed in A11 and runs across this cell's right border. Excel hides a border under
# text like that; other programs draw it through the word.
DATE_LINE_CELL = "H11"

MAX_TAX_LINES = 2
AMOUNT_IN_WORDS_CELL = "A44"
DATE_FORMAT = "%d/%m/%Y"
