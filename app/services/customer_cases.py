"""What a customer does with the office's question and offer (AC-11), and the optional phone
number after an accepted offer.

Every lookup that starts from an id in a button checks that the request belongs to the
caller; someone else's id gets the same answer as a missing one (AC-04, AC-13).
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.logging import log_event
from app.models import (
    Attachment,
    InformationRequest,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
)
from app.repositories import cases as repo
from app.repositories import requests as requests_repo
from app.services import notifications, uploads
from app.services.cases import (
    answer_context,
    expire_quote,
    note_context,
    phone_context,
    question_context,
    scope_context,
)
from app.services.documents import DocumentStore, check
from app.services.inputs import ANSWER, PHONE, Inputs, InputState
from app.services.my_requests import CANCELLABLE

logger = logging.getLogger(__name__)

MAX_ANSWER = 2000
DRAFT_FILES = ("pending", "accepted")
PHONE_CONSENT = "phone_contact"
# Raise when PHONE_ASK in fa.py changes, so a new consent is recorded.
PHONE_CONSENT_VERSION = 1


@dataclass(frozen=True)
class NotFound:
    pass


@dataclass(frozen=True)
class Erased:
    """The request's content was erased after the retention period."""

    request_id: int


@dataclass(frozen=True)
class Closed:
    """The question or offer is no longer open; the handler shows the request instead."""

    request_id: int


@dataclass(frozen=True)
class AnswerView:
    input_id: int
    info_id: int
    question: str
    text: str
    files: int


@dataclass(frozen=True)
class AnswerRejected:
    reason: str  # too_long, too_big, bad_type, limit, duplicate
    view: AnswerView


@dataclass(frozen=True)
class AnswerEmpty:
    pass


@dataclass(frozen=True)
class AnswerSent:
    request: ServiceRequest


@dataclass(frozen=True)
class Cancelled:
    request: ServiceRequest


@dataclass(frozen=True)
class ResultView:
    request: ServiceRequest
    note: str
    files: Sequence[Attachment]


@dataclass(frozen=True)
class OfferView:
    quote: Quote
    request: ServiceRequest
    scope: str


@dataclass(frozen=True)
class Accepted:
    request: ServiceRequest


@dataclass(frozen=True)
class Declined:
    request: ServiceRequest


class CustomerCases:
    def __init__(self, cipher: Cipher, documents: DocumentStore, inputs: Inputs) -> None:
        self._cipher = cipher
        self._documents = documents
        self._inputs = inputs

    async def _own_question(
        self, session: AsyncSession, user_id: int, info_id: int, *, lock: bool = False
    ) -> tuple[InformationRequest, ServiceRequest] | None:
        info = await repo.question(session, info_id)
        request = None if info is None else await repo.get(session, info.request_id, lock=lock)
        if info is None or request is None or request.user_id != user_id:
            log_event(logger, "question.not_found_for_user", user_id=user_id, info_id=info_id)
            return None
        if lock:  # request first, then the question: the order every change uses
            info = await repo.question(session, info_id, lock=True)
            if info is None:  # impossible: questions are not deleted
                return None
        return info, request

    async def _answer_view(
        self, session: AsyncSession, info: InformationRequest, state: InputState
    ) -> AnswerView:
        return AnswerView(
            input_id=state.id,
            info_id=info.id,
            question=self._cipher.erasable_text(
                info.question_enc, question_context(info.request_id)
            ),
            text=self._draft_text(info),
            files=await repo.answer_files(session, info.id, DRAFT_FILES),
        )

    def _draft_text(self, info: InformationRequest) -> str:
        if info.answer_enc is None:
            return ""
        return self._cipher.decrypt_text(info.answer_enc, answer_context(info.request_id))

    async def open_answer(
        self, session: AsyncSession, user_id: int, info_id: int
    ) -> AnswerView | Closed | NotFound:
        """«پاسخ دادن»: open (or reopen, keeping what was typed) the answer to a question."""
        found = await self._own_question(session, user_id, info_id, lock=True)
        if found is None:
            await session.commit()
            return NotFound()
        info, request = found
        if info.status != "open" or request.status != "needs_information":
            await session.commit()
            return Closed(request.id)
        state = await self._inputs.start(session, user_id, ANSWER, info.id)
        view = await self._answer_view(session, info, state)
        await session.commit()
        return view

    async def _open_input(
        self, session: AsyncSession, user_id: int, input_id: int | None
    ) -> tuple[InputState, InformationRequest, ServiceRequest] | Closed | NotFound:
        """The caller's answer input (by id, or the focused one) with its open question,
        all locked. Closes the input if the question was closed meanwhile."""
        if input_id is None:
            current = await self._inputs.current(session, user_id)
            if current is None or not current.is_focused or current.kind != ANSWER:
                return NotFound()
            input_id = current.id
        state = await self._inputs.owned(session, user_id, input_id, lock=False)
        if state is None or state.kind != ANSWER or state.target_id is None:
            return NotFound()
        found = await self._own_question(session, user_id, state.target_id, lock=True)
        if found is None:
            return NotFound()
        info, request = found
        locked = await self._inputs.owned(session, user_id, input_id, lock=True)
        if locked is None:  # sent from another device meanwhile
            return Closed(request.id)
        if info.status != "open" or request.status != "needs_information":
            await self._inputs.remove(session, locked)
            return Closed(request.id)
        return locked, info, request

    async def answer_text(
        self, session: AsyncSession, user_id: int, text: str
    ) -> AnswerView | AnswerRejected | Closed | NotFound:
        """Text typed while the answer screen is open replaces the earlier text."""
        found = await self._open_input(session, user_id, None)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        state, info, _ = found
        text = text.strip()
        if len(text) > MAX_ANSWER:
            view = await self._answer_view(session, info, state)
            await session.commit()
            return AnswerRejected("too_long", view)
        # Kept on the open question, not in the input: accepting another offer replaces the
        # input but not what was typed here (verifier F16).
        info.answer_enc = (
            self._cipher.encrypt_text(text, answer_context(info.request_id)) if text else None
        )
        await session.flush()
        view = await self._answer_view(session, info, state)
        await session.commit()
        log_event(logger, "answer.text_saved", info_id=info.id)
        return view

    async def current_answer(self, session: AsyncSession, user_id: int) -> AnswerView | None:
        """The answer screen as it stands, for repeating it after an error."""
        found = await self._open_input(session, user_id, None)
        if not isinstance(found, tuple):
            await session.commit()
            return None
        state, info, _ = found
        view = await self._answer_view(session, info, state)
        await session.commit()
        return view

    async def answer_for_file(
        self, session: AsyncSession, user_id: int, file_unique_id: str
    ) -> AnswerView | AnswerRejected | Closed | NotFound:
        """Cheap check before downloading a file for the focused answer."""
        found = await self._open_input(session, user_id, None)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        state, info, request = found
        view = await self._answer_view(session, info, state)
        duplicate = await repo.has_document(session, request.id, file_unique_id)
        await session.commit()
        if view.files >= uploads.MAX_DOCUMENTS:
            return AnswerRejected("limit", view)
        if duplicate:
            return AnswerRejected("duplicate", view)
        return view

    async def answer_file(
        self,
        session: AsyncSession,
        user_id: int,
        input_id: int,
        *,
        data: bytes,
        claimed_type: str | None,
        original_name: str | None,
        file_unique_id: str,
    ) -> AnswerView | AnswerRejected | Closed | NotFound:
        """Check, encrypt and attach a file to the request, marked as part of the answer.
        The file is written before its row and removed if the row is not committed."""
        content_type, reason = check(data, claimed_type)
        attachment = None
        if not reason:
            attachment = await self._documents.write(
                data,
                content_type,
                owner_user_id=user_id,
                original_name=original_name,
                file_unique_id=file_unique_id,
            )
        try:
            found = await self._open_input(session, user_id, input_id)
            if not isinstance(found, tuple):
                await session.commit()
                result: AnswerView | AnswerRejected | Closed | NotFound = found
            else:
                state, info, request = found
                if attachment is None:
                    result = AnswerRejected(reason, await self._answer_view(session, info, state))
                elif (
                    await repo.answer_files(session, info.id, DRAFT_FILES) >= uploads.MAX_DOCUMENTS
                ):
                    result = AnswerRejected("limit", await self._answer_view(session, info, state))
                else:
                    attachment.request_id = request.id
                    attachment.information_request_id = info.id
                    attachment.status = "pending"  # staff see it once the answer is sent
                    if await repo.add_document(session, attachment):
                        log_event(
                            logger,
                            "answer.file_accepted",
                            info_id=info.id,
                            attachment_id=attachment.id,
                        )
                        attachment = None  # kept: its row is committed below
                        result = await self._answer_view(session, info, state)
                    else:
                        result = AnswerRejected(
                            "duplicate", await self._answer_view(session, info, state)
                        )
                await session.commit()
        except BaseException:
            await session.rollback()
            if attachment is not None:
                await self._documents.delete(attachment.storage_key)
            raise
        if attachment is not None:  # written but not attached
            await self._documents.delete(attachment.storage_key)
        if isinstance(result, AnswerRejected) and reason:
            log_event(logger, "attachment.rejected", reason=reason)
        return result

    async def send_answer(
        self, session: AsyncSession, user_id: int, input_id: int, now: datetime
    ) -> AnswerSent | AnswerEmpty | Closed | NotFound:
        """«فرستادن پاسخ»: needs_information → pending_review, and the lawyer is told."""
        found = await self._open_input(session, user_id, input_id)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        state, info, request = found
        text = self._draft_text(info)
        if not text and await repo.answer_files(session, info.id, DRAFT_FILES) == 0:
            await session.commit()
            return AnswerEmpty()
        key = f"answer:{info.id}"
        added = await requests_repo.add_event(
            session,
            RequestStatusEvent(
                request_id=request.id,
                from_status=request.status,
                to_status="pending_review",
                actor_type="customer",
                idempotency_key=key,
            ),
        )
        if not added:  # impossible while the question is open; kept as a guard
            await session.commit()
            return Closed(request.id)
        info.status = "answered"
        info.answered_at = now
        await repo.accept_pending_answer_files(session, info.id)
        await repo.set_status(session, request.id, "pending_review")
        await self._inputs.remove(session, state)
        service = await repo.service_of(session, request)
        await notifications.notify_staff(session, service, "info_answered", request.id, key)
        await session.commit()
        await session.refresh(request)
        log_event(logger, "answer.sent", request_id=request.id, info_id=info.id)
        return AnswerSent(request)

    # Offers
    async def _own_quote(
        self, session: AsyncSession, user_id: int, quote_id: int, *, lock: bool = False
    ) -> tuple[Quote, ServiceRequest] | None:
        offer = await repo.quote(session, quote_id)
        request = None if offer is None else await repo.get(session, offer.request_id, lock=lock)
        if offer is None or request is None or request.user_id != user_id:
            log_event(logger, "quote.not_found_for_user", user_id=user_id, quote_id=quote_id)
            return None
        if lock:
            offer = await repo.quote(session, quote_id, lock=True)
            if offer is None:  # impossible: quotes are not deleted
                return None
        return offer, request

    async def _open_offer(
        self, session: AsyncSession, user_id: int, quote_id: int, now: datetime
    ) -> tuple[Quote, ServiceRequest] | Closed | NotFound:
        """The caller's quote, locked, if still open. One past its time is expired here, in
        this transaction, even if the worker has not got to it yet."""
        found = await self._own_quote(session, user_id, quote_id, lock=True)
        if found is None:
            return NotFound()
        offer, request = found
        if offer.status == "sent" and offer.expires_at <= now:
            await expire_quote(session, offer.id, now)
            return Closed(request.id)
        if offer.status != "sent" or request.status != "awaiting_customer_acceptance":
            return Closed(request.id)
        return offer, request

    async def offer(
        self, session: AsyncSession, user_id: int, quote_id: int, now: datetime
    ) -> OfferView | Closed | NotFound:
        found = await self._open_offer(session, user_id, quote_id, now)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        offer, request = found
        scope = self._cipher.erasable_text(offer.scope_enc, scope_context(request.id))
        await session.commit()
        return OfferView(offer, request, scope)

    async def accept(
        self, session: AsyncSession, user_id: int, quote_id: int, now: datetime
    ) -> Accepted | Closed | NotFound:
        """awaiting_customer_acceptance → awaiting_agreement. Then the phone is asked for."""
        found = await self._open_offer(session, user_id, quote_id, now)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        offer, request = found
        key = f"accept:{offer.id}"
        if not await self._decide(session, request, "awaiting_agreement", key):
            await session.commit()
            return Closed(request.id)
        await repo.set_quote_status(session, offer.id, "accepted", now)
        service = await repo.service_of(session, request)
        await notifications.notify_staff(session, service, "quote_accepted", request.id, key)
        await self._inputs.start(session, user_id, PHONE, request.id)
        await session.commit()
        await session.refresh(request)
        log_event(logger, "quote.accepted", request_id=request.id, quote_id=offer.id)
        return Accepted(request)

    async def decline(
        self, session: AsyncSession, user_id: int, quote_id: int, now: datetime
    ) -> Declined | Closed | NotFound:
        """awaiting_customer_acceptance → quote_rejected. The request is closed."""
        found = await self._open_offer(session, user_id, quote_id, now)
        if not isinstance(found, tuple):
            await session.commit()
            return found
        offer, request = found
        key = f"decline:{offer.id}"
        if not await self._decide(session, request, "quote_rejected", key):
            await session.commit()
            return Closed(request.id)
        await repo.set_quote_status(session, offer.id, "rejected", now)
        service = await repo.service_of(session, request)
        await notifications.notify_staff(session, service, "quote_declined", request.id, key)
        await session.commit()
        await session.refresh(request)
        log_event(logger, "quote.declined", request_id=request.id, quote_id=offer.id)
        return Declined(request)

    async def _decide(
        self, session: AsyncSession, request: ServiceRequest, to_status: str, key: str
    ) -> bool:
        added = await requests_repo.add_event(
            session,
            RequestStatusEvent(
                request_id=request.id,
                from_status=request.status,
                to_status=to_status,
                actor_type="customer",
                idempotency_key=key,
            ),
        )
        if added:
            await repo.set_status(session, request.id, to_status)
        return added

    # Phone
    async def phone_pending(self, session: AsyncSession, user_id: int) -> bool:
        current = await self._inputs.current(session, user_id)
        await session.commit()
        return current is not None and current.kind == PHONE

    async def save_phone(self, session: AsyncSession, user_id: int, phone: str) -> str:
        """Store the number the person shared from their own account, with its consent.
        Returns saved, already (this request has a number) or not_asked (no phone question
        is waiting: already answered, or replaced) (verifier F14)."""
        state = await self._inputs.current(session, user_id, lock=True)
        if state is None or state.kind != PHONE or state.target_id is None:
            await session.commit()
            return "not_asked"
        request = await repo.get(session, state.target_id)
        if request is None or request.user_id != user_id:
            await self._inputs.remove(session, state)
            await session.commit()
            return "not_asked"
        stored = await repo.add_contact(
            session,
            user_id,
            request.id,
            PHONE_CONSENT,
            PHONE_CONSENT_VERSION,
            self._cipher.encrypt_text(phone, phone_context(request.id)),
        )
        await self._inputs.remove(session, state)
        await session.commit()
        log_event(logger, "phone.saved", request_id=request.id, new=stored)
        return "saved" if stored else "already"

    async def decline_phone(self, session: AsyncSession, user_id: int) -> bool:
        state = await self._inputs.current(session, user_id, lock=True)
        if state is None or state.kind != PHONE:
            await session.commit()
            return False
        await self._inputs.remove(session, state)
        await session.commit()
        log_event(logger, "phone.declined", request_id=state.target_id)
        return True

    # Slice 4: cancelling before acceptance, and the result
    async def cancel(
        self, session: AsyncSession, user_id: int, request_id: int, now: datetime
    ) -> Cancelled | Closed | NotFound:
        """The customer withdraws before accepting an offer: → cancelled. An open question
        is cancelled and an open offer withdrawn; the lawyer is told."""
        request = await repo.get(session, request_id, lock=True)
        if request is None or request.user_id != user_id:
            await session.commit()
            log_event(logger, "request.not_found_for_user", user_id=user_id, request_id=request_id)
            return NotFound()
        if not await self.cancel_locked(session, request, now):
            await session.commit()
            return Closed(request.id)
        await session.commit()
        await session.refresh(request)
        log_event(logger, "request.cancelled_by_customer", request_id=request.id)
        return Cancelled(request)

    async def cancel_locked(
        self, session: AsyncSession, request: ServiceRequest, now: datetime
    ) -> bool:
        """Cancel a request the caller has locked and checked is the person's own. Also used
        when the person deletes their data. False if it is past cancelling. No commit."""
        if request.status not in CANCELLABLE:
            return False
        key = f"cancel:{request.id}"
        if not await self._decide(session, request, "cancelled", key):
            return False
        await repo.close_open_questions(session, request.id, "cancelled")
        await repo.withdraw_open_quote(session, request.id, now)
        current = await self._inputs.current(session, request.user_id, lock=True)
        if current is not None and current.kind == ANSWER:
            info = await repo.question(session, current.target_id or 0)
            if info is not None and info.request_id == request.id:
                await self._inputs.remove(session, current)
        service = await repo.service_of(session, request)
        await notifications.notify_staff(
            session, service, "request_cancelled_staff", request.id, key
        )
        return True

    async def result(
        self, session: AsyncSession, user_id: int, request_id: int
    ) -> ResultView | Erased | NotFound:
        """The delivered result of the caller's own request."""
        request = await repo.get(session, request_id)
        if request is not None and request.user_id == user_id and request.erased_at is not None:
            await session.commit()
            return Erased(request.id)
        delivery = None if request is None else await repo.delivery(session, request.id)
        if (
            request is None
            or request.user_id != user_id
            or delivery is None
            or delivery.delivered_at is None
        ):
            await session.commit()
            log_event(logger, "result.not_found_for_user", user_id=user_id, request_id=request_id)
            return NotFound()
        files = await repo.delivery_files(session, delivery.id)
        note = (
            ""
            if delivery.note_enc is None
            else self._cipher.decrypt_text(delivery.note_enc, note_context(request.id))
        )
        await session.commit()
        log_event(logger, "result.viewed", request_id=request.id)
        return ResultView(request, note, files)
