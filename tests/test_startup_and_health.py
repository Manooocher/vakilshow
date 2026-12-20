"""Production start guard, heartbeat and health check."""

import io
import json
import logging
from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import __main__ as entry
from app.config import Settings
from app.logging import JsonFormatter
from app.models import ServiceHeartbeat
from app.repositories import heartbeat as hb_repo
from app.services import heartbeat
from app.startup_checks import production_problems, texts_with_marker
from tests.conftest import MakeFile


async def test_production_problems_list_owner_content_samples_and_dev_password(
    settings: Settings, session: AsyncSession, make_file: MakeFile
) -> None:
    await make_file(sample=True)
    dev = settings.model_copy(
        update={"postgres_password": __import__("pydantic").SecretStr("dev-only-password")}
    )
    problems = await production_problems(dev, session)
    assert any("WELCOME" in p for p in problems)
    assert any("PRIVACY" in p for p in problems)
    assert any("sample" in p for p in problems)
    assert any("development database password" in p for p in problems)


def test_owner_markers_are_found() -> None:
    assert {"WELCOME", "PRIVACY"} <= set(texts_with_marker())


async def test_production_refuses_to_start_before_touching_telegram(settings: Settings) -> None:
    production = settings.model_copy(update={"app_env": "production"})
    assert await entry.run(production) == 1  # no network: Telegram is never contacted


def beat(started_ago: int, beat_ago: int, tg_ago: int | None) -> ServiceHeartbeat:
    now = heartbeat.now_utc()
    return ServiceHeartbeat(
        name="bot",
        started_at=now - timedelta(seconds=started_ago),
        last_beat_at=now - timedelta(seconds=beat_ago),
        last_telegram_ok_at=None if tg_ago is None else now - timedelta(seconds=tg_ago),
    )


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (None, ["no heartbeat recorded"]),
        (beat(600, 10, 30), []),
        (beat(30, 10, None), []),  # just started: Telegram not checked yet
        (beat(600, 400, 30), ["heartbeat is stale"]),
        (beat(600, 10, None), ["telegram unreachable"]),
        (beat(3600, 10, 900), ["telegram unreachable"]),
    ],
)
def test_health_problems(record: ServiceHeartbeat | None, expected: list[str]) -> None:
    assert heartbeat.health_problems(record, heartbeat.now_utc()) == expected


async def test_startup_reports_gap_and_possible_update_loss(
    sessionmaker: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    long_ago = heartbeat.now_utc() - timedelta(hours=30)
    await hb_repo.start(session, "bot", long_ago)
    await session.commit()

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app.services.heartbeat")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        await heartbeat.on_startup(sessionmaker, heartbeat.now_utc())
    finally:
        logger.removeHandler(handler)
    events = [json.loads(line)["event"] for line in stream.getvalue().splitlines()]
    assert events == ["bot.started", "bot.updates_possibly_lost"]
    record = await hb_repo.get(session, "bot")
    assert record is not None
    assert heartbeat.now_utc() - record.last_beat_at < timedelta(minutes=1)


async def test_beat_records_telegram_reachability(session: AsyncSession) -> None:
    now = heartbeat.now_utc()
    await hb_repo.beat(session, "bot", now, telegram_ok=False)
    await session.commit()
    record = await hb_repo.get(session, "bot")
    assert record is not None
    assert record.last_telegram_ok_at is None
    await hb_repo.beat(session, "bot", now, telegram_ok=True)
    await session.commit()
    record = await hb_repo.get(session, "bot")
    assert record is not None
    assert record.last_telegram_ok_at == now
