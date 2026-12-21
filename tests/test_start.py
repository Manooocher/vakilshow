"""Entry from a channel link: the source is recorded, the welcome explains the bot."""

import pytest
from aiogram.methods import LeaveChat, SendMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ReferralEvent, User
from app.texts import fa
from tests.harness import FakeTelegram


async def users_and_sources(session: AsyncSession) -> tuple[list[User], list[ReferralEvent]]:
    users = list(
        (await session.scalars(select(User).execution_options(populate_existing=True))).all()
    )
    events = list((await session.scalars(select(ReferralEvent))).all())
    return users, events


async def test_start_shows_welcome_with_menu(tg: FakeTelegram) -> None:
    await tg.send_text(111, "/start")
    sent = tg.of_type(SendMessage)
    assert len(sent) == 1
    assert sent[0].text == fa.WELCOME
    buttons = [b.text for row in sent[0].reply_markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert buttons == [
        fa.BTN_FILES,
        fa.BTN_REQUEST,
        fa.BTN_MY_REQUESTS,
        fa.BTN_SUPPORT,
        fa.BTN_PRIVACY,
    ]


async def test_welcome_says_what_the_bot_does_not_do() -> None:
    assert "نظر حقوقی نمی‌دهد" in fa.WELCOME
    assert "به این معنا نیست که دفتر پرونده را پذیرفته است" in fa.WELCOME


async def test_deep_link_source_is_recorded_once(tg: FakeTelegram, session: AsyncSession) -> None:
    await tg.send_text(111, "/start tg_channel")
    await tg.send_text(111, "/start tg_channel")
    await tg.send_text(111, "/start ig_bio")
    users, events = await users_and_sources(session)
    assert len(users) == 1
    assert users[0].first_source_code == "tg_channel"
    assert sorted(e.source_code for e in events) == ["ig_bio", "tg_channel"]


async def test_start_without_source_records_user_only(
    tg: FakeTelegram, session: AsyncSession
) -> None:
    await tg.send_text(111, "/start")
    users, events = await users_and_sources(session)
    assert len(users) == 1
    assert users[0].first_source_code is None
    assert events == []


@pytest.mark.parametrize(
    "value",
    ["09121234567", "Ali-Rezaei", "ali_rezaei_09121234567", "tg_channel_x", "contract_ali"],
)
async def test_unlisted_source_value_is_not_stored(
    tg: FakeTelegram, session: AsyncSession, value: str
) -> None:
    """Only codes on the allowlist are stored, so a link cannot plant a name or a number."""
    await tg.send_text(111, f"/start {value}")
    users, events = await users_and_sources(session)
    assert [e.source_code for e in events] == ["other"]
    assert users[0].first_source_code == "other"


async def test_user_profile_is_not_stored(tg: FakeTelegram, session: AsyncSession) -> None:
    await tg.send_text(111, "/start")
    columns = set(User.__table__.columns.keys())
    assert columns == {
        "id",
        "telegram_user_id",
        "status",
        "first_source_code",
        "created_at",
        "last_seen_at",
        "erased_at",  # when the person deleted their data (slice 5)
    }


async def test_group_chats_are_ignored(tg: FakeTelegram, session: AsyncSession) -> None:
    """Nothing is read or sent in a group; the bot only leaves it (slice 6, ع۳)."""
    await tg.send_text(-100, "/start", chat_type="group")
    assert tg.requests == [LeaveChat(chat_id=-100)]
    users, _ = await users_and_sources(session)
    assert users == []


async def test_blocking_and_returning(tg: FakeTelegram, session: AsyncSession) -> None:
    await tg.send_text(111, "/start")
    await tg.set_blocked(111, blocked=True)
    users, _ = await users_and_sources(session)
    assert users[0].status == "blocked_bot"
    await tg.set_blocked(111, blocked=False)
    users, _ = await users_and_sources(session)
    assert users[0].status == "active"
    await tg.set_blocked(111, blocked=True)
    await tg.send_text(111, "/start")
    users, _ = await users_and_sources(session)
    assert users[0].status == "active"
