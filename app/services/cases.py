"""Cases as staff see and work on them: queue, case view, documents, information requests,
quotes, rejection, and quote expiry (AC-04, AC-10, AC-11).

Every function takes the acting staff member and checks, here and not in handlers, that the
member may see the case (staff.case_scope) and may do the action (role table in
docs/ux/flows.md, برش ۳). A case outside the member's scope is reported exactly like a
missing id, so ids reveal nothing.

State changes lock the request row, check its status, write the history event with a unique
idempotency key, and add the notification rows, all in one transaction.
"""

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.logging import log_event
from app.models import (
    Attachment,
    InformationRequest,
    LegalService,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
    StaffMember,
)
from app.repositories import cases as repo
from app.repositories import requests as requests_repo
from app.repositories import staff as staff_repo
from app.services import legal_services, notifications
from app.services import staff as staff_service
from app.services.intake import request_context

logger = logging.getLogger(__name__)

MIN_TEXT = 10
MAX_QUESTION = 1000
MAX_SCOPE = 1000
MAX_AMOUNT = 10**12  # toman, exclusive
VALIDITY_DAYS = (3, 7, 14)
REJECT_REASONS = ("out_of_scope", "deadline", "conflict", "capacity")

# Queue categories and the statuses in each. quote_expired waits for the lawyer, like a new
# request. awaiting_payment and in_progress arrive in slice 4.
QUEUES: dict[str, tuple[str, ...]] = {
    "new": ("pending_review", "quote_expired"),
    "info": ("needs_information",),
    "offer": ("awaiting_customer_acceptance",),
    "agreed": ("awaiting_agreement", "awaiting_payment", "in_progress"),
    "closed": (
        "rejected",
        "cancelled",
        "quote_rejected",
        "closed",
        "delivered",
        "cancelled_by_office",
    ),
}
ASKABLE = ("pending_review",)
QUOTABLE = ("pending_review", "quote_expired")
REJECTABLE = ("pending_review", "needs_information")


def question_context(request_id: int) -> str:
    return f"information_requests.question:{request_id}"


def answer_context(request_id: int) -> str:
    return f"information_requests.answer:{request_id}"


def scope_context(request_id: int) -> str:
    return f"quotes.scope:{request_id}"


def phone_context(request_id: int) -> str:
    return f"contact_details.phone:{request_id}"


# Outcomes
@dataclass(frozen=True)
class NotFound:
    """Missing, or outside the member's scope: the same answer for both."""


@dataclass(frozen=True)
class Denied:
    """The member sees the case but their role may not do this."""


@dataclass(frozen=True)
class Stale:
    """The case moved on (another member, a double tap, an old button)."""


@dataclass(frozen=True)
class LicenceInvalid:
    pass


@dataclass(frozen=True)
class Done:
    request_id: int


# Views
@dataclass(frozen=True)
class QuestionView:
    asked_at: datetime
    question: str
    answer: str | None
    status: str
    files: int


@dataclass(frozen=True)
class QuoteView:
    id: int
    status: str
    amount: int
    expires_at: datetime
    scope: str


@dataclass(frozen=True)
class CaseView:
    request: ServiceRequest
    service: LegalService
    answers: dict[str, str]
    documents: Sequence[Attachment]
    question: QuestionView | None
    quote: QuoteView | None
    reason_code: str | None
    phone: str | None
    undelivered: int
    actions: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class Overview:
    counts: dict[str, int]
    undelivered: int


class Cases:
    def __init__(self, cipher: Cipher) -> None:
        self._cipher = cipher

    # Reading
    async def overview(self, session: AsyncSession, member: StaffMember) -> Overview:
        scope = await staff_service.case_scope(session, member)
        by_status = await repo.counts(session, scope)
        counts = {
            name: sum(by_status.get(status, 0) for status in statuses)
            for name, statuses in QUEUES.items()
        }
        undelivered = await repo.undelivered_total(session, scope)
        await session.commit()
        return Overview(counts, undelivered)

    async def queue(
        self, session: AsyncSession, member: StaffMember, category: str
    ) -> Sequence[ServiceRequest]:
        scope = await staff_service.case_scope(session, member)
        if scope == set() or category not in QUEUES:
            await session.commit()
            return []
        found = await repo.queue(
            session, QUEUES[category], scope, newest_first=category == "closed"
        )
        await session.commit()
        return found

    async def _visible(
        self,
        session: AsyncSession,
        member: StaffMember,
        request_id: int,
        *,
        lock: bool = False,
    ) -> ServiceRequest | None:
        request = await repo.get(session, request_id, lock=lock)
        if request is None or not await staff_service.can_see(session, member, request):
            log_event(
                logger,
                "case.access_denied",
                staff_id=member.id,
                request_id=request_id,
            )
            return None
        return request

    async def actions(
        self, session: AsyncSession, member: StaffMember, request: ServiceRequest
    ) -> frozenset[str]:
        allowed: set[str] = set()
        lawyer = await staff_service.is_lawyer_of(session, member, request)
        if request.status in ASKABLE and (lawyer or member.role == "OWNER"):
            allowed.add("ask")
        if request.status in QUOTABLE and lawyer:
            allowed.add("quote")
        if request.status in REJECTABLE and lawyer:
            allowed.add("reject")
        return frozenset(allowed)

    async def view(
        self, session: AsyncSession, member: StaffMember, request_id: int
    ) -> CaseView | None:
        request = await self._visible(session, member, request_id)
        if request is None:
            await session.commit()
            return None
        result = await self._view(session, member, request)
        await session.commit()
        log_event(logger, "case.viewed", staff_id=member.id, request_id=request.id)
        return result

    async def _view(
        self, session: AsyncSession, member: StaffMember, request: ServiceRequest
    ) -> CaseView:
        answers = json.loads(
            self._cipher.decrypt(request.answers_enc, request_context(request.tracking_code))
        )
        question = None
        info = await repo.latest_question(session, request.id)
        if info is not None:
            question = QuestionView(
                asked_at=info.asked_at,
                question=self._cipher.decrypt_text(info.question_enc, question_context(request.id)),
                answer=None
                if info.answer_enc is None
                else self._cipher.decrypt_text(info.answer_enc, answer_context(request.id)),
                status=info.status,
                files=await repo.answer_files(session, info.id),
            )
        quote = None
        offer = await repo.latest_quote(session, request.id)
        if offer is not None:
            quote = QuoteView(
                id=offer.id,
                status=offer.status,
                amount=offer.amount,
                expires_at=offer.expires_at,
                scope=self._cipher.decrypt_text(offer.scope_enc, scope_context(request.id)),
            )
        contact = await repo.contact(session, request.id)
        return CaseView(
            request=request,
            service=await repo.service_of(session, request),
            answers={str(k): str(v) for k, v in answers.items()},
            documents=await repo.documents(session, request.id),
            question=question,
            quote=quote,
            reason_code=await repo.last_reason(session, request.id)
            if request.status == "rejected"
            else None,
            phone=None
            if contact is None
            else self._cipher.decrypt_text(contact.phone_enc, phone_context(request.id)),
            undelivered=await repo.undelivered(session, request.id),
            actions=await self.actions(session, member, request),
        )

    async def find(
        self, session: AsyncSession, member: StaffMember, tracking_code: str
    ) -> int | None:
        """The id of a case with this tracking code that the member may see."""
        request = await repo.by_code(session, tracking_code.strip().upper())
        if request is None or not await staff_service.can_see(session, member, request):
            await session.commit()
            log_event(logger, "case.search_not_found", staff_id=member.id)
            return None
        await session.commit()
        return request.id

    # Documents
    async def document(
        self, session: AsyncSession, member: StaffMember, attachment_id: int
    ) -> tuple[Attachment, ServiceRequest, int] | None:
        """A document the member may see. A refusal is logged as `denied` and committed."""
        attachment = await repo.attachment(session, attachment_id)
        request = (
            None
            if attachment is None or attachment.request_id is None
            else await repo.get(session, attachment.request_id)
        )
        allowed = (
            attachment is not None
            and attachment.status == "accepted"
            and request is not None
            and staff_service.sees_cases(member)
            and await staff_service.can_see(session, member, request)
        )
        if not allowed or attachment is None or request is None:
            if attachment is not None:
                await repo.log_document_access(session, attachment.id, member.id, "denied")
            await session.commit()
            log_event(
                logger,
                "document.access_denied",
                staff_id=member.id,
                attachment_id=attachment_id,
            )
            return None
        documents = await repo.documents(session, request.id)
        number = next((i for i, d in enumerate(documents, start=1) if d.id == attachment.id), 0)
        await session.commit()
        return attachment, request, number

    async def log_view(
        self, session: AsyncSession, member: StaffMember, attachment_id: int, result: str
    ) -> None:
        await repo.log_document_access(session, attachment_id, member.id, result)
        await session.commit()
        log_event(
            logger,
            "document.viewed" if result == "sent" else "document.view_failed",
            staff_id=member.id,
            attachment_id=attachment_id,
        )

    async def check(
        self, session: AsyncSession, member: StaffMember, request_id: int, action: str
    ) -> ServiceRequest | NotFound | Denied | Stale:
        """Whether the member may start `action` (ask, quote, reject) on the case now. The
        action itself checks again under the lock."""
        request = await self._visible(session, member, request_id)
        if request is None:
            await session.commit()
            return NotFound()
        allowed = await self.actions(session, member, request)
        await session.commit()
        if action in allowed:
            return request
        statuses = {"ask": ASKABLE, "quote": QUOTABLE, "reject": REJECTABLE}[action]
        return Stale() if request.status not in statuses else Denied()

    # Changing state
    async def _locked_for(
        self,
        session: AsyncSession,
        member: StaffMember,
        request_id: int,
        action: str,
        allowed: tuple[str, ...],
    ) -> ServiceRequest | NotFound | Denied | Stale:
        # The member row first, locked: a deactivation that commits while this press is on
        # its way is seen here, and one that starts now waits for this change (verifier F12).
        current = await staff_repo.get(session, member.id, lock=True)
        if current is None or not current.is_active:
            await session.commit()
            return NotFound()
        request = await self._visible(session, member, request_id, lock=True)
        if request is None:
            await session.commit()
            return NotFound()
        if request.status not in allowed:
            await session.commit()
            return Stale()
        if action not in await self.actions(session, member, request):
            await session.commit()
            log_event(
                logger,
                "case.action_denied",
                staff_id=member.id,
                request_id=request.id,
                action=action,
            )
            return Denied()
        return request

    async def _move(
        self,
        session: AsyncSession,
        request: ServiceRequest,
        to_status: str,
        key: str,
        *,
        actor_type: str,
        actor_staff_id: int | None = None,
        reason_code: str | None = None,
    ) -> bool:
        """Record the event and change the status. False if the key was used (a repeat)."""
        added = await requests_repo.add_event(
            session,
            RequestStatusEvent(
                request_id=request.id,
                from_status=request.status,
                to_status=to_status,
                actor_type=actor_type,
                actor_staff_id=actor_staff_id,
                reason_code=reason_code,
                idempotency_key=key,
            ),
        )
        if added:
            await repo.set_status(session, request.id, to_status)
        return added

    async def ask(
        self,
        session: AsyncSession,
        member: StaffMember,
        request_id: int,
        question: str,
    ) -> Done | NotFound | Denied | Stale:
        """Send the customer a question: pending_review → needs_information."""
        question = question.strip()
        if not MIN_TEXT <= len(question) <= MAX_QUESTION:
            await session.commit()
            return Stale()
        locked = await self._locked_for(session, member, request_id, "ask", ASKABLE)
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        key = f"ask:{request.id}:v{request.version}"
        if not await self._move(
            session,
            request,
            "needs_information",
            key,
            actor_type="staff",
            actor_staff_id=member.id,
        ):
            await session.commit()
            return Stale()
        info = await repo.add_question(
            session,
            InformationRequest(
                request_id=request.id,
                asked_by=member.id,
                question_enc=self._cipher.encrypt_text(question, question_context(request.id)),
            ),
        )
        await notifications.enqueue(
            session, request.user_id, "info_requested", {"info_id": info.id}, key, request.id
        )
        await session.commit()
        log_event(logger, "case.information_requested", staff_id=member.id, request_id=request.id)
        return Done(request.id)

    async def quote(
        self,
        session: AsyncSession,
        member: StaffMember,
        request_id: int,
        *,
        amount: int,
        scope: str,
        days: int,
        now: datetime,
    ) -> Done | NotFound | Denied | Stale | LicenceInvalid:
        """Offer a fee: pending_review or quote_expired → awaiting_customer_acceptance."""
        scope = scope.strip()
        if (
            not 0 < amount < MAX_AMOUNT
            or not MIN_TEXT <= len(scope) <= MAX_SCOPE
            or days not in VALIDITY_DAYS
        ):
            await session.commit()
            return Stale()
        locked = await self._locked_for(session, member, request_id, "quote", QUOTABLE)
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        service = await repo.service_of(session, request)
        if not await legal_services.lawyer_qualified(session, service.provider_id, now):
            await session.commit()
            log_event(logger, "case.quote_licence_invalid", request_id=request.id)
            return LicenceInvalid()
        key = f"quote:{request.id}:v{request.version}"
        if not await self._move(
            session,
            request,
            "awaiting_customer_acceptance",
            key,
            actor_type="staff",
            actor_staff_id=member.id,
        ):
            await session.commit()
            return Stale()
        offer = await repo.add_quote(
            session,
            Quote(
                request_id=request.id,
                amount=amount,
                scope_enc=self._cipher.encrypt_text(scope, scope_context(request.id)),
                expires_at=now + timedelta(days=days),
                created_by=member.id,
            ),
        )
        await notifications.enqueue(
            session, request.user_id, "quote_offer", {"quote_id": offer.id}, key, request.id
        )
        await session.commit()
        log_event(
            logger,
            "case.quote_sent",
            staff_id=member.id,
            request_id=request.id,
            quote_id=offer.id,
        )
        return Done(request.id)

    async def reject(
        self, session: AsyncSession, member: StaffMember, request_id: int, reason: str
    ) -> Done | NotFound | Denied | Stale:
        """Decline the request with a fixed reason: pending_review or needs_information →
        rejected. An open question is cancelled."""
        if reason not in REJECT_REASONS:
            await session.commit()
            return Stale()
        locked = await self._locked_for(session, member, request_id, "reject", REJECTABLE)
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        key = f"reject:{request.id}:v{request.version}"
        if not await self._move(
            session,
            request,
            "rejected",
            key,
            actor_type="staff",
            actor_staff_id=member.id,
            reason_code=reason,
        ):
            await session.commit()
            return Stale()
        await repo.close_open_questions(session, request.id, "cancelled")
        await notifications.enqueue(
            session,
            request.user_id,
            "request_rejected",
            {"request_id": request.id},
            key,
            request.id,
        )
        await session.commit()
        log_event(logger, "case.rejected", staff_id=member.id, request_id=request.id, reason=reason)
        return Done(request.id)


# Quote expiry: used by the worker and when a customer answers an expired quote.
async def expire_quote(session: AsyncSession, quote_id: int, now: datetime) -> bool:
    """Close an open quote whose time has passed: awaiting_customer_acceptance →
    quote_expired, with notices to both sides. The caller commits. Locks the request first,
    then the quote, in the same order as every other change."""
    offer = await repo.quote(session, quote_id)
    if offer is None:
        return False
    request = await repo.get(session, offer.request_id, lock=True)
    offer = await repo.quote(session, quote_id, lock=True)
    if (
        request is None
        or offer is None
        or offer.status != "sent"
        or offer.expires_at > now
        or request.status != "awaiting_customer_acceptance"
    ):
        return False
    key = f"expire:{offer.id}"
    added = await requests_repo.add_event(
        session,
        RequestStatusEvent(
            request_id=request.id,
            from_status=request.status,
            to_status="quote_expired",
            actor_type="system",
            idempotency_key=key,
        ),
    )
    if not added:
        return False
    await repo.set_status(session, request.id, "quote_expired")
    await repo.set_quote_status(session, offer.id, "expired", now)
    await notifications.enqueue(
        session, request.user_id, "quote_expired", {"request_id": request.id}, key, request.id
    )
    service = await repo.service_of(session, request)
    await notifications.notify_staff(session, service, "quote_expired_staff", request.id, key)
    log_event(logger, "quote.expired", request_id=request.id, quote_id=offer.id)
    return True


EXPIRY_BATCH = 50


async def expire_due(session: AsyncSession, now: datetime) -> int:
    """Expire every quote whose time has passed. Returns how many."""
    due = [offer.id for offer in await repo.expired_quotes(session, now, EXPIRY_BATCH)]
    await session.commit()  # release the SKIP LOCKED rows; each is re-locked below
    expired = 0
    for quote_id in due:
        if await expire_quote(session, quote_id, now):
            expired += 1
        await session.commit()
    return expired
