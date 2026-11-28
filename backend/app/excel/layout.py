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

# Address rows. Each line is typed in the box's first column and runs on over the empty cells
# up to the box's last column; a longer line would run into the next box or off the page.
ADDRESS_ROWS = (14, 15, 16)
STATE_ROW = 17
ADDRESS_BOXES = {"bill_to": ("A", "H"), "ship_to": ("I", "P")}
# Text sizes for addresses: the template's own first, smaller ones only when the lines don't
# fit the rows otherwise. Both boxes use the same size.
ADDRESS_SIZES = (14, 13, 12, 11, 10)

ITEM_FIRST_ROW = 22
MAX_ITEMS = 12  # item rows on the bill; an item's extra description lines use them too
# The description runs from column B over the empty cells up to column K (HSN/SAC is L).
DESCRIPTION_BOX = ("B", "K")
# Smaller description text, only when the lines don't fit the item rows otherwise.
SMALLER_DESCRIPTION_SIZES = (15, 14, 13, 12)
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

# Every bill (new and old) has its items from row 22 and its totals in column P.
# S.No, HSN/SAC, Qty and unit sat against a line ("1|Nos"): centred instead. Some old bills
# have items below row 33 (up to row 41), so those rows are included.
CENTRED_CELLS = tuple(f"{col}{row}" for row in range(22, 42) for col in "ALMN")
# Old bills put their sub total and tax lines anywhere in rows 34 to 41, the tax rate ("9%")
# under Rate. Rates are centred too: LibreOffice drops the space before the line of an amount
# whose Rate cell beside it is right-aligned and filled.
CENTRED_NUMBER_CELLS = tuple(f"O{row}" for row in range(22, 42))
# Amounts and totals touched the line on their right: one step of space from it.
SPACED_NUMBER_CELLS = tuple(f"P{row}" for row in range(22, 42)) + ("P43", "P44", "P45", "P47")
# "unit", "Rate" and "AMOUNT" sat in the top half of the two heading rows; the others are merged
# over both rows, so these are too.
HEADING_MERGES = ("N19:N20", "O19:O20", "P19:P20")
# Typed with two spaces in front, which pushed it off the middle, away from the signature.
SIGNATORY_CELL = "J61"
# The signature is centred over "Authorised Signatory", in the box of columns J to P.
SIGNATURE_BOX_COLUMNS = (10, 16)  # J to P, counting A as 1

MAX_TAX_LINES = 2
AMOUNT_IN_WORDS_CELL = "A44"
DATE_FORMAT = "%d/%m/%Y"
