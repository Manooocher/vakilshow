from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import screens
from app.bot.callbacks import Nav, Screen


async def to_home(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    await screens.show(callback, bot, screens.home())


async def to_files(callback: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    await callback.answer()
    await screens.show(callback, bot, await screens.files_list(session))


async def to_request(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    await screens.show(callback, bot, screens.request_coming())


async def to_privacy(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    await screens.show(callback, bot, screens.privacy())


def build_router() -> Router:
    router = Router(name="navigation")
    router.callback_query.register(to_home, Nav.filter(F.screen == Screen.HOME))
    router.callback_query.register(to_files, Nav.filter(F.screen == Screen.FILES))
    router.callback_query.register(to_request, Nav.filter(F.screen == Screen.REQUEST))
    router.callback_query.register(to_privacy, Nav.filter(F.screen == Screen.PRIVACY))
    return router
