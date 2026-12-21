"""Messages that carry case data: sent with protect_content (no forwarding or saving) and
deleted by the worker 24 hours later (docs/ux/flows.md, برش ۳ rules)."""

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import heartbeat, notifications


async def send(
    bot: Bot,
    session: AsyncSession,
    chat_id: int,
    text: str,
    markup: InlineKeyboardMarkup | None,
) -> Message:
    message = await bot.send_message(chat_id, text, reply_markup=markup, protect_content=True)
    await notifications.record_protected_message(
        session, chat_id, message.message_id, heartbeat.now_utc()
    )
    return message


async def show(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    rendered: tuple[str, InlineKeyboardMarkup | None],
) -> None:
    """Edit the message the button belongs to when it is itself protected (a staff screen).
    A button under anything else (a plain notice) gets a new protected message, so the
    screen is neither forwardable nor kept past 24 hours (security review, slice 6, F2)."""
    text, markup = rendered
    if isinstance(callback.message, Message) and callback.message.has_protected_content:
        try:
            await callback.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in exc.message:
                return
    await send(bot, session, callback.from_user.id, text, markup)
