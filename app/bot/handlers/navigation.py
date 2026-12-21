from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import form_screens as fs
from app.bot import privacy_screens as ps
from app.bot import screens
from app.bot.callbacks import Nav, Screen
from app.services.container import AppServices


async def to_home(callback: CallbackQuery, bot: Bot, left_form: bool = False) -> None:
    await callback.answer()
    await screens.show(callback, bot, fs.menu_draft_kept() if left_form else screens.home())


async def to_files(callback: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    await callback.answer()
    await screens.show(callback, bot, await screens.files_list(session))


async def to_privacy(callback: CallbackQuery, bot: Bot, services: AppServices) -> None:
    await callback.answer()
    await screens.show(callback, bot, ps.privacy(services.privacy.policy))


def build_router() -> Router:
    router = Router(name="navigation")
    router.callback_query.register(to_home, Nav.filter(F.screen == Screen.HOME))
    router.callback_query.register(to_files, Nav.filter(F.screen == Screen.FILES))
    router.callback_query.register(to_privacy, Nav.filter(F.screen == Screen.PRIVACY))
    return router
