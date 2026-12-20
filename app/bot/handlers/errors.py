import contextlib
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ErrorEvent

from app.bot import keyboards as kb
from app.logging import log_event
from app.texts import fa

logger = logging.getLogger(__name__)


async def on_error(event: ErrorEvent, bot: Bot) -> bool:
    update = event.update
    log_event(
        logger,
        "update.failed",
        level=logging.ERROR,
        exc_info=event.exception,
        update_id=update.update_id,
        error=type(event.exception).__name__,
    )
    chat_id: int | None = None
    if update.callback_query is not None:
        chat_id = update.callback_query.from_user.id
        with contextlib.suppress(TelegramAPIError):
            await update.callback_query.answer()
    elif update.message is not None and update.message.chat.type == "private":
        chat_id = update.message.chat.id
    if chat_id is not None:
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(chat_id, fa.UNEXPECTED_ERROR, reply_markup=kb.to_main_menu())
    return True
