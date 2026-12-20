"""Heartbeat: shows whether the bot process runs and whether it reaches Telegram.

Telegram keeps undelivered updates for at most 24 hours, so a long outage loses messages.
"""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.logging import log_event
from app.models import ServiceHeartbeat
from app.repositories import heartbeat as repo
from app.services import reminders

logger = logging.getLogger(__name__)

NAME = "bot"
BEAT_INTERVAL = timedelta(seconds=30)
TELEGRAM_CHECK_INTERVAL = timedelta(seconds=60)
STALE_AFTER = timedelta(minutes=3)
TELEGRAM_STALE_AFTER = timedelta(minutes=5)
STARTUP_GRACE = timedelta(minutes=2)
UPDATES_AT_RISK_AFTER = timedelta(hours=20)


def now_utc() -> datetime:
    return datetime.now(UTC)


async def on_startup(sessionmaker: async_sessionmaker[AsyncSession], now: datetime) -> None:
    async with sessionmaker() as session:
        previous = await repo.last_beat(session, NAME)
        await repo.start(session, NAME, now)
        if previous is not None:
            await reminders.outage_notice(session, previous, now)
        await session.commit()
    if previous is None:
        log_event(logger, "bot.started", first_start=True)
        return
    gap = now - previous
    log_event(logger, "bot.started", first_start=False, gap_seconds=int(gap.total_seconds()))
    if gap > UPDATES_AT_RISK_AFTER:
        log_event(
            logger,
            "bot.updates_possibly_lost",
            level=logging.WARNING,
            gap_seconds=int(gap.total_seconds()),
        )


async def telegram_reachable(bot: Bot) -> bool:
    try:
        await bot.get_me(request_timeout=15)
    except TelegramNetworkError, TelegramAPIError, TimeoutError:
        return False
    return True


async def run(
    sessionmaker: async_sessionmaker[AsyncSession], bot: Bot, stop: asyncio.Event
) -> None:
    last_check: datetime | None = None
    was_ok = True
    while not stop.is_set():
        now = now_utc()
        telegram_ok = False
        if last_check is None or now - last_check >= TELEGRAM_CHECK_INTERVAL:
            last_check = now
            telegram_ok = await telegram_reachable(bot)
            if telegram_ok != was_ok:
                log_event(
                    logger,
                    "telegram.reachable" if telegram_ok else "telegram.unreachable",
                    level=logging.INFO if telegram_ok else logging.WARNING,
                )
                was_ok = telegram_ok
        try:
            async with sessionmaker() as session:
                await repo.beat(session, NAME, now_utc(), telegram_ok)
                await session.commit()
        except Exception as exc:  # the heartbeat must survive a database restart
            log_event(logger, "heartbeat.failed", level=logging.WARNING, error=type(exc).__name__)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=BEAT_INTERVAL.total_seconds())


def health_problems(beat: ServiceHeartbeat | None, now: datetime) -> list[str]:
    if beat is None:
        return ["no heartbeat recorded"]
    problems = []
    if now - beat.last_beat_at > STALE_AFTER:
        problems.append("heartbeat is stale")
    if now - beat.started_at > STARTUP_GRACE and (
        beat.last_telegram_ok_at is None or now - beat.last_telegram_ok_at > TELEGRAM_STALE_AFTER
    ):
        problems.append("telegram unreachable")
    return problems


async def telegram_ok_at(session: AsyncSession) -> datetime | None:
    """When the bot last reached Telegram, for the OWNER's panel."""
    row = await repo.get(session, NAME)
    return None if row is None else row.last_telegram_ok_at
