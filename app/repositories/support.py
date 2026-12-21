"""Support tickets and their messages. Who may see which ticket is decided by the caller
(app.services.support)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attachment,
    Notification,
    ServiceRequest,
    StaffMember,
    SupportMessage,
    SupportTicket,
)
from app.repositories.cases import OBSOLETE

LIST_LIMIT = 20
OPEN_STATUSES = ("open", "answered")


async def code_exists(session: AsyncSession, code: str) -> bool:
    stmt = select(SupportTicket.id).where(SupportTicket.ticket_code == code)
    return (await session.scalars(stmt)).first() is not None


async def draft_of(
    session: AsyncSession, user_id: int, *, lock: bool = False
) -> SupportTicket | None:
    stmt = select(SupportTicket).where(
        SupportTicket.user_id == user_id, SupportTicket.status == "draft"
    )
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt)).first()


async def upsert_draft(
    session: AsyncSession, user_id: int, code: str, category: str, request_id: int | None
) -> SupportTicket:
    """The person's one draft ticket (a partial unique index), with this category."""
    await session.execute(
        insert(SupportTicket)
        .values(ticket_code=code, user_id=user_id, category=category, request_id=request_id)
        .on_conflict_do_update(
            index_elements=["user_id"],
            # A literal predicate: with a bound parameter PostgreSQL cannot match the partial
            # index once it switches to a generic plan.
            index_where=text("status = 'draft'"),
            set_={"category": category, "request_id": request_id, "updated_at": func.now()},
        )
    )
    draft = await draft_of(session, user_id, lock=True)
    if draft is None:  # impossible: inserted or updated above
        raise LookupError("draft ticket")
    await session.refresh(draft)
    return draft


async def get(session: AsyncSession, ticket_id: int, *, lock: bool = False) -> SupportTicket | None:
    stmt = select(SupportTicket).where(SupportTicket.id == ticket_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt)).first()


async def by_code(session: AsyncSession, code: str) -> SupportTicket | None:
    stmt = select(SupportTicket).where(
        SupportTicket.ticket_code == code, SupportTicket.status != "draft"
    )
    return (await session.scalars(stmt)).first()


async def of_user(session: AsyncSession, user_id: int, limit: int) -> Sequence[SupportTicket]:
    stmt = (
        select(SupportTicket)
        .where(SupportTicket.user_id == user_id, SupportTicket.status != "draft")
        .order_by(SupportTicket.id.desc())
        .limit(limit)
    )
    return (await session.scalars(stmt)).all()


async def open_count(session: AsyncSession, user_id: int) -> int:
    stmt = select(func.count()).where(
        SupportTicket.user_id == user_id, SupportTicket.status.in_(OPEN_STATUSES)
    )
    return int((await session.scalar(stmt)) or 0)


def _scoped(stmt: Select[Any], services: set[int] | None) -> Select[Any]:
    """Only tickets about a request of these services (a lawyer's current services)."""
    if services is None:
        return stmt
    return stmt.join(ServiceRequest, ServiceRequest.id == SupportTicket.request_id).where(
        ServiceRequest.service_id.in_(services)
    )


async def staff_list(
    session: AsyncSession,
    *,
    statuses: Sequence[str],
    assigned_to: int | None,
    only_assigned: bool,
    newest_first: bool,
    services: set[int] | None = None,
) -> Sequence[SupportTicket]:
    stmt = select(SupportTicket).where(SupportTicket.status.in_(statuses))
    if only_assigned:
        stmt = stmt.where(SupportTicket.assigned_staff_id == assigned_to)
    stmt = _scoped(stmt, services)
    order = SupportTicket.updated_at.desc() if newest_first else SupportTicket.updated_at
    return (await session.scalars(stmt.order_by(order, SupportTicket.id).limit(LIST_LIMIT))).all()


async def staff_count(
    session: AsyncSession,
    *,
    statuses: Sequence[str],
    assigned_to: int | None,
    only_assigned: bool,
    services: set[int] | None = None,
) -> int:
    stmt = select(func.count()).select_from(SupportTicket).where(SupportTicket.status.in_(statuses))
    if only_assigned:
        stmt = stmt.where(SupportTicket.assigned_staff_id == assigned_to)
    stmt = _scoped(stmt, services)
    return int((await session.scalar(stmt)) or 0)


async def release_assigned(session: AsyncSession, staff_id: int) -> list[int]:
    """Unassign every ticket of a member who lost access; returns the ticket ids."""
    result = await session.execute(
        update(SupportTicket)
        .where(SupportTicket.assigned_staff_id == staff_id)
        .values(assigned_staff_id=None, version=SupportTicket.version + 1)
        .returning(SupportTicket.id)
    )
    return [row[0] for row in result.all()]


async def update_ticket(session: AsyncSession, ticket_id: int, **values: object) -> None:
    await session.execute(
        update(SupportTicket)
        .where(SupportTicket.id == ticket_id)
        .values(**values, version=SupportTicket.version + 1, updated_at=func.now())
    )


async def add_message(session: AsyncSession, message: SupportMessage) -> SupportMessage | None:
    """The new message, or None if one with the same idempotency key already exists."""
    stmt = (
        insert(SupportMessage)
        .values(
            ticket_id=message.ticket_id,
            sender_type=message.sender_type,
            sender_staff_id=message.sender_staff_id,
            body_enc=message.body_enc,
            idempotency_key=message.idempotency_key,
        )
        .on_conflict_do_nothing(index_elements=[SupportMessage.idempotency_key])
        .returning(SupportMessage.id)
    )
    message_id = await session.scalar(stmt)
    if message_id is None:
        return None
    return await session.get(SupportMessage, message_id)


async def message(session: AsyncSession, message_id: int) -> SupportMessage | None:
    return await session.get(SupportMessage, message_id)


async def messages(session: AsyncSession, ticket_id: int, limit: int) -> list[SupportMessage]:
    stmt = (
        select(SupportMessage)
        .where(SupportMessage.ticket_id == ticket_id)
        .order_by(SupportMessage.id.desc())
        .limit(limit)
    )
    return list(reversed((await session.scalars(stmt)).all()))


async def message_count(session: AsyncSession, ticket_id: int) -> int:
    stmt = select(func.count()).where(SupportMessage.ticket_id == ticket_id)
    return int((await session.scalar(stmt)) or 0)


# Files
async def files(
    session: AsyncSession, ticket_id: int, statuses: Sequence[str] = ("accepted",)
) -> Sequence[Attachment]:
    stmt = (
        select(Attachment)
        .where(Attachment.ticket_id == ticket_id, Attachment.status.in_(statuses))
        .order_by(Attachment.id)
    )
    return (await session.scalars(stmt)).all()


async def unsent_files(session: AsyncSession, ticket_id: int) -> int:
    """Files of the message being written: pending and not yet part of a message."""
    stmt = select(func.count()).where(
        Attachment.ticket_id == ticket_id,
        Attachment.status == "pending",
        Attachment.support_message_id.is_(None),
    )
    return int((await session.scalar(stmt)) or 0)


async def has_file(session: AsyncSession, ticket_id: int, file_unique_id: str) -> bool:
    stmt = select(Attachment.id).where(
        Attachment.ticket_id == ticket_id, Attachment.telegram_file_unique_id == file_unique_id
    )
    return (await session.scalars(stmt)).first() is not None


async def add_file(session: AsyncSession, attachment: Attachment) -> bool:
    """False if the same Telegram file is already on the ticket. Sets attachment.id."""
    stmt = (
        insert(Attachment)
        .values(
            ticket_id=attachment.ticket_id,
            owner_user_id=attachment.owner_user_id,
            uploaded_by="customer",
            status="pending",
            storage_key=attachment.storage_key,
            original_name_enc=attachment.original_name_enc,
            mime_type=attachment.mime_type,
            size_bytes=attachment.size_bytes,
            sha256_ciphertext=attachment.sha256_ciphertext,
            telegram_file_unique_id=attachment.telegram_file_unique_id,
        )
        .on_conflict_do_nothing(index_elements=["ticket_id", "telegram_file_unique_id"])
        .returning(Attachment.id)
    )
    new_id = (await session.scalars(stmt)).first()
    if new_id is None:
        return False
    attachment.id = new_id
    return True


async def attach_unsent_files(session: AsyncSession, ticket_id: int, message_id: int) -> None:
    await session.execute(
        update(Attachment)
        .where(
            Attachment.ticket_id == ticket_id,
            Attachment.status == "pending",
            Attachment.support_message_id.is_(None),
        )
        .values(support_message_id=message_id, status="accepted")
    )


# Staff
async def active_with_role(session: AsyncSession, role: str) -> Sequence[StaffMember]:
    stmt = (
        select(StaffMember)
        .where(StaffMember.role == role, StaffMember.is_active.is_(True))
        .order_by(StaffMember.id)
    )
    return (await session.scalars(stmt)).all()


async def touch(session: AsyncSession, ticket_id: int, now: datetime) -> None:
    await session.execute(
        update(SupportTicket).where(SupportTicket.id == ticket_id).values(updated_at=now)
    )


async def undelivered(session: AsyncSession, ticket: SupportTicket) -> int:
    """Support replies and the closing notice of this ticket that did not reach the customer
    (verifier slice 4, F-5)."""
    message_ids = select(SupportMessage.id).where(SupportMessage.ticket_id == ticket.id)
    stmt = (
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.recipient_user_id == ticket.user_id,
            Notification.status.in_(["failed", "undeliverable"]),
            Notification.last_error.is_distinct_from(OBSOLETE),
            or_(
                (Notification.template_key == "support_reply")
                & Notification.params["message_id"].as_integer().in_(message_ids),
                (Notification.template_key == "support_closed")
                & (Notification.params["ticket_id"].as_integer() == ticket.id),
            ),
        )
    )
    return int((await session.scalar(stmt)) or 0)
