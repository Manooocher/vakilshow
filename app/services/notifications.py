"""Notification outbox: rows are written in the transaction of the change they announce.

A row holds a template key and ids, never text. The worker (app.bot.worker) renders the text
from the database at send time and delivers it with bounded retries.
"""

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LegalService
from app.repositories import outbox as repo
from app.repositories import staff as staff_repo

MAX_ATTEMPTS = 5
# Wait before attempts 2, 3, 4 and 5.
BACKOFF = (
    timedelta(seconds=30),
    timedelta(minutes=2),
    timedelta(minutes=10),
    timedelta(hours=1),
)
MESSAGE_LIFETIME = timedelta(hours=24)
# Telegram refuses to delete a bot's message older than 48 hours.
DELETE_LIMIT = timedelta(hours=48)


async def enqueue(
    session: AsyncSession,
    recipient_user_id: int,
    template_key: str,
    params: dict[str, int],
    idempotency_key: str,
    request_id: int | None = None,
) -> None:
    """Add a notification to the caller's transaction. A repeated key adds nothing."""
    await repo.add(
        session,
        recipient_user_id,
        template_key,
        params,
        f"{idempotency_key}:{recipient_user_id}",
        request_id,
    )


async def staff_recipient(session: AsyncSession, service: LegalService) -> int | None:
    """User id that receives staff notices for a service: its lawyer while active, else
    the OWNER (docs/ux/flows.md, برش ۳)."""
    if service.provider_id is not None:
        provider = await staff_repo.provider(session, service.provider_id)
        if provider is not None and provider.staff_member_id is not None:
            lawyer = await staff_repo.get(session, provider.staff_member_id)
            if lawyer is not None and lawyer.is_active:
                return lawyer.user_id
    owner = await staff_repo.active_owner(session)
    return None if owner is None else owner.user_id


async def notify_staff(
    session: AsyncSession,
    service: LegalService,
    template_key: str,
    request_id: int,
    idempotency_key: str,
) -> None:
    recipient = await staff_recipient(session, service)
    if recipient is not None:
        await enqueue(
            session,
            recipient,
            template_key,
            {"request_id": request_id},
            idempotency_key,
            request_id,
        )


def next_attempt(attempts: int, now: datetime) -> datetime | None:
    """When to try again after `attempts` failed tries; None once the limit is reached."""
    if attempts >= MAX_ATTEMPTS:
        return None
    return now + BACKOFF[min(attempts, len(BACKOFF)) - 1]


async def schedule_deletion(
    session: AsyncSession, chat_id: int, message_id: int, now: datetime
) -> None:
    await repo.schedule_deletion(session, chat_id, message_id, now, now + MESSAGE_LIFETIME)


async def record_protected_message(
    session: AsyncSession, chat_id: int, message_id: int, now: datetime
) -> None:
    """Remember a message with case data so the worker deletes it after 24 hours."""
    await schedule_deletion(session, chat_id, message_id, now)
    await session.commit()
