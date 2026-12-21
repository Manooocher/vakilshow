"""Run the bot with long polling."""

import asyncio
import logging
import sys

from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError

from app.bot import worker
from app.bot.dispatcher import ALLOWED_UPDATES, BOT_COMMANDS, build_bot, build_dispatcher
from app.bot.middlewares import RateLimiter
from app.config import Settings, load
from app.db import create_engine, create_sessionmaker
from app.logging import configure_logging, log_event
from app.services import heartbeat, staff
from app.services.container import backup_view, build_services, retention_policy
from app.startup_checks import production_problems
from app.storage import FileStorage

logger = logging.getLogger("app")


async def run(settings: Settings) -> int:
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    async with sessionmaker() as session:
        problems = await production_problems(settings, session)
    if problems and settings.is_production:
        for problem in problems:
            logger.error("refusing to start in production: %s", problem)
        await engine.dispose()
        return 1
    if problems:
        log_event(
            logger, "startup.not_ready_for_production", level=logging.WARNING, count=len(problems)
        )

    proxy = settings.telegram_proxy_url
    bot = build_bot(
        settings.bot_token.get_secret_value(),
        proxy=proxy.get_secret_value() if proxy else None,
    )
    cipher = settings.cipher()
    offline = settings.offline_copy_password
    services = build_services(
        cipher,
        FileStorage(settings.uploads_dir),
        retention_policy(settings),
        offline_password=None if offline is None else offline.get_secret_value(),
        backups=backup_view(settings),
    )
    dp = build_dispatcher(
        sessionmaker,
        FileStorage(settings.files_dir),
        settings.allowed_sources(),
        services,
        rate_limit=RateLimiter(settings.rate_limit_per_minute),
    )
    stop = asyncio.Event()
    beat_task: asyncio.Task[None] | None = None
    work_task: asyncio.Task[None] | None = None
    try:
        await heartbeat.on_startup(sessionmaker, heartbeat.now_utc())
        async with sessionmaker() as session:
            await staff.sync_owner(session, settings.owner_telegram_id)
        try:
            await bot.set_my_commands(BOT_COMMANDS)
        except TelegramNetworkError:
            # Polling retries on its own; crashing here would hide an outage in a restart loop.
            log_event(logger, "telegram.unreachable_at_start", level=logging.WARNING)
        beat_task = asyncio.create_task(heartbeat.run(sessionmaker, bot, stop))
        work_task = asyncio.create_task(
            worker.run(bot, sessionmaker, cipher, stop, services.privacy, services.backups)
        )
        # Pending updates are processed, not dropped: they are messages people sent while
        # the bot was down.
        await dp.start_polling(bot, allowed_updates=ALLOWED_UPDATES, drop_pending_updates=False)
    finally:
        stop.set()
        if beat_task is not None:
            await beat_task
        if work_task is not None:
            await work_task
        await bot.session.close()
        await engine.dispose()
    return 0


def main() -> int:
    settings = load(Settings)
    configure_logging(
        settings.log_level,
        secrets=settings.secrets(),
    )
    try:
        return asyncio.run(run(settings))
    except KeyboardInterrupt:
        return 0
    except TelegramUnauthorizedError:
        log_event(logger, "telegram.token_rejected", level=logging.CRITICAL)
        return 1
    except Exception as exc:  # logged through the redacting formatter, never as a raw traceback
        log_event(
            logger, "bot.crashed", level=logging.CRITICAL, exc_info=exc, error=type(exc).__name__
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
