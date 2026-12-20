"""What a person may upload as a document: PDF, JPEG or PNG, checked by content and name.

Limits: Telegram lets bots download files of up to 20 MB (getFile); the cap stays below it.
"""

from pathlib import PurePosixPath

PDF = "application/pdf"
JPEG = "image/jpeg"
PNG = "image/png"

MAX_DOCUMENT_BYTES = 15 * 1024 * 1024
MAX_DOCUMENTS = 10

_EXTENSIONS = {".pdf": PDF, ".jpg": JPEG, ".jpeg": JPEG, ".png": PNG}
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def type_from_name(filename: str | None) -> str | None:
    """The type a file name claims. None for a missing name or any other extension."""
    if not filename:
        return None
    return _EXTENSIONS.get(PurePosixPath(filename.lower()).suffix)


def type_from_content(data: bytes) -> str | None:
    if data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]:
        return PDF
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    if data.startswith(_PNG_SIGNATURE):
        return PNG
    return None


def too_big(size: int | None) -> bool:
    return size is not None and size > MAX_DOCUMENT_BYTES
