"""Production start guard, heartbeat and health check."""

import io
import json
import logging
from datetime import date, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import __main__ as entry
from app.config import Settings
from app.crypto import generate_key
from app.logging import JsonFormatter
from app.models import ServiceHeartbeat
from app.repositories import heartbeat as hb_repo
from app.services import heartbeat
from app.startup_checks import (
    production_problems,
    text_hash,
    texts_awaiting_legal_review,
    texts_with_marker,
)
from app.texts import fa
from tests.conftest import MakeFile, MakeService
from tests.harness import FakeTelegram


async def test_production_problems_list_owner_content_samples_and_dev_password(
    settings: Settings, session: AsyncSession, make_file: MakeFile
) -> None:
    await make_file(sample=True)
    dev = settings.model_copy(
        update={"postgres_password": __import__("pydantic").SecretStr("dev-only-password")}
    )
    problems = await production_problems(dev, session)
    assert any("WELCOME" in p for p in problems)
    # Slice 5: retention periods (OD_D13) and the offline copy password are the OWNER's.
    for name in (
        "RETENTION_DRAFT_DAYS",
        "RETENTION_FINISHED_DAYS",
        "RETENTION_TICKET_DAYS",
        "OFFLINE_COPY_PASSWORD",
        # Slice 6: no backup without a key; how long backups stay is OD_D13.
        "BACKUP_PUBLIC_KEY",
        "BACKUP_RETENTION_DAYS",
    ):
        assert any(name in p for p in problems), name
    assert any("sample" in p for p in problems)
    assert any("development database password" in p for p in problems)


def test_owner_markers_are_found() -> None:
    assert {"WELCOME", "INTAKE_TERMS"} <= set(texts_with_marker())


async def test_production_refuses_to_start_before_touching_telegram(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    production = settings.model_copy(update={"app_env": "production"})
    with caplog.at_level(logging.ERROR, logger="app.__main__"):
        assert await entry.run(production) == 1  # no network: Telegram is never contacted
    reasons = [r.getMessage() for r in caplog.records]
    assert any("WELCOME still contains TODO_OWNER" in r for r in reasons)


async def test_owner_marker_in_active_catalogue_text_blocks_production(
    settings: Settings, session: AsyncSession, make_file: MakeFile
) -> None:
    await make_file(title="راهنمای TODO_OWNER")
    problems = await production_problems(settings, session)
    assert any("active free file still contains TODO_OWNER" in p for p in problems)


async def test_unreachable_telegram_at_start_does_not_crash(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A network outage at boot must not become a restart loop that resets the heartbeat."""
    from aiogram import Bot, Dispatcher
    from aiogram.exceptions import TelegramNetworkError
    from aiogram.methods import SetMyCommands

    async def unreachable(self: Bot, *args: object, **kwargs: object) -> bool:
        raise TelegramNetworkError(method=SetMyCommands(commands=[]), message="unreachable")

    async def polling_stops(self: Dispatcher, *args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr(Bot, "set_my_commands", unreachable)
    monkeypatch.setattr(Dispatcher, "start_polling", polling_stops)
    monkeypatch.setattr(entry, "production_problems", _no_problems)
    assert await entry.run(settings) == 0


async def _no_problems(*args: object) -> list[str]:
    return []


def beat(started_ago: int, beat_ago: int, tg_ago: int | None, now: datetime) -> ServiceHeartbeat:
    return ServiceHeartbeat(
        name="bot",
        started_at=now - timedelta(seconds=started_ago),
        last_beat_at=now - timedelta(seconds=beat_ago),
        last_telegram_ok_at=None if tg_ago is None else now - timedelta(seconds=tg_ago),
    )


@pytest.mark.parametrize(
    ("ages", "expected"),
    [
        (None, ["no heartbeat recorded"]),
        ((600, 10, 30), []),
        ((30, 10, None), []),  # just started: Telegram not checked yet
        ((600, 400, 30), ["heartbeat is stale"]),
        ((600, 10, None), ["telegram unreachable"]),
        ((3600, 10, 900), ["telegram unreachable"]),
    ],
)
def test_health_problems(ages: tuple[int, int, int | None] | None, expected: list[str]) -> None:
    # The record is built when the test runs, not when tests are collected: in a long run
    # "started 30 seconds ago" would otherwise be minutes old.
    now = heartbeat.now_utc()
    record = None if ages is None else beat(*ages, now)
    assert heartbeat.health_problems(record, now) == expected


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


async def test_sample_service_and_lawyer_block_production(
    settings: Settings, session: AsyncSession
) -> None:
    from app.services import legal_services

    assert await legal_services.seed_sample(session, date.today()) is True
    assert await legal_services.seed_sample(session, date.today()) is False, "idempotent"
    problems = await production_problems(settings, session)
    assert not any("sample legal service" in p for p in problems), "seeded inactive"
    await activate_sample(session)
    problems = await production_problems(settings, session)
    assert "1 sample legal service(s) are active" in problems
    assert "1 sample lawyer(s) provide an active service" in problems


async def activate_sample(session: AsyncSession) -> None:
    """What the OWNER does in the panel: link the sample lawyer to an ADMIN, verify the
    licence, switch the service on (through the licence gate)."""
    from app.models import Provider
    from app.repositories import staff as staff_repo
    from app.services import lawyers, legal_services
    from tests.conftest import LAWYER_TG, OWNER_TG, get_staff

    now = heartbeat.now_utc()
    owner = await get_staff(session, OWNER_TG, "OWNER")
    lawyer = await get_staff(session, LAWYER_TG, "ADMIN")
    service = await staff_repo.services(session)
    provider = await session.get(Provider, service[0].provider_id)
    assert provider is not None
    provider.staff_member_id = lawyer.id
    await session.commit()
    licence = await staff_repo.latest_licence(session, provider.id)
    assert licence is not None
    assert await lawyers.verify_licence(session, owner, licence.id, now) == "ok"
    assert await lawyers.activate_service(session, owner, service[0].id, now) == "ok"
    assert service[0].code == legal_services.SAMPLE_SERVICE_CODE


async def test_owner_marker_in_active_service_text_blocks_production(
    settings: Settings, session: AsyncSession, make_service: MakeService
) -> None:
    await make_service(title="بررسی قرارداد TODO_OWNER")
    problems = await production_problems(settings, session)
    assert "an active legal service still contains TODO_OWNER" in problems


async def test_seeded_sample_service_accepts_requests_in_development(
    session: AsyncSession, tg: FakeTelegram
) -> None:
    from app.bot.callbacks import Nav, Screen
    from app.services import legal_services
    from app.texts import fa

    await legal_services.seed_sample(session, date.today())
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert tg.last_screen().text != fa.SAMPLE_SERVICE_TITLE, "inactive until the OWNER acts"
    await activate_sample(session)
    tg.clear()
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert (tg.last_screen().text or "").startswith(fa.SAMPLE_SERVICE_TITLE)


async def test_published_test_key_blocks_production(
    settings: Settings, session: AsyncSession
) -> None:
    """The test container's key is in compose.yaml, so it protects nothing."""
    problems = await production_problems(settings, session)
    assert "the published test encryption key is in use" in problems
    fresh = settings.model_copy(update={"data_encryption_key": SecretStr(generate_key())})
    assert "the published test encryption key is in use" not in await production_problems(
        fresh, session
    )


# Legal review gate (owner's requests after slice 6): these texts stay out of production
# until the owner confirms their legal review, and any later change needs a new review.
UNDER_REVIEW = ("PRIVACY", "PHONE_ASK", "DELETE_CONFIRM")


def test_the_owner_named_texts_are_under_review() -> None:
    assert set(UNDER_REVIEW) <= set(fa.LEGAL_REVIEW)


@pytest.mark.parametrize("name", UNDER_REVIEW)
async def test_a_text_blocks_production_until_its_review_is_recorded(
    settings: Settings, session: AsyncSession, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setitem(fa.LEGAL_REVIEW, name, None)
    problems = await production_problems(settings, session)
    assert any(p.startswith(f"text {name} awaits the owner's legal review") for p in problems)

    monkeypatch.setitem(fa.LEGAL_REVIEW, name, text_hash(name))
    problems = await production_problems(settings, session)
    assert not any(f"text {name} " in p for p in problems)

    # The approved wording changes: the approval no longer covers it.
    monkeypatch.setattr(fa, name, getattr(fa, name) + "\nیک جملهٔ تازه.")
    assert name in texts_awaiting_legal_review()


async def test_production_start_is_refused_while_a_text_awaits_review(
    settings: Settings, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in UNDER_REVIEW:
        monkeypatch.setitem(fa.LEGAL_REVIEW, name, None)
    production = settings.model_copy(update={"app_env": "production"})
    with caplog.at_level(logging.ERROR, logger="app.__main__"):
        assert await entry.run(production) == 1
    for name in UNDER_REVIEW:
        assert any(
            f"{name} awaits the owner's legal review" in r.getMessage() for r in caplog.records
        ), name


def test_every_text_under_review_exists() -> None:
    for name in fa.LEGAL_REVIEW:
        assert isinstance(getattr(fa, name), str), name
