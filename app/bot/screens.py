"""Screen rendering and the edit-or-send rule for navigation."""

from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot.callbacks import Screen
from app.models import FreeFile
from app.persian import file_size
from app.services import catalog
from app.texts import fa

type Rendered = tuple[str, InlineKeyboardMarkup]


def home() -> Rendered:
    return fa.MAIN_MENU, kb.main_menu()


def request_closed() -> Rendered:
    return fa.REQUEST_CLOSED.format(contact=fa.OFFICE_CONTACT), kb.back_to(Screen.HOME)


def privacy() -> Rendered:
    return fa.PRIVACY, kb.back_to(Screen.HOME)


async def files_list(session: AsyncSession) -> Rendered:
    files = await catalog.list_files(session)
    if not files:
        return fa.FILES_EMPTY, kb.back_to(Screen.HOME)
    return fa.FILES_LIST, kb.files_list(files)


def file_detail(file: FreeFile) -> Rendered:
    text = fa.FILE_DETAIL.format(
        title=escape(file.title),
        description=escape(file.description),
        kind=fa.FILE_KIND_PDF,
        size=file_size(file.size_bytes),
    )
    return text, kb.file_detail(file.id)


async def show(callback: CallbackQuery, bot: Bot, rendered: Rendered) -> None:
    """Navigation edits the message the button belongs to. If that is impossible (message
    deleted or too old), the screen arrives as a new message instead."""
    text, markup = rendered
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in exc.message:
                return
    await bot.send_message(callback.from_user.id, text, reply_markup=markup)
