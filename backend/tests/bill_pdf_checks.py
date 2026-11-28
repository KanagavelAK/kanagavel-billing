"""Read a bill's PDF back and list what a careful reader would object to.

Each problem is (what, where). Positions are in PDF points. Text that is drawn nowhere (cut
off completely, or hidden) is not reported: only what can be seen on paper counts.
"""

import pymupdf

A4 = (595, 842)
Line = tuple[float, float, float]  # position, start, end


def _lines(page: pymupdf.Page) -> tuple[list[Line], list[Line]]:
    vertical, horizontal = [], []
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0] == "l":
                p, q = item[1], item[2]
                if abs(p.x - q.x) < 0.8 and abs(p.y - q.y) > 2:
                    vertical.append((p.x, min(p.y, q.y), max(p.y, q.y)))
                elif abs(p.y - q.y) < 0.8 and abs(p.x - q.x) > 2:
                    horizontal.append((p.y, min(p.x, q.x), max(p.x, q.x)))
            elif item[0] == "re":
                r = item[1]
                if r.width <= 1.6 and r.height > 2:
                    vertical.append(((r.x0 + r.x1) / 2, r.y0, r.y1))
                elif r.height <= 1.6 and r.width > 2:
                    horizontal.append(((r.y0 + r.y1) / 2, r.x0, r.x1))
                elif r.width > 2 and r.height > 2 and path.get("color") is not None:
                    vertical += [(r.x0, r.y0, r.y1), (r.x1, r.y0, r.y1)]
                    horizontal += [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
    return vertical, horizontal


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _ink(page: pymupdf.Page, rect: pymupdf.Rect, vertical: list[Line], horizontal: list[Line]):
    """Something dark is drawn there, apart from the lines themselves (that is, text)."""
    if rect.width < 0.6 or rect.height < 0.6:
        return False
    dpi = 200
    scale = dpi / 72
    pix = page.get_pixmap(clip=rect, dpi=dpi, colorspace=pymupdf.csGRAY)

    def band(at: float, start: float) -> range:  # pixels within 1.2pt of a line
        return range(int((at - 1.2 - start) * scale), int((at + 1.2 - start) * scale) + 1)

    skip_x, skip_y = set(), set()
    for x, a, b in vertical:
        if rect.x0 - 2 <= x <= rect.x1 + 2 and a < rect.y1 and b > rect.y0:
            skip_x.update(band(x, rect.x0))
    for y, a, b in horizontal:
        if rect.y0 - 2 <= y <= rect.y1 + 2 and a < rect.x1 and b > rect.x0:
            skip_y.update(band(y, rect.y0))
    samples = pix.samples
    for row in range(pix.height):
        if row in skip_y:
            continue
        line = samples[row * pix.stride : row * pix.stride + pix.width]
        if any(v < 110 and col not in skip_x for col, v in enumerate(line)):
            return True
    return False


def problems(pdf: bytes) -> list[tuple[str, str]]:
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    found = []
    if doc.page_count != 1:
        found.append(("pages", f"{doc.page_count} pages"))
    page = doc[0]
    if (round(page.rect.width), round(page.rect.height)) != A4:
        found.append(("paper", f"{page.rect}"))
    vertical, horizontal = _lines(page)
    words = page.get_text("words")

    def ink(x0: float, y0: float, x1: float, y1: float) -> bool:
        return _ink(page, pymupdf.Rect(x0, y0, x1, y1), vertical, horizontal)

    for w in words:
        x0, y0, x1, y1, text = w[:5]
        h = y1 - y0
        # Running over a column line into the next box, or cut off there.
        for x, ly0, ly1 in vertical:
            if x0 + 1 < x < x1 - 1 and _overlap(y0, y1, ly0, ly1) > 0.5 * h:
                if ink(x0, y0 + 1, x - 1, y1 - 1):
                    over = ink(x + 1, y0 + 1, x1, y1 - 1)
                    found.append(("runs over a line" if over else "cut off", text))
                break
        for y, lx0, lx1 in horizontal:
            if y0 + 0.35 * h < y < y1 - 0.35 * h and _overlap(x0, x1, lx0, lx1) > 0.5 * (x1 - x0):
                found.append(("crosses a row line", text))
                break
        # Pressed against the line on its right (S.No and numbers were). Text just after a
        # line on its left is how every Excel cell looks.
        for x, ly0, ly1 in vertical:
            if _overlap(y0, y1, ly0, ly1) > 0.5 * h and x1 - 1 <= x < x1 + 1.2:
                if ink(x0, y0 + 1, min(x1, x - 0.6), y1 - 1):
                    found.append(("touches a line", text))
                break
        if x0 < 0 or y0 < 0 or x1 > page.rect.width or y1 > page.rect.height:
            found.append(("off the page", text))
        if text.strip("#") == "":
            found.append(("#### instead of a number", text))

    for i, a in enumerate(words):
        for b in words[i + 1 :]:
            area = _overlap(a[0], a[2], b[0], b[2]) * _overlap(a[1], a[3], b[1], b[3])
            small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
            if small > 0 and area > 0.25 * small:
                found.append(("text on text", f"{a[4]} / {b[4]}"))

    sizes = [
        span["size"]
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
        if span["text"].strip()
    ]
    if sizes and min(sizes) < 6:
        found.append(("tiny text", f"{min(sizes):.1f}pt"))

    found += _signature(page, words, vertical, horizontal)
    return found


def _signature(page: pymupdf.Page, words: list, vertical: list[Line], horizontal: list[Line]):
    """The signature: inside its box, over "Authorised Signatory", covering nothing."""
    found = []
    label = [
        w for w in words if w[4] in ("Authorised", "Signatory") and w[1] > page.rect.height / 2
    ]
    pictures = [i["bbox"] for i in page.get_image_info() if i["bbox"][1] > page.rect.height / 2]
    if not label:
        return found
    if not pictures:
        return [("no signature", "")]
    centre = (min(w[0] for w in label) + max(w[2] for w in label)) / 2
    top = label[0][1]
    left = max((x for x, y0, y1 in vertical if x < centre and y0 < top < y1), default=0)
    right = min((x for x, y0, y1 in vertical if x > centre and y0 < top < y1), default=999)
    for b in pictures:
        if b[0] < left - 1 or b[2] > right + 1:
            found.append(("signature outside its box", f"{b} vs {left}-{right}"))
        if abs((b[0] + b[2]) / 2 - centre) > 3:
            found.append(
                ("signature not over Authorised Signatory", f"{(b[0] + b[2]) / 2 - centre:.1f}")
            )
        for w in words:
            area = _overlap(b[0], b[2], w[0], w[2]) * _overlap(b[1], b[3], w[1], w[3])
            if area > 0.15 * (w[2] - w[0]) * (w[3] - w[1]):
                found.append(("signature covers text", w[4]))
        for y, x0, x1 in horizontal:
            if b[1] + 1 < y < b[3] - 1 and _overlap(b[0], b[2], x0, x1) > 2:
                found.append(("signature crosses a line", f"y={y:.0f}"))
    return found


def item_number_gaps(pdf: bytes) -> list[tuple[float, float]]:
    """Space left and right of each S.No number, between the lines of its column."""
    page = pymupdf.open(stream=pdf, filetype="pdf")[0]
    vertical, _ = _lines(page)
    words = page.get_text("words")
    head = next(w for w in words if w[4] == "S.No")
    centre = (head[0] + head[2]) / 2
    below = [x for x in vertical if head[3] + 15 < x[2] and x[1] < head[3] + 40]
    left = max(x for x, _, _ in below if x < centre)
    right = min(x for x, _, _ in below if x > centre)
    numbers = [
        w for w in words if w[1] > head[3] and left < w[0] and w[2] < right and w[4].isdigit()
    ]
    return [(w[0] - left, right - w[2]) for w in numbers]
