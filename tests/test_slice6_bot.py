"""Slice 6 in the bot: the OWNER's backup panel (ک۵۱), the alerts (ک۵۲, ک۵۳), the rate limit
(ع۱, ع۲) and leaving groups (ع۳)."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from aiogram.methods import AnswerCallbackQuery, LeaveChat, SendMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import backup_text
from app.bot.callbacks import StaffAct
from app.bot.dispatcher import build_bot, build_dispatcher
from app.bot.middlewares import RateLimiter
from app.crypto import Cipher
from app.models import BackupRun, Notification, User
from app.persian import jalali_datetime
from app.services import heartbeat
from app.services.backups import Backups
from app.services.container import AppServices
from app.storage import FileStorage
from app.texts import fa
from tests.case_helpers import last_inline, lawyer, owner, run_worker, s, sent_to
from tests.conftest import LAWYER_TG, OWNER_TG, make_tg
from tests.harness import FakeTelegram, RecordingSession

BACKUPS = Backups(configured=True, keep_days=None, alert_hours=26)


def ok_run(hours_ago: float, **extra: object) -> BackupRun:
    when = heartbeat.now_utc() - timedelta(hours=hours_ago)
    values: dict[str, object] = {
        "status": "ok",
        "started_at": when,
        "finished_at": when,
        "file_name": f"backup-{when:%Y%m%dT%H%M%SZ}.vkb",
        "size_bytes": 3 * 1024 * 1024,
        "sha256": "a" * 64,
        "records": 1234,
        "files": 12,
    }
    values.update(extra)
    return BackupRun(**values)


def failed_run(hours_ago: float, reason: str = "dump") -> BackupRun:
    when = heartbeat.now_utc() - timedelta(hours=hours_ago)
    return BackupRun(status="failed", reason=reason, started_at=when, finished_at=when)


# The panel


async def test_owner_sees_the_backup_panel(
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    services: AppServices,
) -> None:
    tg = make_tg(sessionmaker, file_storage, replace(services, backups=BACKUPS))
    await owner(session)
    good = ok_run(2, restore_checked_at=heartbeat.now_utc(), restore_ok=True)
    session.add_all([failed_run(30), good, failed_run(1, "space")])
    await session.commit()
    await tg.press(OWNER_TG, s(StaffAct.BACKUP))
    text = last_inline(tg).text or ""
    assert good.finished_at is not None
    assert backup_text.last_good(good.finished_at, 3 * 1024 * 1024, 1234, 12) in text
    assert "۳ مگابایت" in text
    assert fa.BACKUP_REASON_SPACE in text  # the failure after the last good one
    assert fa.BACKUP_REASON_DUMP not in text  # an older failure is not shown
    assert "درست بود" in text


async def test_owner_home_has_the_backup_button(tg: FakeTelegram, session: AsyncSession) -> None:
    await owner(session)
    await tg.press(OWNER_TG, s(StaffAct.HOME))
    markup = last_inline(tg).reply_markup
    assert markup is not None
    labels = [b.text for row in markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert fa.BTN_STAFF_BACKUP in labels


async def test_panel_says_when_the_key_is_not_set(tg: FakeTelegram, session: AsyncSession) -> None:
    await owner(session)
    await tg.press(OWNER_TG, s(StaffAct.BACKUP))
    assert fa.BACKUP_UNCONFIGURED in (last_inline(tg).text or "")


async def test_a_lawyer_cannot_open_the_backup_panel(
    tg: FakeTelegram, session: AsyncSession, services: AppServices
) -> None:
    await owner(session)
    member = await lawyer(session)
    await tg.press(LAWYER_TG, s(StaffAct.BACKUP))
    toasts = tg.of_type(AnswerCallbackQuery)
    assert toasts[-1].text == fa.STAFF_ROLE_TOAST
    assert all(fa.BTN_STAFF_BACKUP not in (m.text or "") for m in tg.of_type(SendMessage))
    # The service refuses too, not only the button handler.
    assert await services.backups.panel(session, member) is None


async def test_a_former_owner_cannot_open_the_panel(
    session: AsyncSession, services: AppServices
) -> None:
    boss = await owner(session)
    boss.is_active = False
    await session.commit()
    assert await services.backups.panel(session, boss) is None


# Alerts


async def test_a_failed_backup_is_announced_once(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await owner(session)
    run = failed_run(0.5, "dump")
    session.add(run)
    await session.commit()
    now = heartbeat.now_utc()
    assert await BACKUPS.alerts(session, now) == 1
    await BACKUPS.alerts(session, now)  # the next hourly check
    sent = await session.scalars(
        select(Notification).where(Notification.template_key == "backup_failed")
    )
    assert len(sent.all()) == 1
    await run_worker(tg, sessionmaker, cipher)
    assert run.finished_at is not None
    expected = fa.BACKUP_FAILED_NOTICE.format(
        date=jalali_datetime(run.finished_at), reason=fa.BACKUP_REASON_DUMP, last=fa.BACKUP_NEVER
    )
    assert [m.text for m in sent_to(tg, OWNER_TG)] == [expected]


async def test_an_old_failure_before_a_good_backup_is_not_announced(
    session: AsyncSession,
) -> None:
    await owner(session)
    session.add_all([failed_run(5), ok_run(2)])
    await session.commit()
    assert await BACKUPS.alerts(session, heartbeat.now_utc()) == 0


async def test_no_backup_for_too_long_is_announced(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await owner(session)
    good = ok_run(30)
    session.add(good)
    await session.commit()
    now = heartbeat.now_utc()
    assert await BACKUPS.alerts(session, now) == 1
    assert await BACKUPS.alerts(session, now + timedelta(hours=1)) == 1  # same key: no repeat
    await run_worker(tg, sessionmaker, cipher)
    assert good.finished_at is not None
    expected = fa.BACKUP_STALE_NOTICE.format(
        hours="۲۶", last=backup_text.last_good(good.finished_at, 3 * 1024 * 1024, 1234, 12)
    )
    assert [m.text for m in sent_to(tg, OWNER_TG)] == [expected]


async def test_a_stale_warning_is_dropped_when_a_backup_succeeds_first(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await owner(session)
    session.add(ok_run(30))
    await session.commit()
    await BACKUPS.alerts(session, heartbeat.now_utc())
    session.add(ok_run(0))
    await session.commit()
    await run_worker(tg, sessionmaker, cipher)
    assert sent_to(tg, OWNER_TG) == []


async def test_no_stale_warning_while_backups_are_not_configured(session: AsyncSession) -> None:
    await owner(session)
    unconfigured = Backups(configured=False, keep_days=None, alert_hours=26)
    later = heartbeat.now_utc() + timedelta(days=10)
    assert await unconfigured.alerts(session, later) == 0


async def test_never_backed_up_counts_from_when_the_owner_was_added(
    session: AsyncSession,
) -> None:
    await owner(session)
    now = heartbeat.now_utc()
    assert await BACKUPS.alerts(session, now + timedelta(hours=25)) == 0
    assert await BACKUPS.alerts(session, now + timedelta(hours=27)) == 1


# Rate limit


def limited(
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    services: AppServices,
    limiter: RateLimiter,
) -> FakeTelegram:
    recording = RecordingSession()
    bot = build_bot("123456:TEST-TOKEN-not-a-real-token-AAAAAAAAAAA", session=recording)
    dp = build_dispatcher(
        sessionmaker, FileStorage(tmp_path / "files"), frozenset(), services, rate_limit=limiter
    )
    return FakeTelegram(dp, bot, recording)


async def test_too_many_messages_get_one_notice_then_silence(
    sessionmaker: async_sessionmaker[AsyncSession], tmp_path: Path, services: AppServices
) -> None:
    clock = [1000.0]
    tg = limited(sessionmaker, tmp_path, services, RateLimiter(5, clock=lambda: clock[0]))
    for _ in range(5):
        await tg.send_text(111, "/start")
    assert len(sent_to(tg, 111)) == 5
    await tg.send_text(111, "/start")
    assert sent_to(tg, 111)[-1].text == fa.RATE_LIMITED
    for _ in range(3):
        await tg.send_text(111, "/start")
    assert len(sent_to(tg, 111)) == 6  # nothing more in this minute
    await tg.send_text(222, "/start")  # another person is not affected
    assert len(sent_to(tg, 222)) == 1
    clock[0] += 60
    await tg.send_text(111, "/start")
    assert sent_to(tg, 111)[-1].text != fa.RATE_LIMITED


async def test_too_many_clicks_get_one_toast(
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    services: AppServices,
    session: AsyncSession,
) -> None:
    clock = [0.0]
    tg = limited(sessionmaker, tmp_path, services, RateLimiter(5, clock=lambda: clock[0]))
    await owner(session)  # staff are limited too
    for _ in range(8):
        await tg.press(OWNER_TG, s(StaffAct.HOME))
    toasts = [a.text for a in tg.of_type(AnswerCallbackQuery) if a.text == fa.RATE_LIMITED_TOAST]
    assert toasts == [fa.RATE_LIMITED_TOAST]
    assert len([r for r in tg.requests if not isinstance(r, AnswerCallbackQuery)]) == 5


async def test_refused_updates_touch_nothing(
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    services: AppServices,
    session: AsyncSession,
) -> None:
    tg = limited(sessionmaker, tmp_path, services, RateLimiter(5, clock=lambda: 0.0))
    for _ in range(5):
        await tg.send_text(111, "/start")
    before = (await session.scalars(select(User))).one().last_seen_at
    await tg.send_text(111, "/start")
    session.expire_all()
    assert (await session.scalars(select(User))).one().last_seen_at == before


def test_the_limiter_forgets_old_windows() -> None:
    clock = [0.0]
    limiter = RateLimiter(1, clock=lambda: clock[0])
    for user in range(10_001):
        limiter.check(user)
    clock[0] = 61
    limiter.check(-1)
    assert len(limiter._windows) == 1


# Groups and channels


async def test_added_to_a_group_the_bot_leaves_without_a_word(
    tg: FakeTelegram, session: AsyncSession
) -> None:
    await tg.add_to_chat(111, -500, "supergroup", joined=True)
    await tg.add_to_chat(111, -600, "channel", joined=True)
    assert tg.requests == [LeaveChat(chat_id=-500), LeaveChat(chat_id=-600)]
    assert (await session.scalars(select(User))).all() == []


async def test_removed_from_a_group_nothing_is_done(tg: FakeTelegram) -> None:
    await tg.add_to_chat(111, -500, "group", joined=False)
    assert tg.requests == []


# AC-03 re-check (verifier slice 6, V10)


def _buttons(markup: object) -> dict[str, str]:
    rows = getattr(markup, "inline_keyboard", None) or []
    return {b.text: b.callback_data for row in rows for b in row}


async def test_every_slice6_screen_has_a_way_out(
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    services: AppServices,
    cipher: Cipher,
) -> None:
    """The backup panel and both alerts lead to the staff home, the staff home to the main
    menu, and /menu works from each."""
    tg = make_tg(sessionmaker, file_storage, replace(services, backups=BACKUPS))
    await owner(session)
    session.add(failed_run(0.5, "dump"))
    await session.commit()

    await tg.press(OWNER_TG, s(StaffAct.BACKUP))
    panel = _buttons(last_inline(tg).reply_markup)
    assert fa.BTN_STAFF_HOME in panel
    await tg.press(OWNER_TG, panel[fa.BTN_STAFF_HOME])
    home = _buttons(last_inline(tg).reply_markup)
    assert fa.BTN_STAFF_BACKUP in home
    assert fa.BTN_MAIN_MENU in home
    await tg.press(OWNER_TG, home[fa.BTN_MAIN_MENU])
    assert tg.last_screen().text == fa.MAIN_MENU

    now = heartbeat.now_utc()
    assert await BACKUPS.alerts(session, now) == 1  # the failed backup
    await run_worker(tg, sessionmaker, cipher)  # sent before a good backup makes it moot
    session.add(ok_run(40))
    await session.commit()
    await session.execute(
        BackupRun.__table__.delete().where(BackupRun.status == "failed")  # type: ignore[attr-defined]
    )
    await session.commit()
    assert await BACKUPS.alerts(session, now) == 1  # no backup for too long
    await run_worker(tg, sessionmaker, cipher)
    alerts = [m for m in sent_to(tg, OWNER_TG) if m.reply_markup is not None]
    assert len(alerts) == 2
    for alert in alerts:
        way = _buttons(alert.reply_markup)
        assert fa.BTN_STAFF_HOME in way, alert.text
        await tg.press(OWNER_TG, way[fa.BTN_STAFF_HOME])
        assert fa.BTN_STAFF_BACKUP in _buttons(last_inline(tg).reply_markup)
        await tg.send_text(OWNER_TG, "/menu")
        assert tg.last_screen().text == fa.MAIN_MENU
