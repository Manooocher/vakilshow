"""Free file catalogue: listing, idempotent delivery and adding files."""

import asyncio
import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import FreeFile
from app.repositories import catalog as repo
from app.storage import FileStorage

logger = logging.getLogger(__name__)

# Bots may send documents of up to 50 MB (Bot API sendDocument); keep a margin.
MAX_FREE_FILE_BYTES = 45 * 1024 * 1024
PDF_MIME = "application/pdf"
CODE_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
MAX_TITLE = 128
MAX_FILENAME = 128
# AC-27: catalogue text must not carry prices or payment instructions.
PAYMENT_WORDS = re.compile(r"قیمت|تومان|ریال|کارت|پرداخت|شماره حساب|شبا")
CARD_NUMBER = re.compile(r"(?:\d[ -]?){16}|(?:[۰-۹][ -]?){16}")


class InvalidFileError(ValueError):
    pass


@dataclass(frozen=True)
class Unavailable:
    pass


@dataclass(frozen=True)
class AlreadySent:
    pass


@dataclass(frozen=True)
class Ready:
    delivery_id: int
    file: FreeFile
    document: str | bytes  # cached Telegram file_id, or the verified bytes for the first upload


async def list_files(session: AsyncSession) -> Sequence[FreeFile]:
    return await repo.list_active(session)


async def get_file(session: AsyncSession, file_id: int) -> FreeFile | None:
    return await repo.get_active(session, file_id)


async def start_delivery(
    session: AsyncSession, storage: FileStorage, user_id: int, file_id: int, key: str
) -> Unavailable | AlreadySent | Ready:
    """Check the file may be sent and reserve the delivery. Only active catalogue files with
    an intact stored copy are sent; the (user, key) constraint stops a double tap."""
    file = await repo.get_active(session, file_id)
    if file is None:
        log_event(logger, "free_file.unavailable", user_id=user_id, file_id=file_id)
        return Unavailable()
    document: str | bytes
    if file.telegram_file_id:
        document = file.telegram_file_id
    else:
        data = await asyncio.to_thread(storage.read, file.storage_key)
        if data is None or hashlib.sha256(data).hexdigest() != file.sha256:
            log_event(
                logger,
                "free_file.integrity_failed",
                level=logging.ERROR,
                file_id=file.id,
                missing=data is None,
            )
            return Unavailable()
        document = data
    delivery_id = await repo.reserve_delivery(session, user_id, file.id, key)
    await session.commit()
    if delivery_id is None:
        return AlreadySent()
    return Ready(delivery_id=delivery_id, file=file, document=document)


async def finish_delivery(
    session: AsyncSession,
    ready: Ready,
    *,
    ok: bool,
    telegram_file_id: str | None = None,
    cached_id_rejected: bool = False,
) -> None:
    await repo.finish_delivery(session, ready.delivery_id, ok)
    if cached_id_rejected:
        # Telegram file ids belong to one bot, so a token change makes the cache useless.
        # Clearing it makes the next attempt upload the stored, verified bytes.
        await repo.clear_telegram_file_id(session, ready.file.id)
    if ok and telegram_file_id and not ready.file.telegram_file_id:
        await repo.cache_telegram_file_id(session, ready.file.id, telegram_file_id)
    await session.commit()
    log_event(
        logger,
        "free_file.sent" if ok else "free_file.send_failed",
        level=logging.INFO if ok else logging.WARNING,
        delivery_id=ready.delivery_id,
        file_id=ready.file.id,
    )


def validate_pdf(filename: str, data: bytes) -> None:
    if not filename.lower().endswith(".pdf"):
        raise InvalidFileError("only .pdf files are accepted")
    if not data:
        raise InvalidFileError("file is empty")
    if len(data) > MAX_FREE_FILE_BYTES:
        raise InvalidFileError(f"file is larger than {MAX_FREE_FILE_BYTES} bytes")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
        raise InvalidFileError("content is not a PDF")


def validate_catalogue_text(*, code: str, title: str, description: str, filename: str) -> None:
    if not CODE_PATTERN.fullmatch(code):
        raise InvalidFileError("code must be lowercase letters, digits, - or _ (max 64)")
    if not title.strip() or len(title) > MAX_TITLE:
        raise InvalidFileError(f"title must be 1-{MAX_TITLE} characters")
    if len(filename) > MAX_FILENAME:
        raise InvalidFileError(f"file name must be at most {MAX_FILENAME} characters")
    for value in (title, description):
        if PAYMENT_WORDS.search(value) or CARD_NUMBER.search(value):
            raise InvalidFileError("free files must not mention prices or payment")


async def add_file(
    session: AsyncSession,
    storage: FileStorage,
    *,
    code: str,
    title: str,
    description: str,
    filename: str,
    data: bytes,
    is_sample: bool = False,
    is_active: bool = True,
    sort_order: int = 0,
) -> FreeFile:
    validate_pdf(filename, data)
    validate_catalogue_text(code=code, title=title, description=description, filename=filename)
    if await repo.get_by_code(session, code) is not None:
        raise InvalidFileError(f"a file with code {code!r} already exists")
    key = await asyncio.to_thread(storage.save, data)
    file = FreeFile(
        code=code,
        title=title,
        description=description,
        display_filename=filename,
        mime_type=PDF_MIME,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=key,
        is_active=is_active,
        is_sample=is_sample,
        sort_order=sort_order,
    )
    session.add(file)
    try:
        await session.commit()
    except Exception:
        await session.rollback()
        await asyncio.to_thread(storage.delete, key)  # leave no orphan file on disk
        raise
    log_event(logger, "free_file.added", file_id=file.id, is_sample=is_sample)
    return file
