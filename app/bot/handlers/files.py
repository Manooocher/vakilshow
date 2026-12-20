import logging
from html import escape

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.types import BufferedInputFile, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot import screens
from app.bot.callbacks import NONCE_PATTERN, GetFile, OpenFile
from app.logging import log_event
from app.models import User
from app.services import catalog, users
from app.storage import FileStorage
from app.texts import fa

logger = logging.getLogger(__name__)


async def open_file(
    callback: CallbackQuery, callback_data: OpenFile, bot: Bot, session: AsyncSession
) -> None:
    file = await catalog.get_file(session, callback_data.file_id)
    if file is None:
        await callback.answer(fa.FILE_UNAVAILABLE_TOAST)
        await screens.show(callback, bot, await screens.files_list(session))
        return
    await callback.answer()
    await screens.show(callback, bot, screens.file_detail(file))


async def get_file(
    callback: CallbackQuery,
    callback_data: GetFile,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    file_storage: FileStorage,
) -> None:
    if not NONCE_PATTERN.fullmatch(callback_data.nonce):
        await callback.answer(fa.EXPIRED_BUTTON_TOAST)
        await screens.show(callback, bot, screens.home())
        return
    outcome = await catalog.start_delivery(
        session, file_storage, db_user.id, callback_data.file_id, callback_data.nonce
    )
    if isinstance(outcome, catalog.AlreadySent):
        await callback.answer(fa.FILE_ALREADY_SENT_TOAST)
        return
    if isinstance(outcome, catalog.Unavailable):
        await callback.answer(fa.FILE_UNAVAILABLE_TOAST)
        await screens.show(callback, bot, await screens.files_list(session))
        return

    await callback.answer(fa.FILE_SENDING_TOAST)
    file = outcome.file
    document = (
        outcome.document
        if isinstance(outcome.document, str)
        else BufferedInputFile(outcome.document, filename=file.display_filename)
    )
    chat_id = callback.from_user.id
    try:
        sent = await bot.send_document(chat_id, document, caption=escape(file.title))
    except TelegramForbiddenError:
        await catalog.finish_delivery(session, outcome, ok=False)
        await users.set_blocked(session, db_user, blocked=True)
        return
    except TelegramAPIError as exc:
        # A cached file id that Telegram rejects (for example after a token change) is
        # dropped so that the retry uploads the stored file.
        rejected = isinstance(outcome.document, str) and isinstance(exc, TelegramBadRequest)
        await catalog.finish_delivery(session, outcome, ok=False, cached_id_rejected=rejected)
        log_event(
            logger, "free_file.telegram_error", level=logging.WARNING, error=type(exc).__name__
        )
        await bot.send_message(chat_id, fa.FILE_SEND_FAILED, reply_markup=kb.send_failed(file.id))
        return
    telegram_file_id = sent.document.file_id if sent.document else None
    await catalog.finish_delivery(session, outcome, ok=True, telegram_file_id=telegram_file_id)
    await bot.send_message(
        chat_id, fa.FILE_SENT.format(title=escape(file.title)), reply_markup=kb.after_file()
    )


def build_router() -> Router:
    router = Router(name="files")
    router.callback_query.register(open_file, OpenFile.filter())
    router.callback_query.register(get_file, GetFile.filter())
    return router
