"""Draw the bills' "ke" logo as a picture (run from PowerShell; Edge needs it).

    uv run --directory backend --with pillow python ../scripts/build_bill_logo.py

The original bill's logo is a text box. Excel draws it, but other viewers (Gmail, Google
Sheets, phones) skip shapes, so bills carry this picture of it instead. Same box, font and
outline as the text box: Calibri bold 54pt, 0.83pt grey outline, centred, on a transparent
background, at 6x size so it prints sharp.
"""

import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "app" / "excel" / "assets" / "logo.png"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
EMU_PER_PX = 9525
BOX_W, BOX_H = 1431521 / EMU_PER_PX, 937629 / EMU_PER_PX
WIDTH, HEIGHT = round(BOX_W * 6), round(BOX_H * 6)
BASELINE = 45720 / EMU_PER_PX + 72 * 0.952  # the box's top margin + Calibri's ascent at 54pt

# Excel draws the 0.83pt outline a little heavier than a browser does; matched by eye to its PDF.
OUTLINE = 1.7

PAGE = f"""<html style="margin:0;background:transparent"><body style="margin:0">
<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}"
     viewBox="0 0 {BOX_W} {BOX_H}" style="display:block">
  <text x="{BOX_W / 2}" y="{BASELINE}" text-anchor="middle" font-family="Calibri"
        font-weight="700" font-size="72" fill="#000" stroke="#7D7D7D"
        stroke-width="{OUTLINE}">ke</text>
</svg></body></html>"""

with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    page = work / "logo.html"
    page.write_text(PAGE, encoding="utf-8")
    shot = work / "logo.png"
    subprocess.run(
        [
            str(EDGE),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--default-background-color=00000000",
            f"--user-data-dir={work / 'edge-profile'}",
            f"--window-size={WIDTH},{HEIGHT}",
            f"--screenshot={shot}",
            page.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    image = Image.open(shot).convert("RGBA").crop((0, 0, WIDTH, HEIGHT))
    image.save(OUT, optimize=True)
print(f"{OUT} {image.size} {OUT.stat().st_size} bytes")
