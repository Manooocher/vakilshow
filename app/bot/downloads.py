"""Files people send: cheap checks before downloading, and the download itself."""

import asyncio
import io
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import Message

from app.logging import log_event
from app.services import uploads

logger = logging.getLogger(__name__)

DOWNLOAD_TIMEOUT = 60


def incoming_file(message: Message) -> tuple[str, str, str | None, str] | str:
    """(file_id, file_unique_id, original name, claimed type) of a document or photo, or why
    it is refused without downloading: bad_type or too_big."""
    if message.document is not None:
        file_id, unique_id = message.document.file_id, message.document.file_unique_id
        size, name = message.document.file_size, message.document.file_name
        claimed = uploads.type_from_name(name)
    elif message.photo:
        largest = message.photo[-1]
        file_id, unique_id, size, name = (
            largest.file_id,
            largest.file_unique_id,
            largest.file_size,
            None,
        )
        claimed = uploads.JPEG
    else:
        return "bad_type"
    if claimed is None:
        return "bad_type"
    if uploads.too_big(size):
        return "too_big"
    return file_id, unique_id, name, claimed


async def download(bot: Bot, file_id: str, slots: asyncio.Semaphore) -> bytes | str:
    """The file's bytes, kept in memory only, or an error reason."""
    async with slots:
        try:
            file = await bot.get_file(file_id)
            if uploads.too_big(file.file_size) or file.file_path is None:
                return "too_big"
            buffer = io.BytesIO()
            await bot.download_file(file.file_path, buffer, timeout=DOWNLOAD_TIMEOUT)
        except TelegramBadRequest as exc:
            log_event(
                logger, "attachment.download_failed", level=logging.WARNING, error="bad_request"
            )
            return "too_big" if "too big" in exc.message.lower() else "download_failed"
        except (TelegramAPIError, TimeoutError, OSError) as exc:
            log_event(
                logger,
                "attachment.download_failed",
                level=logging.WARNING,
                error=type(exc).__name__,
            )
            return "download_failed"
    return buffer.getvalue()
