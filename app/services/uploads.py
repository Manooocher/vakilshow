"""What a person may upload as a document: PDF, JPEG or PNG, checked by content and name.

The content check follows each format's structure, not only its first bytes, so a file that
merely starts like an image is refused; a PDF with active content (scripts, launch actions,
embedded files) is refused too (security review, slice 6, F4). This is not a virus scan:
docs/security/threat-review.md lists what it does not catch.

Limits: Telegram lets bots download files of up to 20 MB (getFile); the cap stays below it.
"""

import re
import zlib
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


# PDF names that run code, open other programs or carry other files.
ACTIVE_PDF_NAMES = frozenset(
    {b"JavaScript", b"JS", b"Launch", b"EmbeddedFile", b"EmbeddedFiles", b"RichMedia", b"XFA"}
)
_PDF_NAME = re.compile(rb"/([^\s/<>\[\]()%{}]+)")
_PDF_HEX = re.compile(rb"#([0-9A-Fa-f]{2})")
_PDF_STREAM = re.compile(rb"stream\r?\n(.*?)endstream", re.S)
# Inflated stream bytes scanned per file: a small file cannot unpack into gigabytes.
MAX_INFLATED = 64 * 1024 * 1024


def _jpeg_ok(data: bytes) -> bool:
    """Start of image, then well-formed marker segments up to the start of scan, then an end
    of image marker somewhere in the rest."""
    if not data.startswith(b"\xff\xd8"):
        return False
    at = 2
    while at < len(data):
        while at < len(data) and data[at] == 0xFF and at + 1 < len(data) and data[at + 1] == 0xFF:
            at += 1  # fill bytes
        if at + 4 > len(data) or data[at] != 0xFF:
            return False
        marker = data[at + 1]
        if marker < 0xC0 or marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            return False
        length = int.from_bytes(data[at + 2 : at + 4], "big")
        if length < 2 or at + 2 + length > len(data):
            return False
        if marker == 0xDA:  # start of scan: image data follows, then an end of image
            # (some cameras append data after it, so it need not be the last bytes)
            return b"\xff\xd9" in data[at + 2 + length :]
        at += 2 + length
    return False


def _png_ok(data: bytes) -> bool:
    """IHDR first, every chunk complete with a correct CRC, IEND last."""
    if not data.startswith(_PNG_SIGNATURE):
        return False
    at = len(_PNG_SIGNATURE)
    first = True
    while at + 12 <= len(data):
        length = int.from_bytes(data[at : at + 4], "big")
        kind = data[at + 4 : at + 8]
        end = at + 12 + length
        if end > len(data):
            return False
        crc = int.from_bytes(data[end - 4 : end], "big")
        if zlib.crc32(data[at + 4 : end - 4]) != crc:
            return False
        if first and (kind != b"IHDR" or length != 13):
            return False
        first = False
        if kind == b"IEND":
            return end == len(data)
        at = end
    return False


def _names(raw: bytes) -> set[bytes]:
    return {
        _PDF_HEX.sub(lambda m: bytes([int(m.group(1), 16)]), name)
        for name in _PDF_NAME.findall(raw)
    }


def pdf_is_active(data: bytes) -> bool:
    """Whether a PDF names active content, in its own text or in a compressed stream (where
    newer PDFs keep their objects). Streams that do not inflate (encrypted, other filters)
    are not read: a residual risk recorded in the threat review."""
    if _names(data) & ACTIVE_PDF_NAMES:
        return True
    budget = MAX_INFLATED
    for match in _PDF_STREAM.finditer(data):
        inflater = zlib.decompressobj()
        try:
            inflated = inflater.decompress(match.group(1), budget)
        except zlib.error:
            continue
        budget -= len(inflated)
        if _names(inflated) & ACTIVE_PDF_NAMES:
            return True
        if budget <= 0:
            return True  # far more than a document needs: treat as hostile
    return False


def type_from_content(data: bytes) -> str | None:
    if data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]:
        return PDF
    if _jpeg_ok(data):
        return JPEG
    if _png_ok(data):
        return PNG
    return None


def too_big(size: int | None) -> bool:
    return size is not None and size > MAX_DOCUMENT_BYTES
