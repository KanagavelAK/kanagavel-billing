"""Scanned documents (signed bills, supplier bills): PDF, JPG or PNG files."""

from fastapi import HTTPException, UploadFile, status

MAX_SCAN_BYTES = 15 * 1024 * 1024  # phone photos can be large; Gmail allows 25 MB in total

# extension -> (content type, how the file starts)
SCAN_TYPES = {
    ".pdf": ("application/pdf", (b"%PDF",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".png": ("image/png", (b"\x89PNG",)),
}


def extension(path: str) -> str:
    return "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""


async def read_scan(file: UploadFile) -> tuple[bytes, str]:
    """The uploaded file's bytes and its extension (".jpeg" becomes ".jpg"), or a 4xx error."""
    ext = extension(file.filename or "")
    if ext not in SCAN_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Use a PDF, JPG or PNG file")
    data = await file.read(MAX_SCAN_BYTES + 1)
    if len(data) > MAX_SCAN_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is too big (max 15 MB)")
    if not data.startswith(SCAN_TYPES[ext][1]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This doesn't look like a {ext} file")
    return data, ".jpg" if ext == ".jpeg" else ext


def media_type(path: str) -> str:
    return SCAN_TYPES.get(extension(path), ("application/octet-stream",))[0]
