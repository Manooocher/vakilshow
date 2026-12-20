"""Requests as staff see them: queue, case details, questions, quotes, contact details.

Staff access rules are applied by the caller (app.services.cases) through service_ids:
None means every service (OWNER), an empty set means none.
"""

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attachment,
    ConsentRecord,
    ContactDetail,
    DocumentAccessLog,
    InformationRequest,
    LegalService,
    Notification,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
)

QUEUE_LIMIT = 20


def _scoped[S: Select[*tuple[Any, ...]]](stmt: S, service_ids: Collection[int] | None) -> S:
    if service_ids is None:
        return stmt
    return stmt.where(ServiceRequest.service_id.in_(list(service_ids)))


async def counts(session: AsyncSession, service_ids: Collection[int] | None) -> dict[str, int]:
    stmt = select(ServiceRequest.status, func.count()).group_by(ServiceRequest.status)
    rows = (await session.execute(_scoped(stmt, service_ids))).all()
    return {status: int(n) for status, n in rows}


async def queue(
    session: AsyncSession,
    statuses: Collection[str],
    service_ids: Collection[int] | None,
    *,
    newest_first: bool,
) -> Sequence[ServiceRequest]:
    order = ServiceRequest.updated_at.desc() if newest_first else ServiceRequest.updated_at
    stmt = select(ServiceRequest).where(ServiceRequest.status.in_(list(statuses)))
    stmt = _scoped(stmt, service_ids).order_by(order, ServiceRequest.id).limit(QUEUE_LIMIT)
    return (await session.scalars(stmt)).all()


async def get(
    session: AsyncSession, request_id: int, *, lock: bool = False
) -> ServiceRequest | None:
    stmt = select(ServiceRequest).where(ServiceRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def by_code(session: AsyncSession, code: str) -> ServiceRequest | None:
    stmt = select(ServiceRequest).where(ServiceRequest.tracking_code == code)
    return (await session.scalars(stmt)).first()


async def service_of(session: AsyncSession, request: ServiceRequest) -> LegalService:
    service = await session.get(LegalService, request.service_id)
    if service is None:  # impossible: foreign key
        raise LookupError("service of request")
    return service


async def set_status(session: AsyncSession, request_id: int, status: str) -> None:
    await session.execute(
        update(ServiceRequest)
        .where(ServiceRequest.id == request_id)
        .values(status=status, version=ServiceRequest.version + 1, updated_at=func.now())
    )


async def documents(session: AsyncSession, request_id: int) -> Sequence[Attachment]:
    stmt = (
        select(Attachment)
        .where(Attachment.request_id == request_id, Attachment.status == "accepted")
        .order_by(Attachment.id)
    )
    return (await session.scalars(stmt)).all()


async def attachment(session: AsyncSession, attachment_id: int) -> Attachment | None:
    return await session.get(Attachment, attachment_id)


async def log_document_access(
    session: AsyncSession, attachment_id: int, staff_id: int, result: str
) -> None:
    await session.execute(
        insert(DocumentAccessLog).values(
            attachment_id=attachment_id, staff_id=staff_id, result=result
        )
    )


async def latest_question(session: AsyncSession, request_id: int) -> InformationRequest | None:
    stmt = (
        select(InformationRequest)
        .where(InformationRequest.request_id == request_id)
        .order_by(InformationRequest.id.desc())
        .limit(1)
    )
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def question(
    session: AsyncSession, info_id: int, *, lock: bool = False
) -> InformationRequest | None:
    stmt = select(InformationRequest).where(InformationRequest.id == info_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def add_question(session: AsyncSession, info: InformationRequest) -> InformationRequest:
    session.add(info)
    await session.flush()
    return info


async def close_open_questions(session: AsyncSession, request_id: int, status: str) -> None:
    await session.execute(
        update(InformationRequest)
        .where(InformationRequest.request_id == request_id, InformationRequest.status == "open")
        .values(status=status)
    )


async def answer_files(session: AsyncSession, info_id: int) -> int:
    stmt = select(func.count()).where(Attachment.information_request_id == info_id)
    return int((await session.scalar(stmt)) or 0)


async def latest_quote(session: AsyncSession, request_id: int) -> Quote | None:
    stmt = select(Quote).where(Quote.request_id == request_id).order_by(Quote.id.desc()).limit(1)
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def quote(session: AsyncSession, quote_id: int, *, lock: bool = False) -> Quote | None:
    stmt = select(Quote).where(Quote.id == quote_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def add_quote(session: AsyncSession, quote: Quote) -> Quote:
    session.add(quote)
    await session.flush()
    return quote


async def set_quote_status(
    session: AsyncSession, quote_id: int, status: str, now: datetime
) -> None:
    await session.execute(
        update(Quote).where(Quote.id == quote_id).values(status=status, decided_at=now)
    )


async def expired_quotes(session: AsyncSession, now: datetime, limit: int) -> Sequence[Quote]:
    """Open quotes past their time, locked; rows another worker holds are skipped."""
    stmt = (
        select(Quote)
        .where(Quote.status == "sent", Quote.expires_at <= now)
        .order_by(Quote.expires_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return (await session.scalars(stmt)).all()


async def last_reason(session: AsyncSession, request_id: int) -> str | None:
    stmt = (
        select(RequestStatusEvent.reason_code)
        .where(
            RequestStatusEvent.request_id == request_id,
            RequestStatusEvent.reason_code.is_not(None),
        )
        .order_by(RequestStatusEvent.id.desc())
        .limit(1)
    )
    return (await session.scalars(stmt)).first()


async def contact(session: AsyncSession, request_id: int) -> ContactDetail | None:
    stmt = select(ContactDetail).where(ContactDetail.request_id == request_id)
    return (await session.scalars(stmt)).first()


async def add_contact(
    session: AsyncSession,
    user_id: int,
    request_id: int,
    consent_type: str,
    version: int,
    phone_enc: bytes,
) -> bool:
    """Store the phone with its consent. False if the request already has one."""
    consent = (
        insert(ConsentRecord)
        .values(user_id=user_id, consent_type=consent_type, version=version)
        .on_conflict_do_update(
            index_elements=["user_id", "consent_type", "version"],
            set_={"withdrawn_at": None},
        )
        .returning(ConsentRecord.id)
    )
    consent_id = (await session.scalars(consent)).one()
    stmt = (
        insert(ContactDetail)
        .values(
            user_id=user_id,
            request_id=request_id,
            consent_record_id=consent_id,
            phone_enc=phone_enc,
        )
        .on_conflict_do_nothing(index_elements=["request_id"])
        .returning(ContactDetail.id)
    )
    return (await session.scalars(stmt)).first() is not None


async def undelivered(session: AsyncSession, request_id: int) -> int:
    """Messages to the customer of this request that did not arrive (not those to staff)."""
    stmt = (
        select(func.count())
        .select_from(Notification)
        .join(ServiceRequest, ServiceRequest.id == Notification.request_id)
        .where(
            Notification.request_id == request_id,
            Notification.recipient_user_id == ServiceRequest.user_id,
            Notification.status.in_(["failed", "undeliverable"]),
        )
    )
    return int((await session.scalar(stmt)) or 0)


async def undelivered_total(session: AsyncSession, service_ids: Collection[int] | None) -> int:
    stmt = (
        select(func.count())
        .select_from(Notification)
        .join(ServiceRequest, ServiceRequest.id == Notification.request_id)
        .where(
            Notification.recipient_user_id == ServiceRequest.user_id,
            Notification.status.in_(["failed", "undeliverable"]),
        )
    )
    return int((await session.scalar(_scoped(stmt, service_ids))) or 0)


async def has_document(session: AsyncSession, request_id: int, file_unique_id: str) -> bool:
    stmt = select(Attachment.id).where(
        Attachment.request_id == request_id,
        Attachment.telegram_file_unique_id == file_unique_id,
    )
    return (await session.scalars(stmt)).first() is not None


async def add_document(session: AsyncSession, attachment: Attachment) -> bool:
    """Insert a file sent with an answer, unless the same Telegram file is already on the
    request. Sets attachment.id. False for a duplicate."""
    stmt = (
        insert(Attachment)
        .values(
            request_id=attachment.request_id,
            information_request_id=attachment.information_request_id,
            owner_user_id=attachment.owner_user_id,
            uploaded_by=attachment.uploaded_by,
            storage_key=attachment.storage_key,
            original_name_enc=attachment.original_name_enc,
            mime_type=attachment.mime_type,
            size_bytes=attachment.size_bytes,
            sha256_ciphertext=attachment.sha256_ciphertext,
            telegram_file_unique_id=attachment.telegram_file_unique_id,
        )
        .on_conflict_do_nothing(index_elements=["request_id", "telegram_file_unique_id"])
        .returning(Attachment.id)
    )
    new_id = (await session.scalars(stmt)).first()
    if new_id is None:
        return False
    attachment.id = new_id
    return True
