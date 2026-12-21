"""Notifications are written with the change they announce and sent by the worker with
bounded retries; protected messages are deleted after 24 hours."""

import io
from datetime import timedelta

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.methods import DeleteMessage, SendMessage
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import StaffAct
from app.crypto import Cipher
from app.models import Notification, PendingMessageDeletion, StaffMember, User
from app.services import heartbeat
from app.texts import fa
from tests.case_helpers import (
    case_button,
    labels,
    last_sent,
    later,
    notices,
    rows,
    run_worker,
    s,
    sent_to,
    submitted,
)
from tests.conftest import LAWYER_TG, OWNER_TG, MakeService
from tests.harness import FakeTelegram


def send_error(kind: type[Exception], message: str = "x", **extra: object) -> Exception:
    method = SendMessage(chat_id=1, text="x")
    return kind(method=method, message=message, **extra)  # type: ignore[call-arg]


async def test_new_request_is_announced_to_the_lawyer(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    [notice] = await notices(session, "new_request")
    assert notice.params == {"request_id": request.id}, "ids only, no text"
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    message = last_sent(tg, LAWYER_TG)
    assert message.text == fa.NEW_REQUEST_STAFF.format(code=request.tracking_code)
    assert labels(message.reply_markup) == [fa.BTN_OPEN_CASE]
    [notice] = await notices(session, "new_request")
    assert notice.status == "sent"
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    assert not sent_to(tg, LAWYER_TG), "sent once"


async def test_staff_notice_goes_to_the_owner_when_the_lawyer_is_inactive(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await submitted(tg, session)
    await session.execute(
        update(StaffMember).where(StaffMember.role == "ADMIN").values(is_active=False)
    )
    await session.commit()
    from sqlalchemy import select

    from app.models import LegalService
    from app.services import notifications

    service = (await session.scalars(select(LegalService))).one()
    owner_user = await notifications.staff_recipient(session, service)
    user = await session.get(User, owner_user)
    assert user is not None
    assert user.telegram_user_id == OWNER_TG


async def test_blocked_customer_is_marked_and_staff_see_it(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await run_worker(tg, sessionmaker, cipher)  # the staff notice of the new request
    await tg.press(LAWYER_TG, s(StaffAct.REJECT_YES, request.id, "capacity"))
    tg.session.failures[SendMessage] = send_error(
        TelegramForbiddenError, "Forbidden: bot was blocked by the user"
    )
    await run_worker(tg, sessionmaker, cipher)
    [rejected] = await notices(session, "request_rejected")
    assert (rejected.status, rejected.last_error) == ("undeliverable", "forbidden")
    customer = await session.get(User, rejected.recipient_user_id, populate_existing=True)
    assert customer is not None
    assert customer.status == "blocked_bot"
    tg.clear()
    await tg.press(LAWYER_TG, case_button(request.id))
    case = tg.of_type(SendMessage)[-1].text
    assert "هشدار: ۱ پیام به مراجع نرسید" in case
    await tg.send_text(LAWYER_TG, "/staff")
    assert "پیام‌هایی که به مراجع نرسید: ۱" in (tg.last_screen().text or "")


async def test_network_errors_are_retried_with_backoff_then_given_up(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    log_stream: io.StringIO,
) -> None:
    await make_service()
    await submitted(tg, session)
    now = heartbeat.now_utc()
    waits = []
    for attempt in range(1, 6):
        tg.session.failures[SendMessage] = TelegramNetworkError(
            method=SendMessage(chat_id=1, text="x"), message="timeout"
        )
        await run_worker(tg, sessionmaker, cipher, now)
        [notice] = await notices(session, "new_request")
        assert notice.attempts == attempt
        if attempt < 5:
            assert notice.status == "pending"
            waits.append(notice.next_attempt_at - now)
            now = notice.next_attempt_at
    assert waits == [
        timedelta(seconds=30),
        timedelta(minutes=2),
        timedelta(minutes=10),
        timedelta(hours=1),
    ]
    [notice] = await notices(session, "new_request")
    assert (notice.status, notice.last_error) == ("failed", "TelegramNetworkError")
    assert '"event": "notification.failed"' in log_stream.getvalue()


async def test_retry_after_is_honoured_and_not_counted(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await submitted(tg, session)
    now = heartbeat.now_utc()
    tg.session.failures[SendMessage] = TelegramRetryAfter(
        method=SendMessage(chat_id=1, text="x"), message="Too Many Requests", retry_after=42
    )
    await run_worker(tg, sessionmaker, cipher, now)
    [notice] = await notices(session, "new_request")
    assert notice.attempts == 0
    assert notice.next_attempt_at == now + timedelta(seconds=42)


async def test_bad_request_is_not_retried(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await submitted(tg, session)
    tg.session.failures[SendMessage] = send_error(TelegramBadRequest, "Bad Request: chat not found")
    await run_worker(tg, sessionmaker, cipher)
    [notice] = await notices(session, "new_request")
    assert (notice.status, notice.last_error) == ("undeliverable", "chat_not_found")


async def test_protected_messages_are_deleted_after_a_day(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    for _ in range(3):
        await tg.press(LAWYER_TG, case_button(request.id))
    deletions = await rows(session, PendingMessageDeletion)
    assert len(deletions) == 3
    # One was deleted by hand meanwhile; one is too old for Telegram (sent 49 hours ago:
    # the limit counts from the send time, F13).
    await session.execute(
        update(PendingMessageDeletion)
        .where(PendingMessageDeletion.id == deletions[2].id)
        .values(sent_at=later(hours=-49), delete_due_at=later(hours=-25))
    )
    await session.commit()
    tg.clear()
    await run_worker(tg, sessionmaker, cipher, later(hours=23))
    assert not tg.of_type(DeleteMessage), "not before 24 hours"
    assert (await rows(session, PendingMessageDeletion))[2].result == "too_old"

    tg.session.failures[DeleteMessage] = TelegramBadRequest(
        method=DeleteMessage(chat_id=1, message_id=1),
        message="Bad Request: message to delete not found",
    )
    await run_worker(tg, sessionmaker, cipher, later(hours=24, days=0) + timedelta(minutes=1))
    deleted = tg.of_type(DeleteMessage)
    assert len(deleted) == 2
    assert {d.chat_id for d in deleted} == {LAWYER_TG}
    results = sorted(d.result or "" for d in await rows(session, PendingMessageDeletion))
    assert results == ["deleted", "gone", "too_old"]


async def test_notification_rows_hold_no_case_text(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    await tg.send_text(LAWYER_TG, "لطفاً سند مالکیت را بفرستید.")
    from tests.case_helpers import tap

    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)
    for notice in await rows(session, Notification):
        assert all(isinstance(v, int) for v in notice.params.values()), notice.template_key


async def test_a_failed_message_to_staff_is_not_reported_as_one_to_the_customer(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """Verifier F4: the lawyer blocked the bot; the customer warning stays at zero."""
    await make_service()
    request = await submitted(tg, session)
    tg.session.failures[SendMessage] = send_error(
        TelegramForbiddenError, "Forbidden: bot was blocked by the user"
    )
    await run_worker(tg, sessionmaker, cipher)
    [notice] = await notices(session, "new_request")
    assert notice.status == "undeliverable"
    tg.clear()
    await tg.press(OWNER_TG, case_button(request.id))
    assert "پیام به مراجع نرسید" not in tg.of_type(SendMessage)[-1].text
    await tg.send_text(OWNER_TG, "/staff")
    assert "پیام‌هایی که به مراجع نرسید: ۰" in (tg.last_screen().text or "")


async def test_staff_notice_follows_a_lawyer_removed_before_sending(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """Verifier F3: the row was written for the lawyer; the lawyer is removed before the
    worker runs; the OWNER gets it and the removed lawyer does not."""
    from app.services import staff as staff_service
    from tests.case_helpers import lawyer, owner

    await make_service()
    request = await submitted(tg, session)
    boss = await owner(session)
    assert await staff_service.deactivate(session, boss, (await lawyer(session)).id, later())
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    assert not sent_to(tg, LAWYER_TG)
    assert last_sent(tg, OWNER_TG).text == fa.NEW_REQUEST_STAFF.format(code=request.tracking_code)
