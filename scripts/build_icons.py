"""Make the app's icons from frontend/public/logo.svg (run after changing the logo).

    uv run --directory backend --with pillow python ../scripts/build_icons.py

Renders the SVG with Microsoft Edge (headless, transparent background) at 1024px, then
scales it down with Pillow:

    frontend/public/favicon.ico          browser tab (16, 32, 48)
    frontend/public/icon-192.png         phone home screen / install
    frontend/public/icon-512.png
    frontend/public/apple-touch-icon.png iPhone (square; iOS rounds the corners itself)
    scripts/windows/kanagavel.ico        desktop shortcut (16 ... 256)
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public"
LOGO = PUBLIC / "logo.svg"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
BIG = 1024


def render(svg: str, work: Path, name: str) -> Image.Image:
    """The SVG drawn at BIG x BIG pixels, with a transparent background."""
    (work / f"{name}.svg").write_text(svg, encoding="utf-8")
    page = work / f"{name}.html"
    page.write_text(
        f'<html style="margin:0;background:transparent"><body style="margin:0">'
        f'<img src="{name}.svg" width="{BIG}" height="{BIG}" style="display:block"></body></html>',
        encoding="utf-8",
    )
    shot = work / f"{name}.png"
    subprocess.run(
        [
            str(EDGE),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--default-background-color=00000000",
            f"--user-data-dir={work / 'edge-profile'}",
            f"--window-size={BIG},{BIG}",
            f"--screenshot={shot}",
            page.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return Image.open(shot).convert("RGBA").crop((0, 0, BIG, BIG))


def sized(image: Image.Image, size: int) -> Image.Image:
    return image.resize((size, size), Image.LANCZOS)


def main() -> None:
    svg = LOGO.read_text(encoding="utf-8")
    work = Path(tempfile.mkdtemp(prefix="kanagavel-icons-"))
    try:
        rounded = render(svg, work, "rounded")
        square = render(svg.replace('rx="14"', 'rx="0"'), work, "square")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    rounded.save(PUBLIC / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    sized(rounded, 192).save(PUBLIC / "icon-192.png")
    sized(rounded, 512).save(PUBLIC / "icon-512.png")
    sized(square, 180).convert("RGB").save(PUBLIC / "apple-touch-icon.png")
    shortcut = ROOT / "scripts" / "windows" / "kanagavel.ico"
    rounded.save(shortcut, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print("Icons written to", PUBLIC, "and", shortcut)


if __name__ == "__main__":
    main()
