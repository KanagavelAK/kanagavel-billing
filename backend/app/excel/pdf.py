"""Turn a saved .xlsx bill into a PDF with LibreOffice (installed in the Docker image)."""

import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

_TIMEOUT_SECONDS = 180
# LibreOffice keeps its settings here. Using one folder makes every convert after the first
# much faster, but only one convert can use it at a time.
_PROFILE = Path(tempfile.gettempdir()) / "kanagavel-libreoffice"
_lock = threading.Lock()


class PdfError(Exception):
    """The PDF could not be made; the message is for the user."""


def excel_to_pdf(excel: Path) -> bytes:
    soffice = shutil.which("soffice")
    if soffice is None:
        raise PdfError("The PDF maker is not installed. Double-click update.bat and try again.")
    with _lock, tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "bill.xlsx"
        shutil.copyfile(excel, source)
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
