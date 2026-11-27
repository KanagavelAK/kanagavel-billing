"""Turn a saved .xlsx bill into a PDF with LibreOffice (installed by setup.bat on Windows, and in
the Docker image). Excel isn't used: on a PC set to the US region it makes Letter-size PDFs,
whatever paper the bill asks for.
"""

import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from app.excel.repair import for_pdf

_TIMEOUT_SECONDS = 180
# LibreOffice keeps its settings here. Using one folder makes every convert after the first
# much faster, but only one convert can use it at a time.
_PROFILE = Path(tempfile.gettempdir()) / "kanagavel-libreoffice"
# Where the Windows installer puts it; soffice.com waits until the PDF is written.
_WINDOWS_SOFFICE = Path(r"C:\Program Files\LibreOffice\program\soffice.com")
_lock = threading.Lock()


class PdfError(Exception):
    """The PDF could not be made; the message is for the user."""


def _soffice() -> str | None:
    if sys.platform == "win32" and _WINDOWS_SOFFICE.is_file():
        return str(_WINDOWS_SOFFICE)
    return shutil.which("soffice")


def available() -> bool:
    """Whether this computer can make bill PDFs."""
    return _soffice() is not None


def _missing_message() -> str:
    if sys.platform == "win32":
        return "The PDF maker (LibreOffice) is not installed. Double-click setup.bat and try again."
    return "The PDF maker is not installed. Double-click update.bat and try again."


def excel_to_pdf(excel: Path, signature: bytes | None = None) -> bytes:
    if not available():
        raise PdfError(_missing_message())
    soffice = _soffice()
    with _lock, tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "bill.xlsx"
        source.write_bytes(for_pdf(excel.read_bytes(), signature))
        try:
            subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--norestore",
                    f"-env:UserInstallation={_PROFILE.as_uri()}",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    folder,
                    str(source),
                ],
                capture_output=True,
                timeout=_TIMEOUT_SECONDS,
                check=True,
            )
            return source.with_suffix(".pdf").read_bytes()
        except (OSError, subprocess.SubprocessError) as exc:
            raise PdfError("Could not make the PDF. Please try again.") from exc
