"""How much room text takes on a bill, so long lines wrap before they run out of their box.

Widths are Calibri's own (the bills' font, and Carlito, which LibreOffice uses in its place,
has the same widths), in thousandths of the font size, for the characters space to "~".
"""

import re

_REGULAR = (
    226, 326, 401, 498, 507, 715, 682, 221, 303, 303, 498, 498, 250, 306, 252, 386,
    507, 507, 507, 507, 507, 507, 507, 507, 507, 507, 268, 268, 498, 498, 498, 463,
    894, 579, 544, 533, 615, 488, 459, 631, 623, 252, 319, 520, 420, 855, 646, 662,
    517, 673, 543, 459, 487, 642, 567, 890, 519, 487, 468, 307, 386, 307, 498, 498,
    291, 479, 525, 423, 525, 498, 305, 471, 525, 229, 239, 455, 229, 799, 525, 527,
    525, 525, 349, 391, 335, 525, 452, 715, 433, 453, 395, 314, 460, 314, 498,
)  # fmt: skip
_BOLD = (
    226, 326, 438, 498, 507, 729, 705, 233, 312, 312, 498, 498, 258, 306, 267, 430,
    507, 507, 507, 507, 507, 507, 507, 507, 507, 507, 276, 276, 498, 498, 498, 463,
    898, 606, 561, 529, 630, 488, 459, 637, 631, 267, 331, 547, 423, 874, 659, 676,
    532, 686, 563, 473, 495, 653, 591, 906, 551, 520, 478, 325, 430, 325, 498, 498,
    300, 494, 537, 418, 537, 503, 316, 474, 537, 246, 255, 480, 246, 813, 537, 538,
    537, 537, 355, 399, 347, 537, 473, 745, 459, 474, 397, 344, 475, 344, 498,
)  # fmt: skip
_OTHER = 507  # anything else (₹, letters with accents): about as wide as a digit

MAX_DIGIT_PX = 7  # widest digit of Calibri 11 at 100% zoom
# Excel leaves a little room on both sides of a cell's text, and LibreOffice draws text a
# shade wider than Excel. Lines are kept this much shorter than their box.
SPARE_PX = 12


def column_px(width: float) -> int:
    """Stored Excel column width to screen pixels, as Excel itself converts it.

    The stored width already includes the cell padding (Excel shows 9.140625 as "8.43,
    64 pixels"), so no padding is added here.
    """
    if width <= 0:
        return 0
    return int((256 * width + int(128 / MAX_DIGIT_PX)) / 256 * MAX_DIGIT_PX)


def text_px(text: str, size: float, bold: bool = False) -> float:
    """Width of Calibri text in screen pixels at 100% zoom."""
    widths = _BOLD if bold else _REGULAR
    units = sum(widths[ord(c) - 32] if 32 <= ord(c) < 127 else _OTHER for c in text)
    return units / 1000 * size * 96 / 72


def _pieces(line: str) -> list[str]:
    """Bits a line may be broken between: after a space, or after a comma ("PARK,LAKEVIEW")."""
    return [p for p in re.findall(r"[^\s,]*[\s,]*", line) if p]


def _split_long(piece: str, size: float, room: float, bold: bool) -> list[str]:
    """A single word too long for the box is cut where it must be."""
    parts, current = [], ""
    for char in piece:
        if current and text_px(current + char, size, bold) > room:
            parts.append(current)
            current = ""
        current += char
    return parts + [current]


def wrap(line: str, size: float, room: float, bold: bool = False) -> list[str]:
    """One typed line as the lines it takes in a box ``room`` pixels wide."""
    rows: list[str] = []
    current = ""
    for piece in _pieces(line.strip()):
        if text_px((current + piece).rstrip(), size, bold) <= room:
            current += piece
            continue
        if current:
            rows.append(current.rstrip())
            current = ""
        if text_px(piece.rstrip(), size, bold) <= room:
            current = piece
        else:
            *whole, current = _split_long(piece.rstrip(), size, room, bold)
            rows.extend(whole)
    if current.strip():
        rows.append(current.rstrip())
    return rows


def fit_lines(
    lines: list[str], rows: int, room: float, sizes: tuple[float, ...]
) -> tuple[float, list[str]]:
    """Lines that fit ``rows`` rows of a box ``room`` pixels wide, and the font size they need.

    Lines that already fit stay exactly as typed. Otherwise long lines carry on in the next row;
    if that takes more rows than there are, the lines run on into each other (no half-empty
    rows), and only then does the text get smaller (``sizes``, biggest first). If even the
    smallest size doesn't fit, the last row holds the rest.
    """
    size = sizes[0]
    if len(lines) <= rows and all(text_px(line.strip(), size) <= room for line in lines):
        return size, list(lines)
    typed = [line.strip() for line in lines if line.strip()]
    for size in sizes:
        wrapped = [row for line in typed for row in wrap(line, size, room)]
        if len(wrapped) <= rows:
            return size, wrapped
        wrapped = wrap(" ".join(typed), size, room)
        if len(wrapped) <= rows:
            return size, wrapped
    return size, wrapped[: rows - 1] + [" ".join(wrapped[rows - 1 :])]
