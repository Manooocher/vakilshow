"""Cases as staff see and work on them: queue, case view, documents, information requests,
quotes, rejection, quote expiry (AC-04, AC-10, AC-11), and from slice 4 the agreement,
payment, result, closing and stopping (AC-12).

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
from datetime import date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.logging import log_event
from app.models import (
    Agreement,
    Attachment,
    InformationRequest,
    LegalService,
    Payment,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
    StaffMember,
)
from app.persian import tehran_today
from app.repositories import cases as repo
from app.repositories import privacy as privacy_repo
from app.repositories import requests as requests_repo
from app.repositories import staff as staff_repo
from app.services import legal_services, notifications
from app.services import staff as staff_service
from app.services.documents import DocumentStore, check
from app.services.intake import request_context

logger = logging.getLogger(__name__)

MIN_TEXT = 10
MAX_QUESTION = 1000
MAX_SCOPE = 1000
MAX_AMOUNT = 10**12  # toman, exclusive
VALIDITY_DAYS = (3, 7, 14)
REJECT_REASONS = ("out_of_scope", "deadline", "conflict", "capacity")
STOP_REASONS = ("no_agreement", "no_payment", "customer_withdrew", "office_unable")
MIN_REFERENCE = 3
MAX_REFERENCE = 64
MAX_NOTE = 2000
MAX_RESULT_FILES = 5

# Queue categories and the statuses in each. quote_expired waits for the lawyer, like a new
# request.
QUEUES: dict[str, tuple[str, ...]] = {
    "new": ("pending_review", "quote_expired"),
    "info": ("needs_information",),
    "offer": ("awaiting_customer_acceptance",),
    "agreed": ("awaiting_agreement", "awaiting_payment"),
    "work": ("in_progress", "delivered"),
    "closed": (
        "rejected",
        "cancelled",
        "quote_rejected",
        "closed",
        "cancelled_by_office",
    ),
}
# Who may do what, and from which statuses (docs/ux/flows.md, برش ۳ and ۴).
ALLOWED_FROM: dict[str, tuple[str, ...]] = {
    "ask": ("pending_review",),
    "quote": ("pending_review", "quote_expired"),
    "reject": ("pending_review", "needs_information"),
    "agreement": ("awaiting_agreement",),
    "payment": ("awaiting_payment",),
    "deliver": ("in_progress",),
    "close": ("delivered",),
    "stop": ("awaiting_agreement", "awaiting_payment", "in_progress"),
}
LAWYER_OR_OWNER = ("ask", "agreement", "payment", "stop")
ASKABLE = ALLOWED_FROM["ask"]
QUOTABLE = ALLOWED_FROM["quote"]
REJECTABLE = ALLOWED_FROM["reject"]


def question_context(request_id: int) -> str:
    return f"information_requests.question:{request_id}"


def answer_context(request_id: int) -> str:
    return f"information_requests.answer:{request_id}"


def scope_context(request_id: int) -> str:
    return f"quotes.scope:{request_id}"


def phone_context(request_id: int) -> str:
    return f"contact_details.phone:{request_id}"


def reference_context(request_id: int) -> str:
    return f"payments.reference:{request_id}"


def note_context(request_id: int) -> str:
    return f"deliveries.note:{request_id}"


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


@dataclass(frozen=True)
class Invalid:
    """The typed value breaks a rule (a date in the future, a reference too short)."""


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
class AgreementView:
    signed_on: date
    payment_first: bool


@dataclass(frozen=True)
class PaymentView:
    verified_at: datetime
    reference: str


@dataclass(frozen=True)
class DeliveryView:
    delivered_at: datetime | None
    note: str
    files: int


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
    agreement: AgreementView | None = None
    payment: PaymentView | None = None
    delivery: DeliveryView | None = None
    cancelled_by_customer: bool = False
    sees_access_log: bool = False  # the OWNER: «دسترسی‌ها به این پرونده»


@dataclass(frozen=True)
class DeliveryDraft:
    """The result as the lawyer is putting it together (ک۳۶-ک۳۹)."""

    request_id: int
    tracking_code: str
    note: str
    files: int


@dataclass(frozen=True)
class DraftRejected:
    reason: str  # too_long, too_short, too_big, bad_type, limit, duplicate
    draft: DeliveryDraft


@dataclass(frozen=True)
class Overview:
    counts: dict[str, int]
    undelivered: int


class Cases:
    def __init__(self, cipher: Cipher, documents: DocumentStore | None = None) -> None:
        self._cipher = cipher
        self._documents = documents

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
        lawyer = await staff_service.is_lawyer_of(session, member, request)
        owner = staff_service.is_owner(member)
        return frozenset(
            action
            for action, statuses in ALLOWED_FROM.items()
            if request.status in statuses and (lawyer or (owner and action in LAWYER_OR_OWNER))
        )

    async def view(
        self, session: AsyncSession, member: StaffMember, request_id: int
    ) -> CaseView | None:
        request = await self._visible(session, member, request_id)
        # Every view and every refused attempt is kept for the OWNER (F11, AC-21).
        await privacy_repo.add_access(
            session,
            actor="staff",
            staff_id=member.id,
            target_type="request",
            target_id=request_id,
            result="denied" if request is None else "shown",
        )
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
        answers = (
            {}
            if request.answers_enc is None
            else json.loads(
                self._cipher.decrypt(request.answers_enc, request_context(request.tracking_code))
            )
        )
        question = None
        info = await repo.latest_question(session, request.id)
        if info is not None:
            question = QuestionView(
                asked_at=info.asked_at,
                question=self._cipher.erasable_text(
                    info.question_enc, question_context(request.id)
                ),
                # Before it is sent, answer_enc holds the customer's unsent draft.
                answer=None
                if info.answer_enc is None or info.status != "answered"
                else self._cipher.decrypt_text(info.answer_enc, answer_context(request.id)),
                status=info.status,
                files=await repo.answer_files(session, info.id),  # sent files only
            )
        quote = None
        offer = await repo.latest_quote(session, request.id)
        if offer is not None:
            quote = QuoteView(
                id=offer.id,
                status=offer.status,
                amount=offer.amount,
                expires_at=offer.expires_at,
                scope=self._cipher.erasable_text(offer.scope_enc, scope_context(request.id)),
            )
        contact = await repo.contact(session, request.id)
        signed = await repo.agreement(session, request.id)
        paid = await repo.payment(session, request.id)
        result = await repo.delivery(session, request.id)
        last = await repo.last_event(session, request.id)
        return CaseView(
            request=request,
            service=await repo.service_of(session, request),
            answers={str(k): str(v) for k, v in answers.items()},
            documents=await repo.documents(session, request.id),
            question=question,
            quote=quote,
            reason_code=await repo.last_reason(session, request.id)
            if request.status in ("rejected", "cancelled_by_office")
            else None,
            phone=None
            if contact is None
            else self._cipher.decrypt_text(contact.phone_enc, phone_context(request.id)),
            undelivered=await repo.undelivered(session, request.id),
            actions=await self.actions(session, member, request),
            agreement=None
            if signed is None
            else AgreementView(signed.signed_on, signed.payment_first),
            payment=None
            if paid is None
            else PaymentView(
                paid.verified_at,
                self._cipher.erasable_text(paid.reference_enc, reference_context(request.id)),
            ),
            delivery=None
            if result is None or result.delivered_at is None
            else DeliveryView(
                result.delivered_at,
                self._note(result.note_enc, request.id),
                len(await repo.delivery_files(session, result.id)),
            ),
            cancelled_by_customer=request.status == "cancelled"
            and last is not None
            and last.actor_type == "customer",
            sees_access_log=member.role == "OWNER",
        )

    def _note(self, note_enc: bytes | None, request_id: int) -> str:
        if note_enc is None:
            return ""
        return self._cipher.decrypt_text(note_enc, note_context(request_id))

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
        """Record how sending a document that document() allowed went. A member who may not
        see it (no longer, or never) is recorded as denied, whatever the caller reports."""
        attachment = await repo.attachment(session, attachment_id)
        request = (
            None
            if attachment is None or attachment.request_id is None
            else await repo.get(session, attachment.request_id)
        )
        if (
            request is None
            or not staff_service.sees_cases(member)
            or not await staff_service.can_see(session, member, request)
        ):
            result = "denied"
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
        return Stale() if request.status not in ALLOWED_FROM[action] else Denied()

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

    # Slice 4: agreement, payment, result, close, stop
    async def record_agreement(
        self,
        session: AsyncSession,
        member: StaffMember,
        request_id: int,
        *,
        signed_on: date,
        payment_first: bool,
        now: datetime,
    ) -> Done | NotFound | Denied | Stale | Invalid:
        """The contract with the lawyer was signed outside the bot: awaiting_agreement →
        awaiting_payment (payment before work) or in_progress."""
        locked = await self._locked_for(
            session, member, request_id, "agreement", ALLOWED_FROM["agreement"]
        )
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        if not agreement_date_ok(signed_on, request.submitted_at, now):
            await session.commit()
            return Invalid()
        offer = await repo.latest_quote(session, request.id)
        if offer is None or offer.status != "accepted":  # impossible in awaiting_agreement
            await session.commit()
            return Stale()
        key = f"agreement:{request.id}:v{request.version}"
        to_status = "awaiting_payment" if payment_first else "in_progress"
        if not await self._move(
            session, request, to_status, key, actor_type="staff", actor_staff_id=member.id
        ) or not await repo.add_agreement(
            session,
            Agreement(
                request_id=request.id,
                quote_id=offer.id,
                signed_on=signed_on,
                payment_first=payment_first,
                recorded_by=member.id,
            ),
        ):
            await session.rollback()
            return Stale()
        await notifications.enqueue(
            session,
            request.user_id,
            "agreement_recorded",
            {"request_id": request.id},
            key,
            request.id,
        )
        await session.commit()
        log_event(logger, "case.agreement_recorded", staff_id=member.id, request_id=request.id)
        return Done(request.id)

    async def record_payment(
        self, session: AsyncSession, member: StaffMember, request_id: int, reference: str
    ) -> Done | NotFound | Denied | Stale | Invalid:
        """The fee was seen in the office's account: awaiting_payment → in_progress."""
        reference = reference.strip()
        if not MIN_REFERENCE <= len(reference) <= MAX_REFERENCE:
            await session.commit()
            return Invalid()
        locked = await self._locked_for(
            session, member, request_id, "payment", ALLOWED_FROM["payment"]
        )
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        key = f"payment:{request.id}:v{request.version}"
        if not await self._move(
            session, request, "in_progress", key, actor_type="staff", actor_staff_id=member.id
        ) or not await repo.add_payment(
            session,
            Payment(
                request_id=request.id,
                reference_enc=self._cipher.encrypt_text(reference, reference_context(request.id)),
                verified_by=member.id,
            ),
        ):
            await session.rollback()
            return Stale()
        await notifications.enqueue(
            session,
            request.user_id,
            "payment_recorded",
            {"request_id": request.id},
            key,
            request.id,
        )
        await session.commit()
        log_event(logger, "case.payment_recorded", staff_id=member.id, request_id=request.id)
        return Done(request.id)

    async def _draft(
        self, session: AsyncSession, member: StaffMember, request_id: int
    ) -> tuple[ServiceRequest, int, DeliveryDraft] | NotFound | Denied | Stale:
        """The lawyer's result draft, locked, created on first use."""
        locked = await self._locked_for(
            session, member, request_id, "deliver", ALLOWED_FROM["deliver"]
        )
        if not isinstance(locked, ServiceRequest):
            return locked
        result = await repo.start_delivery(session, locked.id, member.id)
        files = await repo.delivery_files(session, result.id, ("pending", "accepted"))
        draft = DeliveryDraft(
            locked.id, locked.tracking_code, self._note(result.note_enc, locked.id), len(files)
        )
        return locked, result.id, draft

    async def delivery_draft(
        self, session: AsyncSession, member: StaffMember, request_id: int
    ) -> DeliveryDraft | NotFound | Denied | Stale:
        found = await self._draft(session, member, request_id)
        await session.commit()
        return found[2] if isinstance(found, tuple) else found

    async def delivery_note(
        self, session: AsyncSession, member: StaffMember, request_id: int, note: str
    ) -> DeliveryDraft | DraftRejected | NotFound | Denied | Stale:
        found = await self._draft(session, member, request_id)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        request, delivery_id, draft = found
        note = note.strip()
        if not MIN_TEXT <= len(note) <= MAX_NOTE:
            await session.commit()
            return DraftRejected("too_short" if len(note) < MIN_TEXT else "too_long", draft)
        await repo.set_delivery_note(
            session, delivery_id, self._cipher.encrypt_text(note, note_context(request.id))
        )
        await session.commit()
        log_event(logger, "delivery.note_saved", request_id=request.id)
        return DeliveryDraft(request.id, request.tracking_code, note, draft.files)

    async def delivery_room(
        self, session: AsyncSession, member: StaffMember, request_id: int, file_unique_id: str
    ) -> DeliveryDraft | DraftRejected | NotFound | Denied | Stale:
        """Cheap check before downloading a result file."""
        found = await self._draft(session, member, request_id)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        request, _, draft = found
        duplicate = await repo.has_document(session, request.id, file_unique_id)
        await session.commit()
        if draft.files >= MAX_RESULT_FILES:
            return DraftRejected("limit", draft)
        if duplicate:
            return DraftRejected("duplicate", draft)
        return draft

    async def delivery_file(
        self,
        session: AsyncSession,
        member: StaffMember,
        request_id: int,
        *,
        data: bytes,
        claimed_type: str | None,
        original_name: str | None,
        file_unique_id: str,
    ) -> DeliveryDraft | DraftRejected | NotFound | Denied | Stale:
        """Check, encrypt and keep a result file as `pending` until the result is sent."""
        if self._documents is None:
            raise RuntimeError("Cases was built without a document store")
        content_type, reason = check(data, claimed_type)
        attachment = None
        if not reason:
            attachment = await self._documents.write(
                data,
                content_type,
                owner_user_id=member.user_id,
                original_name=original_name,
                file_unique_id=file_unique_id,
            )
        try:
            found = await self._draft(session, member, request_id)
            result: DeliveryDraft | DraftRejected | NotFound | Denied | Stale
            if not isinstance(found, tuple):
                result = found
            else:
                request, delivery_id, draft = found
                if attachment is None:
                    result = DraftRejected(reason, draft)
                elif draft.files >= MAX_RESULT_FILES:
                    result = DraftRejected("limit", draft)
                else:
                    # The result belongs to the customer: they receive it and may delete it.
                    attachment.owner_user_id = request.user_id
                    attachment.uploaded_by = "staff"
                    attachment.request_id = request.id
                    attachment.delivery_id = delivery_id
                    attachment.status = "pending"
                    if await repo.add_document(session, attachment):
                        log_event(
                            logger,
                            "delivery.file_accepted",
                            request_id=request.id,
                            attachment_id=attachment.id,
                        )
                        attachment = None
                        result = DeliveryDraft(
                            request.id, request.tracking_code, draft.note, draft.files + 1
                        )
                    else:
                        result = DraftRejected("duplicate", draft)
            await session.commit()
        except BaseException:
            await session.rollback()
            if attachment is not None:
                await self._documents.delete(attachment.storage_key)
            raise
        if attachment is not None:
            await self._documents.delete(attachment.storage_key)
        if reason:
            log_event(logger, "attachment.rejected", reason=reason)
        return result

    async def deliver(
        self, session: AsyncSession, member: StaffMember, request_id: int, now: datetime
    ) -> Done | DeliveryDraft | NotFound | Denied | Stale:
        """Send the result: in_progress → delivered. A draft without a note comes back
        unchanged."""
        found = await self._draft(session, member, request_id)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        request, delivery_id, draft = found
        if len(draft.note) < MIN_TEXT:
            await session.commit()
            return draft
        key = f"deliver:{request.id}:v{request.version}"
        if not await self._move(
            session, request, "delivered", key, actor_type="staff", actor_staff_id=member.id
        ):
            await session.commit()
            return Stale()
        await repo.mark_delivered(session, delivery_id, now)
        await notifications.enqueue(
            session,
            request.user_id,
            "result_delivered",
            {"request_id": request.id},
            key,
            request.id,
        )
        await session.commit()
        log_event(logger, "case.result_delivered", staff_id=member.id, request_id=request.id)
        return Done(request.id)

    async def close(
        self, session: AsyncSession, member: StaffMember, request_id: int
    ) -> Done | NotFound | Denied | Stale:
        """delivered → closed."""
        locked = await self._locked_for(session, member, request_id, "close", ALLOWED_FROM["close"])
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        key = f"close:{request.id}:v{request.version}"
        if not await self._move(
            session, request, "closed", key, actor_type="staff", actor_staff_id=member.id
        ):
            await session.commit()
            return Stale()
        await notifications.enqueue(
            session, request.user_id, "request_closed", {"request_id": request.id}, key, request.id
        )
        await session.commit()
        log_event(logger, "case.closed", staff_id=member.id, request_id=request.id)
        return Done(request.id)

    async def stop(
        self, session: AsyncSession, member: StaffMember, request_id: int, reason: str
    ) -> Done | NotFound | Denied | Stale:
        """The office stops after acceptance, with a fixed reason → cancelled_by_office."""
        if reason not in STOP_REASONS:
            await session.commit()
            return Stale()
        locked = await self._locked_for(session, member, request_id, "stop", ALLOWED_FROM["stop"])
        if not isinstance(locked, ServiceRequest):
            return locked
        request = locked
        key = f"stop:{request.id}:v{request.version}"
        if not await self._move(
            session,
            request,
            "cancelled_by_office",
            key,
            actor_type="staff",
            actor_staff_id=member.id,
            reason_code=reason,
        ):
            await session.commit()
            return Stale()
        await notifications.enqueue(
            session, request.user_id, "office_stopped", {"request_id": request.id}, key, request.id
        )
        await session.commit()
        log_event(logger, "case.stopped", staff_id=member.id, request_id=request.id, reason=reason)
        return Done(request.id)


def agreement_date_ok(signed_on: date, submitted_at: datetime, now: datetime) -> bool:
    """Not in the future and not before the request was submitted (Tehran dates)."""
    return tehran_today(submitted_at) <= signed_on <= tehran_today(now)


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
