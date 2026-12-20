"""Registered last: anything the other routers did not handle."""

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot import screens
from app.models import User
from app.services import users
from app.texts import fa


async def unknown_text(message: Message) -> None:
    # The text is neither stored nor logged.
    await message.answer(fa.UNKNOWN_TEXT, reply_markup=kb.to_main_menu())


async def non_text(message: Message) -> None:
    # Files, photos, voice and the rest are not downloaded.
    await message.answer(fa.NON_TEXT_MESSAGE, reply_markup=kb.to_main_menu())


async def expired_button(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer(fa.EXPIRED_BUTTON_TOAST)
    await screens.show(callback, bot, screens.home())


async def membership_changed(
    event: ChatMemberUpdated, session: AsyncSession, db_user: User
) -> None:
    status = event.new_chat_member.status
    if status == "kicked":
        await users.set_blocked(session, db_user, blocked=True)
    elif status == "member" and db_user.status == "blocked_bot":
        await users.set_blocked(session, db_user, blocked=False)


def build_router() -> Router:
    router = Router(name="fallback")
    router.message.register(unknown_text, F.text)
    router.message.register(non_text)
    router.callback_query.register(expired_button)
    router.my_chat_member.register(membership_changed)
    return router
