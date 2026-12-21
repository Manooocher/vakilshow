"""Background work in the bot process: sends notifications, deletes protected messages after
24 hours, expires quotes whose time has passed, and once an hour queues licence reminders for
the OWNER. One loop, every few seconds.

Rows are claimed with SELECT … FOR UPDATE SKIP LOCKED and a short lease, then the network
call happens outside any transaction. If the process dies between sending and recording,
the lease runs out and the message is sent again: a repeated notice is better than a lost
one (docs/decisions.md).
"""

import asyncio
import contextlib
import logging
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import BufferedInputFile
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import case_screens as cs
from app.bot import offline_copy, privacy_screens
from app.crypto import Cipher
from app.logging import log_event
from app.models import Notification, ServiceRequest, User
from app.repositories import cases as cases_repo
from app.repositories import outbox as repo
from app.repositories import staff as staff_repo
from app.repositories import users as users_repo
from app.services import cases, heartbeat, notices, notifications, reminders, support
from app.services.backups import Backups
from app.services.privacy import Privacy

logger = logging.getLogger(__name__)

INTERVAL = timedelta(seconds=5)
REMINDER_INTERVAL = timedelta(hours=1)
BATCH = 20
LEASE = timedelta(minutes=2)
MAX_DELETE_ATTEMPTS = 5


async def deliver_due(
    bot: Bot, sessionmaker: async_sessionmaker[AsyncSession], cipher: Cipher, now: datetime
) -> int:
    """Send what is due. Returns how many were sent."""
    async with sessionmaker() as session:
        due = await repo.due(session, now, BATCH)
        claimed = [(n.id, n.attempts + 1) for n in due]
        for notification in due:
            await repo.update_notification(
                session,
                notification.id,
                attempts=notification.attempts + 1,
                next_attempt_at=now + LEASE,
            )
        await session.commit()
        sent = 0
        for notification_id, attempts in claimed:
            if await _deliver_one(bot, session, cipher, notification_id, attempts, now):
                sent += 1
    return sent


async def _retarget_ticket_notice(session: AsyncSession, notification: Notification) -> None:
    """A ticket notice to someone who can no longer see the ticket goes to the OWNER."""
    ticket_id = int(notification.params.get("ticket_id", 0))
    if await support.recipient_sees(session, notification.recipient_user_id, ticket_id):
        return
    owner = await staff_repo.active_owner(session)
    if owner is not None and owner.user_id != notification.recipient_user_id:
        notification.recipient_user_id = owner.user_id
        await session.flush()
        log_event(logger, "notification.retargeted", notification_id=notification.id)


async def _retarget_staff_notice(session: AsyncSession, notification: Notification) -> None:
    """A staff notice goes to whoever receives them now: if the lawyer was removed after the
    row was written, the OWNER gets it instead (verifier F3)."""
    if notification.template_key in notices.TICKET_STAFF_TEMPLATES:
        await _retarget_ticket_notice(session, notification)
        return
    if notification.template_key in notices.FOR_THE_OWNER:
        # Whoever is the OWNER now: after OWNER_TELEGRAM_ID changes, the former OWNER must
        # not get licence dates, outages or backup failures (security review, slice 6, F3).
        owner = await staff_repo.active_owner(session)
        if owner is not None and owner.user_id != notification.recipient_user_id:
            notification.recipient_user_id = owner.user_id
            await session.flush()
            log_event(logger, "notification.retargeted", notification_id=notification.id)
        return
    if notification.template_key not in notices.STAFF_TEMPLATES:
        return
    if notification.request_id is None:
        return
    request = await session.get(ServiceRequest, notification.request_id)
    if request is None:
        return
    service = await cases_repo.service_of(session, request)
    current = await notifications.staff_recipient(session, service)
    if current is not None and current != notification.recipient_user_id:
        notification.recipient_user_id = current
        await session.flush()
        log_event(logger, "notification.retargeted", notification_id=notification.id)


async def _deliver_one(
    bot: Bot,
    session: AsyncSession,
    cipher: Cipher,
    notification_id: int,
    attempts: int,
    now: datetime,
) -> bool:
    notification = await session.get(Notification, notification_id, populate_existing=True)
    if notification is None or notification.status != "pending":
        await session.commit()
        return False
    await _retarget_staff_notice(session, notification)
    recipient = await session.get(User, notification.recipient_user_id)
    if await notices.obsolete(session, notification):
        await session.commit()
        await _finish(session, notification_id, "failed", cases_repo.OBSOLETE)
        return False
    content = await notices.content(session, cipher, notification)
    await session.commit()
    if recipient is None or recipient.telegram_user_id is None or content is None:
        await _finish(session, notification_id, "failed", "missing")
        return False
    text, markup = cs.notice(content)
    try:
        await bot.send_message(recipient.telegram_user_id, text, reply_markup=markup)
    except TelegramForbiddenError:
        # The person blocked the bot: staff see it on the case (docs/ux/flows.md).
        await _finish(session, notification_id, "undeliverable", "forbidden")
        await users_repo.set_status(session, recipient.id, "blocked_bot")
        await session.commit()
        log_event(logger, "notification.undeliverable", notification_id=notification_id)
        return False
    except TelegramRetryAfter as exc:
        await repo.update_notification(
            session,
            notification_id,
            next_attempt_at=now + timedelta(seconds=exc.retry_after),
            attempts=attempts - 1,  # Telegram asked to wait; this try does not count
            last_error="retry_after",
        )
        await session.commit()
        return False
    except TelegramBadRequest as exc:
        reason = "chat_not_found" if "chat not found" in exc.message.lower() else "bad_request"
        status = "undeliverable" if reason == "chat_not_found" else "failed"
        await _finish(session, notification_id, status, reason)
        log_event(
            logger,
            "notification.failed",
            level=logging.WARNING,
            notification_id=notification_id,
            error=reason,
        )
        return False
    except (TelegramAPIError, TimeoutError, OSError) as exc:
        retry_at = notifications.next_attempt(attempts, now)
        if retry_at is None:
            await _finish(session, notification_id, "failed", type(exc).__name__)
            log_event(
                logger,
                "notification.failed",
                level=logging.WARNING,
                notification_id=notification_id,
                error=type(exc).__name__,
            )
        else:
            await repo.update_notification(
                session,
                notification_id,
                next_attempt_at=retry_at,
                last_error=type(exc).__name__[:64],
            )
            await session.commit()
        return False
    await repo.update_notification(
        session, notification_id, status="sent", sent_at=now, last_error=None
    )
    await session.commit()
    log_event(
        logger,
        "notification.sent",
        notification_id=notification_id,
        template=notification.template_key,
    )
    return True


async def _finish(session: AsyncSession, notification_id: int, status: str, error: str) -> None:
    await repo.update_notification(session, notification_id, status=status, last_error=error[:64])
    await session.commit()


async def delete_due_messages(
    bot: Bot, sessionmaker: async_sessionmaker[AsyncSession], now: datetime
) -> int:
    """Delete protected messages whose 24 hours are over. Returns how many were deleted."""
    async with sessionmaker() as session:
        due = await repo.due_deletions(session, now, BATCH)
        # The 48-hour limit counts from the real send time, not from the due time that
        # leases and retries move (F13).
        claimed = [(d.id, d.chat_id, d.message_id, d.sent_at, d.attempts + 1) for d in due]
        for deletion_id, _, _, _, attempts in claimed:
            await repo.update_deletion(
                session, deletion_id, attempts=attempts, delete_due_at=now + LEASE
            )
        await session.commit()
        deleted = 0
        for deletion_id, chat_id, message_id, sent_at, attempts in claimed:
            if now - sent_at >= notifications.DELETE_LIMIT:
                result = "too_old"
            else:
                try:
                    await bot.delete_message(chat_id, message_id)
                    result = "deleted"
                except TelegramBadRequest as exc:
                    text = exc.message.lower()
                    result = "gone" if "not found" in text else "refused"
                except TelegramAPIError, TimeoutError, OSError:
                    if attempts < MAX_DELETE_ATTEMPTS:
                        await repo.update_deletion(
                            session, deletion_id, delete_due_at=now + INTERVAL * 6
                        )
                        await session.commit()
                        continue
                    result = "failed"
            await repo.update_deletion(session, deletion_id, done_at=now, result=result)
            await session.commit()
            if result == "deleted":
                deleted += 1
            else:
                log_event(
                    logger,
                    "message.delete_not_done",
                    level=logging.WARNING,
                    deletion_id=deletion_id,
                    result=result,
                )
    return deleted


async def daily_offline_copy(
    bot: Bot, sessionmaker: async_sessionmaker[AsyncSession], privacy: Privacy, now: datetime
) -> bool:
    """Send every active OWNER the offline copy when the open cases changed (AC-28; flows.md
    ک۵۰). Checked hourly; a failed send is tried again the next hour. True if sent."""
    password = privacy.offline_password
    if password is None:
        return False
    async with sessionmaker() as session:
        rows = await privacy.open_cases(session, "bot")
        if rows is None:  # only a staff reader can be refused
            return False
        digest = await asyncio.to_thread(offline_copy.digest, rows, password)
        if not await privacy.daily_copy_due(session, digest, now):
            return False
        chats = await privacy.owner_chats(session)
        if not chats:
            return False
        page = await asyncio.to_thread(offline_copy.render, rows, password, now)
        any_sent = False
        for staff_id, chat in chats:
            try:
                await bot.send_document(
                    chat,
                    BufferedInputFile(page, filename=offline_copy.filename(now)),
                    caption=privacy_screens.offline_caption(now, len(rows), daily=True),
                )
                sent = True
            except TelegramAPIError as exc:
                sent = False
                log_event(
                    logger,
                    "offline_copy.send_failed",
                    level=logging.WARNING,
                    staff_id=staff_id,
                    error=type(exc).__name__,
                )
            any_sent = any_sent or sent
            await privacy.record_offline_copy(
                session,
                trigger="daily",
                staff_id=staff_id,
                open_count=len(rows),
                digest=digest,
                sent=sent,
            )
    return any_sent


async def privacy_jobs(
    bot: Bot, sessionmaker: async_sessionmaker[AsyncSession], privacy: Privacy, now: datetime
) -> None:
    """Hourly: the retention sweep once a day, and the offline copy when it is due."""
    async with sessionmaker() as session:
        due = await privacy.sweep_due(session, now)
    if due:
        await privacy.sweep(sessionmaker, now)
    await daily_offline_copy(bot, sessionmaker, privacy, now)


async def run_once(
    bot: Bot,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    now: datetime,
    *,
    reminders_due: bool = False,
    privacy: Privacy | None = None,
    backups: Backups | None = None,
) -> None:
    async with sessionmaker() as session:
        await cases.expire_due(session, now)
        if reminders_due:
            await reminders.licence_reminders(session, now)
            if backups is not None:
                await backups.alerts(session, now)
    await deliver_due(bot, sessionmaker, cipher, now)
    await delete_due_messages(bot, sessionmaker, now)
    if reminders_due and privacy is not None:
        await privacy_jobs(bot, sessionmaker, privacy, now)


async def run(
    bot: Bot,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    stop: asyncio.Event,
    privacy: Privacy | None = None,
    backups: Backups | None = None,
) -> None:
    last_reminders: datetime | None = None
    while not stop.is_set():
        now = heartbeat.now_utc()
        due = last_reminders is None or now - last_reminders >= REMINDER_INTERVAL
        try:
            await run_once(
                bot, sessionmaker, cipher, now, reminders_due=due, privacy=privacy, backups=backups
            )
            if due:
                last_reminders = now
        except Exception as exc:  # the loop must survive; logged by event name only
            log_event(logger, "worker.error", level=logging.ERROR, error=type(exc).__name__)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=INTERVAL.total_seconds())
