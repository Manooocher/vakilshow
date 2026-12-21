"""SQL for slice 5: the access log, erasure of content, retention and offline copies."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import (
    ColumnElement,
    String,
    and_,
    cast,
    delete,
    exists,
    func,
    literal,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AccessLog,
    Attachment,
    ConsentRecord,
    ContactDetail,
    Delivery,
    DocumentAccessLog,
    ErasureRecord,
    FileDelivery,
    FormDraft,
    InformationRequest,
    LegalService,
    Notification,
    OfflineCopy,
    Payment,
    PendingInput,
    Provider,
    Quote,
    ReferralEvent,
    RequestStatusEvent,
    RetentionRun,
    ServiceRequest,
    StaffMember,
    SupportMessage,
    SupportTicket,
    User,
)
from app.repositories.cases import OBSOLETE

# A request whose work has not started: the person's deletion cancels it. quote_expired is
# live: it waits in the lawyer's "new" queue for another offer (services/cases.py QUEUES).
PENDING = (
    "pending_review",
    "needs_information",
    "awaiting_customer_acceptance",
    "quote_expired",
)
# The office is working on it: deletion waits until it is closed or stopped.
WORK_STARTED = ("awaiting_agreement", "awaiting_payment", "in_progress", "delivered")
# Nothing more happens to it: its content is erased after RETENTION_FINISHED_DAYS.
FINISHED = (
    "closed",
    "rejected",
    "cancelled",
    "quote_rejected",
    "cancelled_by_office",
)
# Unfinished inputs about a request (target_id is the request id) or a ticket; the kinds are
# those of app/services/inputs.py. Erasing the content drops them too.
REQUEST_INPUTS = ("question", "quote", "agreement", "payment", "delivery", "phone")
TICKET_INPUTS = ("ticket_reply", "ticket_answer")


# Access log


async def add_access(
    session: AsyncSession,
    *,
    actor: str,
    staff_id: int | None,
    target_type: str,
    target_id: int | None,
    result: str = "shown",
) -> None:
    await session.execute(
        insert(AccessLog).values(
            actor=actor,
            staff_id=staff_id,
            target_type=target_type,
            target_id=target_id,
            result=result,
        )
    )


@dataclass(frozen=True)
class AccessRow:
    occurred_at: datetime
    actor: str  # staff, bot or server
    staff_id: int | None
    role: str | None
    kind: str  # request, ticket, offline_copy, document, ticket_file
    result: str  # shown, denied (views); sent, denied, failed (documents)
    code: str | None
    count: int | None  # requests in an offline copy


async def recent_access(
    session: AsyncSession, limit: int, request_id: int | None = None
) -> list[AccessRow]:
    """The latest views of cases, tickets, documents and offline copies, newest first. With
    request_id: that case and its documents only."""
    request = ServiceRequest.__table__.alias("r")
    ticket = SupportTicket.__table__.alias("t")
    views = (
        select(
            AccessLog.occurred_at,
            AccessLog.id,
            AccessLog.actor,
            AccessLog.staff_id,
            StaffMember.role,
            AccessLog.target_type,
            AccessLog.result,
            func.coalesce(request.c.tracking_code, ticket.c.ticket_code),
            OfflineCopy.open_count,
        )
        .outerjoin(StaffMember, StaffMember.id == AccessLog.staff_id)
        .outerjoin(
            request,
            and_(AccessLog.target_type == "request", request.c.id == AccessLog.target_id),
        )
        .outerjoin(
            ticket, and_(AccessLog.target_type == "ticket", ticket.c.id == AccessLog.target_id)
        )
        .outerjoin(
            OfflineCopy,
            and_(AccessLog.target_type == "offline_copy", OfflineCopy.id == AccessLog.target_id),
        )
        .order_by(AccessLog.occurred_at.desc(), AccessLog.id.desc())
        .limit(limit)
    )
    documents = (
        select(
            DocumentAccessLog.occurred_at,
            DocumentAccessLog.id,
            literal("staff"),
            DocumentAccessLog.staff_id,
            StaffMember.role,
            Attachment.ticket_id,
            DocumentAccessLog.result,
            func.coalesce(request.c.tracking_code, ticket.c.ticket_code),
        )
        .join(Attachment, Attachment.id == DocumentAccessLog.attachment_id)
        .join(StaffMember, StaffMember.id == DocumentAccessLog.staff_id)
        .outerjoin(request, request.c.id == Attachment.request_id)
        .outerjoin(ticket, ticket.c.id == Attachment.ticket_id)
        .order_by(DocumentAccessLog.occurred_at.desc(), DocumentAccessLog.id.desc())
        .limit(limit)
    )
    if request_id is not None:
        views = views.where(AccessLog.target_type == "request", AccessLog.target_id == request_id)
        documents = documents.where(Attachment.request_id == request_id)
    rows = [
        (at, row_id, AccessRow(at, actor, staff, role, kind, result, code, count))
        for at, row_id, actor, staff, role, kind, result, code, count in (
            await session.execute(views)
        ).all()
    ]
    rows += [
        (
            at,
            row_id,
            AccessRow(
                at,
                actor,
                staff,
                role,
                "document" if ticket_id is None else "ticket_file",
                result,
                code,
                None,
            ),
        )
        for at, row_id, actor, staff, role, ticket_id, result, code in (
            await session.execute(documents)
        ).all()
    ]
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [row for _, _, row in rows[:limit]]


# Erasure


async def record_erasure(session: AsyncSession, kind: str, target_id: int, reason: str) -> bool:
    """True the first time; the unique (kind, target_id) refuses a second erasure."""
    stmt = (
        insert(ErasureRecord)
        .values(kind=kind, target_id=target_id, reason=reason)
        .on_conflict_do_nothing(index_elements=["kind", "target_id"])
        .returning(ErasureRecord.id)
    )
    return (await session.scalars(stmt)).first() is not None


async def _retire_files(session: AsyncSession, *where: object) -> list[str]:
    """Mark files deleted, forget their names; returns the keys to remove from disk after
    commit. The rows stay because the document access log points at them."""
    stmt = (
        update(Attachment)
        .where(*where, Attachment.status != "deleted")  # type: ignore[arg-type]
        .values(
            status="deleted",
            original_name_enc=None,
            # Unique per request or ticket; the Telegram file id is not kept.
            telegram_file_unique_id=literal("erased:") + cast(Attachment.id, String),
        )
        .returning(Attachment.storage_key)
    )
    return list((await session.scalars(stmt)).all())


async def erase_request_content(session: AsyncSession, request_id: int) -> list[str]:
    """Wipe what the person and the office wrote about a request; keep its skeleton (code,
    service, status, dates, quote amount, agreement and payment dates)."""
    await session.execute(
        update(ServiceRequest)
        .where(ServiceRequest.id == request_id)
        .values(answers_enc=None, erased_at=func.now())
    )
    await session.execute(
        update(RequestStatusEvent)
        .where(RequestStatusEvent.request_id == request_id)
        .values(reason_enc=None)
    )
    await session.execute(
        update(InformationRequest)
        .where(InformationRequest.request_id == request_id)
        .values(question_enc=None, answer_enc=None)
    )
    await session.execute(
        update(Quote).where(Quote.request_id == request_id).values(scope_enc=None)
    )
    questions = select(InformationRequest.id).where(InformationRequest.request_id == request_id)
    await session.execute(
        delete(PendingInput).where(
            or_(
                and_(PendingInput.kind.in_(REQUEST_INPUTS), PendingInput.target_id == request_id),
                and_(PendingInput.kind == "answer", PendingInput.target_id.in_(questions)),
            )
        )
    )
    await session.execute(
        update(Payment).where(Payment.request_id == request_id).values(reference_enc=None)
    )
    await session.execute(
        update(Delivery).where(Delivery.request_id == request_id).values(note_enc=None)
    )
    await session.execute(delete(ContactDetail).where(ContactDetail.request_id == request_id))
    await _obsolete_notifications(session, Notification.request_id == request_id, request_id)
    return await _retire_files(session, Attachment.request_id == request_id)


async def erase_ticket_content(session: AsyncSession, ticket_id: int) -> list[str]:
    await session.execute(
        delete(PendingInput).where(
            PendingInput.kind.in_(TICKET_INPUTS), PendingInput.target_id == ticket_id
        )
    )
    await session.execute(
        update(SupportMessage).where(SupportMessage.ticket_id == ticket_id).values(body_enc=None)
    )
    await session.execute(
        update(SupportTicket).where(SupportTicket.id == ticket_id).values(erased_at=func.now())
    )
    return await _retire_files(session, Attachment.ticket_id == ticket_id)


async def delete_draft_ticket(session: AsyncSession, ticket_id: int) -> list[str]:
    """A ticket never sent: no staff member saw it, so nothing points at it."""
    keys = await session.scalars(
        delete(Attachment)
        .where(Attachment.ticket_id == ticket_id)
        .returning(Attachment.storage_key)
    )
    found = list(keys.all())
    await session.execute(delete(SupportMessage).where(SupportMessage.ticket_id == ticket_id))
    await session.execute(delete(SupportTicket).where(SupportTicket.id == ticket_id))
    return found


async def delete_form_draft(session: AsyncSession, draft_id: int) -> list[str]:
    keys = await session.scalars(
        delete(Attachment).where(Attachment.draft_id == draft_id).returning(Attachment.storage_key)
    )
    found = list(keys.all())
    await session.execute(delete(FormDraft).where(FormDraft.id == draft_id))
    return found


async def _obsolete_notifications(
    session: AsyncSession, where: object, request_id: int | None = None
) -> None:
    """Queued messages to the person are not sent (and not counted as undelivered). With
    request_id: only those to the request's owner; staff still hear about a cancellation."""
    stmt = update(Notification).where(where, Notification.status == "pending")  # type: ignore[arg-type]
    if request_id is not None:
        owner = select(ServiceRequest.user_id).where(ServiceRequest.id == request_id)
        stmt = stmt.where(Notification.recipient_user_id == owner.scalar_subquery())
    await session.execute(stmt.values(status="failed", last_error=OBSOLETE))


async def erase_user_rows(session: AsyncSession, user_id: int) -> None:
    """Everything left that links to the person, once their requests and tickets are
    erased. The users row stays (requests point at it) without the Telegram id."""
    await session.execute(delete(PendingInput).where(PendingInput.user_id == user_id))
    await session.execute(delete(FileDelivery).where(FileDelivery.user_id == user_id))
    await session.execute(delete(ReferralEvent).where(ReferralEvent.user_id == user_id))
    await session.execute(delete(ContactDetail).where(ContactDetail.user_id == user_id))
    await session.execute(delete(ConsentRecord).where(ConsentRecord.user_id == user_id))
    await _obsolete_notifications(session, Notification.recipient_user_id == user_id)
    await session.execute(
        update(User)
        .where(User.id == user_id)
        .values(
            telegram_user_id=None,
            status="deleted",
            first_source_code=None,
            erased_at=func.now(),
        )
    )


async def requests_of(session: AsyncSession, user_id: int) -> Sequence[ServiceRequest]:
    stmt = (
        select(ServiceRequest)
        .where(ServiceRequest.user_id == user_id)
        .order_by(ServiceRequest.id)
        .with_for_update()
    )
    return (await session.scalars(stmt)).all()


async def tickets_of(session: AsyncSession, user_id: int) -> Sequence[SupportTicket]:
    stmt = (
        select(SupportTicket)
        .where(SupportTicket.user_id == user_id)
        .order_by(SupportTicket.id)
        .with_for_update()
    )
    return (await session.scalars(stmt)).all()


async def drafts_of(session: AsyncSession, user_id: int) -> Sequence[int]:
    return (await session.scalars(select(FormDraft.id).where(FormDraft.user_id == user_id))).all()


async def close_ticket(session: AsyncSession, ticket_id: int) -> None:
    await session.execute(
        update(SupportTicket)
        .where(SupportTicket.id == ticket_id, SupportTicket.status != "closed")
        .values(
            status="closed",
            closed_at=func.now(),
            version=SupportTicket.version + 1,
            updated_at=func.now(),
        )
    )


# Retention


async def stale_drafts(session: AsyncSession, before: datetime) -> Sequence[int]:
    stmt = select(FormDraft.id).where(FormDraft.updated_at < before)
    return (await session.scalars(stmt)).all()


def _draft_ticket_in_use(before: datetime) -> ColumnElement[bool]:
    """The person typed or attached something to the draft since `before`: the text lives in
    their pending input and the files in attachments, neither of which touches the ticket."""
    typing = exists().where(
        PendingInput.user_id == SupportTicket.user_id,
        PendingInput.kind == "ticket",
        PendingInput.updated_at >= before,
    )
    attaching = exists().where(
        Attachment.ticket_id == SupportTicket.id, Attachment.created_at >= before
    )
    return or_(typing, attaching)


async def stale_draft_tickets(session: AsyncSession, before: datetime) -> Sequence[int]:
    stmt = select(SupportTicket.id).where(
        SupportTicket.status == "draft",
        SupportTicket.updated_at < before,
        ~_draft_ticket_in_use(before),
    )
    return (await session.scalars(stmt)).all()


async def draft_ticket_stale(session: AsyncSession, ticket_id: int, before: datetime) -> bool:
    """Re-check under the ticket's lock that the draft is still untouched."""
    stmt = select(SupportTicket.id).where(
        SupportTicket.id == ticket_id,
        SupportTicket.status == "draft",
        SupportTicket.updated_at < before,
        ~_draft_ticket_in_use(before),
    )
    return (await session.scalars(stmt)).first() is not None


async def stale_inputs(session: AsyncSession, before: datetime) -> Sequence[int]:
    stmt = select(PendingInput.id).where(PendingInput.updated_at < before)
    return (await session.scalars(stmt)).all()


async def delete_input(session: AsyncSession, input_id: int, before: datetime) -> bool:
    stmt = (
        delete(PendingInput)
        .where(PendingInput.id == input_id, PendingInput.updated_at < before)
        .returning(PendingInput.id)
    )
    return (await session.scalars(stmt)).first() is not None


async def finished_requests(session: AsyncSession, before: datetime) -> Sequence[int]:
    stmt = select(ServiceRequest.id).where(
        ServiceRequest.status.in_(FINISHED),
        ServiceRequest.erased_at.is_(None),
        ServiceRequest.updated_at < before,
    )
    return (await session.scalars(stmt)).all()


async def closed_tickets(session: AsyncSession, before: datetime) -> Sequence[int]:
    stmt = select(SupportTicket.id).where(
        SupportTicket.status == "closed",
        SupportTicket.erased_at.is_(None),
        SupportTicket.closed_at < before,
    )
    return (await session.scalars(stmt)).all()


async def lock_request(session: AsyncSession, request_id: int) -> ServiceRequest | None:
    return await session.get(ServiceRequest, request_id, with_for_update=True)


async def lock_ticket(session: AsyncSession, ticket_id: int) -> SupportTicket | None:
    return await session.get(SupportTicket, ticket_id, with_for_update=True)


async def lock_draft(session: AsyncSession, draft_id: int) -> FormDraft | None:
    return await session.get(FormDraft, draft_id, with_for_update=True)


async def abandoned_pending_files(session: AsyncSession, before: datetime) -> list[str]:
    """Result and answer files prepared but never sent, on requests that are finished."""
    finished = select(ServiceRequest.id).where(ServiceRequest.status.in_(FINISHED))
    return await _retire_files(
        session,
        Attachment.status == "pending",
        Attachment.created_at < before,
        Attachment.request_id.in_(finished),
    )


async def known_keys(session: AsyncSession) -> set[str]:
    """Keys of files that should exist on disk."""
    stmt = select(Attachment.storage_key).where(Attachment.status != "deleted")
    return set((await session.scalars(stmt)).all())


async def deleted_keys(session: AsyncSession) -> set[str]:
    stmt = select(Attachment.storage_key).where(Attachment.status == "deleted")
    return set((await session.scalars(stmt)).all())


async def start_run(session: AsyncSession, now: datetime) -> int:
    stmt = insert(RetentionRun).values(started_at=now).returning(RetentionRun.id)
    return (await session.scalars(stmt)).one()


async def finish_run(session: AsyncSession, run_id: int, **counts: int) -> None:
    await session.execute(
        update(RetentionRun)
        .where(RetentionRun.id == run_id)
        .values(finished_at=func.now(), **counts)
    )


async def last_run(session: AsyncSession) -> RetentionRun | None:
    stmt = (
        select(RetentionRun)
        .where(RetentionRun.finished_at.is_not(None))
        .order_by(RetentionRun.id.desc())
        .limit(1)
    )
    return (await session.scalars(stmt)).first()


async def last_run_started(session: AsyncSession) -> datetime | None:
    return (await session.scalars(select(func.max(RetentionRun.started_at)))).one()


async def run_totals(session: AsyncSession) -> dict[str, int]:
    names = ("drafts", "requests", "tickets", "inputs", "files")
    stmt = select(*(func.coalesce(func.sum(getattr(RetentionRun, n)), 0) for n in names))
    row = (await session.execute(stmt)).one()
    return {name: int(value) for name, value in zip(names, row, strict=True)}


async def people_erased(session: AsyncSession) -> int:
    stmt = select(func.count()).where(
        ErasureRecord.kind == "user", ErasureRecord.reason == "person"
    )
    return (await session.scalars(stmt)).one()


# Offline copies


@dataclass(frozen=True)
class OpenCase:
    id: int
    code: str
    service: str
    status: str
    submitted_at: datetime
    updated_at: datetime
    lawyer: str | None


async def open_cases(session: AsyncSession) -> list[OpenCase]:
    stmt = (
        select(
            ServiceRequest.id,
            ServiceRequest.tracking_code,
            LegalService.title,
            ServiceRequest.status,
            ServiceRequest.submitted_at,
            ServiceRequest.updated_at,
            Provider.display_name,
        )
        .join(LegalService, LegalService.id == ServiceRequest.service_id)
        .outerjoin(Provider, Provider.id == LegalService.provider_id)
        .where(ServiceRequest.status.not_in(FINISHED))
        .order_by(ServiceRequest.submitted_at, ServiceRequest.id)
    )
    return [OpenCase(*row) for row in (await session.execute(stmt)).all()]


async def phones(session: AsyncSession, request_ids: Sequence[int]) -> dict[int, bytes]:
    stmt = select(ContactDetail.request_id, ContactDetail.phone_enc).where(
        ContactDetail.request_id.in_(request_ids)
    )
    return {rid: blob for rid, blob in (await session.execute(stmt)).all()}


async def add_offline_copy(
    session: AsyncSession,
    *,
    trigger: str,
    staff_id: int | None,
    open_count: int,
    content_sha256: str,
    status: str,
) -> int:
    stmt = (
        insert(OfflineCopy)
        .values(
            trigger=trigger,
            staff_id=staff_id,
            open_count=open_count,
            content_sha256=content_sha256,
            status=status,
        )
        .returning(OfflineCopy.id)
    )
    return (await session.scalars(stmt)).one()


async def last_offline_copy(session: AsyncSession, *, sent_only: bool) -> OfflineCopy | None:
    stmt = select(OfflineCopy).order_by(OfflineCopy.id.desc()).limit(1)
    if sent_only:
        stmt = stmt.where(OfflineCopy.status == "sent")
    return (await session.scalars(stmt)).first()


async def active_owner_chats(session: AsyncSession) -> list[tuple[int, int]]:
    """(staff id, Telegram chat id) of every active OWNER."""
    stmt = (
        select(StaffMember.id, User.telegram_user_id)
        .join(User, User.id == StaffMember.user_id)
        .where(
            StaffMember.role == "OWNER",
            StaffMember.is_active,
            User.telegram_user_id.is_not(None),
        )
    )
    return [
        (staff, chat) for staff, chat in (await session.execute(stmt)).all() if chat is not None
    ]
