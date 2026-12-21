"""Notification outbox and the protected messages waiting to be deleted."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, PendingMessageDeletion


async def add(
    session: AsyncSession,
    recipient_user_id: int,
    template_key: str,
    params: dict[str, int],
    idempotency_key: str,
    request_id: int | None,
) -> None:
    await session.execute(
        insert(Notification)
        .values(
            recipient_user_id=recipient_user_id,
            request_id=request_id,
            template_key=template_key,
            params=params,
            idempotency_key=idempotency_key,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
    )


async def due(session: AsyncSession, now: datetime, limit: int) -> Sequence[Notification]:
    stmt = (
        select(Notification)
        .where(Notification.status == "pending", Notification.next_attempt_at <= now)
        .order_by(Notification.next_attempt_at, Notification.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return (await session.scalars(stmt)).all()


async def update_notification(
    session: AsyncSession, notification_id: int, **values: object
) -> None:
    await session.execute(
        update(Notification).where(Notification.id == notification_id).values(**values)
    )


async def schedule_deletion(
    session: AsyncSession, chat_id: int, message_id: int, sent_at: datetime, due_at: datetime
) -> None:
    await session.execute(
        insert(PendingMessageDeletion)
        .values(chat_id=chat_id, message_id=message_id, sent_at=sent_at, delete_due_at=due_at)
        .on_conflict_do_nothing(index_elements=["chat_id", "message_id"])
    )


async def due_deletions(
    session: AsyncSession, now: datetime, limit: int
) -> Sequence[PendingMessageDeletion]:
    stmt = (
        select(PendingMessageDeletion)
        .where(
            PendingMessageDeletion.done_at.is_(None), PendingMessageDeletion.delete_due_at <= now
        )
        .order_by(PendingMessageDeletion.delete_due_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return (await session.scalars(stmt)).all()


async def update_deletion(session: AsyncSession, deletion_id: int, **values: object) -> None:
    await session.execute(
        update(PendingMessageDeletion)
        .where(PendingMessageDeletion.id == deletion_id)
        .values(**values)
    )
