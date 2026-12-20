from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.handlers import errors, fallback, files, navigation, start
from app.bot.middlewares import PrivateChatSessionMiddleware
from app.storage import FileStorage
from app.texts import fa

ALLOWED_UPDATES = ["message", "callback_query", "my_chat_member"]


def build_dispatcher(
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    referral_sources: frozenset[str],
) -> Dispatcher:
    """The same dispatcher runs in production and in tests."""
    dp = Dispatcher(file_storage=file_storage, referral_sources=referral_sources)
    dp.update.outer_middleware(PrivateChatSessionMiddleware(sessionmaker))
    dp.include_routers(
        start.build_router(),
        navigation.build_router(),
        files.build_router(),
        fallback.build_router(),  # last: catches whatever the others did not handle
    )
    dp.errors.register(errors.on_error)
    return dp


def build_bot(token: str, session: BaseSession | None = None, proxy: str | None = None) -> Bot:
    if session is None and proxy:
        session = AiohttpSession(proxy=proxy)
    return Bot(token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


BOT_COMMANDS = [
    BotCommand(command="start", description=fa.COMMAND_START),
    BotCommand(command="menu", description=fa.COMMAND_MENU),
    BotCommand(command="privacy", description=fa.COMMAND_PRIVACY),
]
