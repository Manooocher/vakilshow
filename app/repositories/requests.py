"""Submitted service requests, their history and consent records.

Reads that start from an id a person can send always filter on that person's user id.
"""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attachment,
    ConsentRecord,
    LegalService,
    RequestStatusEvent,
    ServiceRequest,
)

LIST_LIMIT = 20


async def tracking_code_exists(session: AsyncSession, code: str) -> bool:
    stmt = select(ServiceRequest.id).where(ServiceRequest.tracking_code == code)
    return (await session.scalars(stmt)).first() is not None


async def add(session: AsyncSession, request: ServiceRequest) -> ServiceRequest:
    session.add(request)
    await session.flush()
    return request


async def add_event(session: AsyncSession, event: RequestStatusEvent) -> bool:
    """Record a history event. False if its idempotency key was already used."""
    stmt = (
        insert(RequestStatusEvent)
        .values(
            request_id=event.request_id,
            from_status=event.from_status,
            to_status=event.to_status,
            actor_type=event.actor_type,
            actor_staff_id=event.actor_staff_id,
            reason_code=event.reason_code,
            reason_enc=event.reason_enc,
            idempotency_key=event.idempotency_key,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(RequestStatusEvent.id)
    )
    return (await session.scalars(stmt)).first() is not None


async def owned_by_event_key(
    session: AsyncSession, user_id: int, idempotency_key: str
) -> ServiceRequest | None:
    stmt = (
        select(ServiceRequest)
        .join(RequestStatusEvent, RequestStatusEvent.request_id == ServiceRequest.id)
        .where(
            RequestStatusEvent.idempotency_key == idempotency_key,
            ServiceRequest.user_id == user_id,
        )
    )
    return (await session.scalars(stmt)).first()


async def get_owned(
    session: AsyncSession, user_id: int, request_id: int
) -> tuple[ServiceRequest, LegalService] | None:
    stmt = (
        select(ServiceRequest, LegalService)
        .join(LegalService, LegalService.id == ServiceRequest.service_id)
        .where(ServiceRequest.id == request_id, ServiceRequest.user_id == user_id)
    )
    row = (await session.execute(stmt)).first()
    return None if row is None else (row[0], row[1])


async def list_owned(session: AsyncSession, user_id: int) -> Sequence[ServiceRequest]:
    stmt = (
        select(ServiceRequest)
        .where(ServiceRequest.user_id == user_id)
        .order_by(ServiceRequest.submitted_at.desc(), ServiceRequest.id.desc())
        .limit(LIST_LIMIT)
    )
    return (await session.scalars(stmt)).all()


async def count_attachments(session: AsyncSession, request_id: int) -> int:
    """The customer's documents on the request: not result files, not unsent answer files."""
    stmt = select(func.count()).where(
        Attachment.request_id == request_id,
        Attachment.uploaded_by == "customer",
        Attachment.status == "accepted",
    )
    return int((await session.scalar(stmt)) or 0)


async def record_consent(
    session: AsyncSession, user_id: int, consent_type: str, version: int
) -> None:
    stmt = (
        insert(ConsentRecord)
        .values(user_id=user_id, consent_type=consent_type, version=version)
        .on_conflict_do_nothing(index_elements=["user_id", "consent_type", "version"])
    )
    await session.execute(stmt)
