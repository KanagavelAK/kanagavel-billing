"""Download the app's Python packages (Linux versions) so Docker can build without internet.

    uv run --with pip python scripts/vendor_wheels.py

Reads backend/requirements.txt (exported from uv.lock, with hashes), keeps exactly the
packages a Linux container needs (evaluating "only on Linux / not on Windows" conditions
for Linux, not for this Windows PC), and downloads them into <project>/vendor/wheels.
Every file is checked against its hash from uv.lock. The Dockerfile installs from that
folder when it matches requirements.txt, and downloads from PyPI otherwise.
"""

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

from packaging.markers import Marker

BACKEND = Path(__file__).resolve().parents[1]
REQUIREMENTS = BACKEND / "requirements.txt"
VENDOR = BACKEND.parent / "vendor"
WHEELS = VENDOR / "wheels"
LINUX_REQUIREMENTS = VENDOR / "requirements-linux.txt"
SOURCE_HASH = VENDOR / "requirements.sha256"

# The app image: CPython 3.13 on 64-bit Linux (python:3.13-slim, glibc).
LINUX = {
    "implementation_name": "cpython",
    "implementation_version": "3.13.0",
    "os_name": "posix",
    "platform_machine": "x86_64",
    "platform_python_implementation": "CPython",
    "platform_release": "",
    "platform_system": "Linux",
    "platform_version": "",
    "python_full_version": "3.13.0",
    "python_version": "3.13",
    "sys_platform": "linux",
}
PLATFORMS = ["manylinux_2_28_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"]


def requirement_blocks(text: str) -> list[str]:
    """One string per requirement ("name==1.0 ; marker --hash=... --hash=...")."""
    blocks, current = [], ""
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        current += " " + line.rstrip().removesuffix("\\")
        if not line.rstrip().endswith("\\"):
            blocks.append(current.strip())
            current = ""
    return blocks


def linux_requirements(text: str) -> list[str]:
    kept = []
    for block in requirement_blocks(text):
        spec, _, rest = block.partition(" --hash=")
        hashes = "--hash=" + rest if rest else ""
        name_version, _, marker = spec.partition(";")
        if marker.strip() and not Marker(marker.strip()).evaluate(LINUX):
            continue
        kept.append(f"{name_version.strip()} {hashes}".strip())
    return kept


def main() -> int:
    text = REQUIREMENTS.read_text(encoding="utf-8")
    wanted = linux_requirements(text)
    if WHEELS.exists():
        shutil.rmtree(WHEELS)
    WHEELS.mkdir(parents=True)
    LINUX_REQUIREMENTS.write_text(
        "\n".join(re.sub(r"\s+--hash", " \\\n    --hash", r) for r in wanted) + "\n",
        encoding="utf-8",
        newline="\n",  # read inside Linux; no Windows line endings
    )
    command = [
        sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check",
        "--only-binary=:all:", "--implementation", "cp", "--python-version", "3.13",
        *[arg for p in PLATFORMS for arg in ("--platform", p)],
        "--require-hashes", "-r", str(LINUX_REQUIREMENTS), "-d", str(WHEELS),
    ]  # fmt: skip
    result = subprocess.run(command)
    if result.returncode != 0:
        print("Download failed. Try again on a network that allows PyPI.", file=sys.stderr)
        return result.returncode
    count = len(list(WHEELS.glob("*.whl")))
    if count != len(wanted):
        print(f"Expected {len(wanted)} packages but got {count} files.", file=sys.stderr)
        return 1
    SOURCE_HASH.write_bytes(hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest().encode() + b"\n")
    print(f"Saved {count} Linux packages in {WHEELS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
