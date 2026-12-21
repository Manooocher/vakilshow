import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.handlers import (
    customer_cases,
    errors,
    fallback,
    files,
    inputs,
    my_requests,
    navigation,
    privacy,
    request_form,
    staff,
    start,
    support,
)
from app.bot.middlewares import FormFocusMiddleware, PrivateChatSessionMiddleware, RateLimiter
from app.services.container import AppServices
from app.storage import FileStorage
from app.texts import fa

ALLOWED_UPDATES = ["message", "callback_query", "my_chat_member"]
# Uploads are held in memory while checked and encrypted (at most 15 MB each); an album of
# ten files would otherwise download all at once.
PARALLEL_DOWNLOADS = 3


def build_dispatcher(
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    referral_sources: frozenset[str],
    services: AppServices,
    *,
    rate_limit: RateLimiter | None = None,
) -> Dispatcher:
    """The same dispatcher runs in production and in tests (tests give no rate limit unless
    they test it: a scripted conversation sends faster than a person)."""
    dp = Dispatcher(
        file_storage=file_storage,
        referral_sources=referral_sources,
        services=services,
        intake=services.intake,
        download_slots=asyncio.Semaphore(PARALLEL_DOWNLOADS),
    )
    dp.update.outer_middleware(PrivateChatSessionMiddleware(sessionmaker, rate_limit))
    focus = FormFocusMiddleware(services.intake, services.inputs)
    dp.message.outer_middleware(focus)
    dp.callback_query.outer_middleware(focus)
    dp.include_routers(
        start.build_router(),
        staff.build_router(),
        # Before the form: the phone keyboard's buttons must not be read as form answers.
        customer_cases.build_router(),
        support.build_router(),
        privacy.build_router(),
        navigation.build_router(),
        files.build_router(),
        request_form.build_router(),
        inputs.build_router(),
        my_requests.build_router(),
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
