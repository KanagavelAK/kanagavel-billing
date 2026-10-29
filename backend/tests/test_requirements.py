"""requirements.txt (used by the Docker build and vendor/wheels) must match uv.lock."""

import tomllib
from pathlib import Path

from packaging.utils import canonicalize_name

BACKEND = Path(__file__).resolve().parents[1]


def test_requirements_match_the_lock_file() -> None:
    lock = {
        canonicalize_name(p["name"]): p["version"]
        for p in tomllib.loads((BACKEND / "uv.lock").read_text(encoding="utf-8"))["package"]
    }
    pinned = {}
    for line in (BACKEND / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.lstrip().startswith(("#", "--")):
            name, _, rest = line.partition("==")
            pinned[canonicalize_name(name.strip())] = rest.split()[0].strip()
    assert pinned, "requirements.txt is empty"
    assert {n: v for n, v in pinned.items() if lock.get(n) != v} == {}, (
        "requirements.txt is out of date: run "
        "uv export --frozen --no-dev --no-emit-project --format requirements-txt "
        "-o requirements.txt"
    )
    for name in ("fastapi", "openpyxl", "psycopg", "uvloop"):
        assert name in pinned
