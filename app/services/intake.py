"""The request form: drafts, steps, documents and submission.

Rules live here, not in handlers. Every function that receives a draft id from a button
loads it together with the caller's user id, under a row lock, so that:
- a guessed id of someone else's draft finds nothing (AC-13);
- a double tap or a repeated update sees the state the first one left (idempotency).
"""

import asyncio
import hashlib
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.logging import log_event
from app.models import Attachment, FormDraft, LegalService, RequestStatusEvent, ServiceRequest
from app.repositories import drafts as drafts_repo
from app.repositories import legal_services as services_repo
from app.repositories import requests as requests_repo
from app.services import legal_services, uploads
from app.storage import FileStorage

logger = logging.getLogger(__name__)


class Step(IntEnum):
    ROLE = 1
    CONTRACT = 2
    DEADLINE = 3
    DESCRIPTION = 4
    DOCUMENTS = 5
    REVIEW = 6


TOTAL_STEPS = 5
# Answer key and allowed values of each choice step. Labels are in fa.py.
CHOICES: dict[Step, tuple[str, tuple[str, ...]]] = {
    Step.ROLE: ("role", ("buyer", "seller", "tenant", "landlord", "other")),
    Step.CONTRACT: ("contract", ("sale", "lease", "presale", "partnership", "other")),
    Step.DEADLINE: ("deadline", ("yes", "no")),
}
MIN_DESCRIPTION = 20
MAX_DESCRIPTION = 2000

INITIAL_STATUS = "pending_review"
TERMS_CONSENT = "intake_terms"
# Raise when INTAKE_TERMS in fa.py changes, so a new acceptance is recorded.
TERMS_VERSION = 1

TRACKING_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # no 0/O and 1/I

type Answers = dict[str, str]


def draft_context(user_id: int, service_id: int) -> str:
    return f"form_drafts.answers:{user_id}:{service_id}"


def request_context(tracking_code: str) -> str:
    return f"service_requests.answers:{tracking_code}"


def file_context(storage_key: str) -> str:
    return f"attachments.file:{storage_key}"


def name_context(storage_key: str) -> str:
    return f"attachments.original_name:{storage_key}"


def new_tracking_code() -> str:
    chars = "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(8))
    return f"{chars[:4]}-{chars[4:]}"


@dataclass(frozen=True)
class Document:
    id: int
    name: str | None  # None for a photo


@dataclass(frozen=True)
class DraftView:
    """Everything a form screen needs, decrypted."""

    draft_id: int
    step: Step
    updated_at: datetime
    service: LegalService
    answers: Answers
    documents: list[Document]

    @property
    def deadline_blocked(self) -> bool:
        return self.step == Step.DEADLINE and self.answers.get("deadline") == "yes"

    @property
    def has_content(self) -> bool:
        return bool(self.answers) or bool(self.documents)


# Outcomes the handlers turn into screens.
@dataclass(frozen=True)
class Gone:
    """The draft no longer exists (cancelled or submitted) or is not the caller's."""


@dataclass(frozen=True)
class Closed:
    """No service accepts requests right now."""


@dataclass(frozen=True)
class Intro:
    service: LegalService


@dataclass(frozen=True)
class Found:
    view: DraftView


@dataclass(frozen=True)
class Shown:
    view: DraftView


@dataclass(frozen=True)
class Stale:
    """The button belongs to another step: show the current one."""

    view: DraftView


@dataclass(frozen=True)
class Rejected:
    """Input not accepted; the reason is a code the handler maps to a text."""

    reason: str
    view: DraftView


@dataclass(frozen=True)
class Discarded:
    pass


@dataclass(frozen=True)
class Submitted:
    request: ServiceRequest
    first_time: bool


@dataclass(frozen=True)
class ServiceClosed:
    view: DraftView


def first_missing_step(answers: Answers, document_count: int) -> Step | None:
    for step, (key, _) in CHOICES.items():
        if key not in answers:
            return step
    if answers.get("deadline") != "no":
        return Step.DEADLINE
    if not answers.get("description"):
        return Step.DESCRIPTION
    if document_count == 0:
        return Step.DOCUMENTS
    return None


class Intake:
    def __init__(self, cipher: Cipher, storage: FileStorage) -> None:
        self._cipher = cipher
        self._storage = storage

    # Reading
    def _answers(self, draft: FormDraft) -> Answers:
        plain = self._cipher.decrypt(
            draft.answers_enc, draft_context(draft.user_id, draft.service_id)
        )
        loaded = json.loads(plain)
        if not isinstance(loaded, dict):
            raise TypeError("draft answers are not an object")
        return {str(k): str(v) for k, v in loaded.items()}

    def _encrypt_answers(self, draft: FormDraft, answers: Answers) -> bytes:
        plain = json.dumps(answers, ensure_ascii=False).encode("utf-8")
        return self._cipher.encrypt(plain, draft_context(draft.user_id, draft.service_id))

    async def _view(self, session: AsyncSession, draft: FormDraft) -> DraftView:
        service = await services_repo.get(session, draft.service_id)
        if service is None:  # impossible: foreign key
            raise LookupError("service of draft")
        documents = [
            Document(
                id=a.id,
                name=None
                if a.original_name_enc is None
                else self._cipher.decrypt_text(a.original_name_enc, name_context(a.storage_key)),
            )
            for a in await drafts_repo.attachments(session, draft.id)
        ]
        return DraftView(
            draft_id=draft.id,
            step=Step(draft.step),
            updated_at=draft.updated_at,
            service=service,
            answers=self._answers(draft),
            documents=documents,
        )

    @staticmethod
    async def _end(session: AsyncSession) -> None:
        """End a transaction that wrote nothing. Not a rollback: a rollback would expire
        every object the session holds, including the caller's db_user."""
        await session.commit()

    async def _locked(self, session: AsyncSession, user_id: int, draft_id: int) -> FormDraft | None:
        draft = await drafts_repo.get_owned(session, user_id, draft_id, lock=True)
        if draft is None:
            log_event(logger, "draft.not_found_for_user", user_id=user_id, draft_id=draft_id)
        return draft

    async def _save(
        self,
        session: AsyncSession,
        draft: FormDraft,
        *,
        step: Step | None = None,
        answers: Answers | None = None,
        focused: bool | None = True,
    ) -> DraftView:
        await drafts_repo.save(
            session,
            draft.id,
            step=None if step is None else int(step),
            answers_enc=None if answers is None else self._encrypt_answers(draft, answers),
            focused=focused,
        )
        await session.commit()
        refreshed = await drafts_repo.get_owned(session, draft.user_id, draft.id)
        if refreshed is None:  # impossible: the row was locked until the commit above
            raise LookupError("draft after save")
        if step is not None:
            log_event(logger, "draft.step", draft_id=draft.id, step=int(step))
        return await self._view(session, refreshed)

    # Entry
    async def entry(
        self, session: AsyncSession, user_id: int, now: datetime
    ) -> Closed | Intro | Found:
        service = await legal_services.current(session)
        if service is None or not await legal_services.is_open(session, service, now):
            return Closed()
        draft = await drafts_repo.for_service(session, user_id, service.id)
        if draft is None:
            return Intro(service)
        return Found(await self._view(session, draft))

    async def latest_draft(self, session: AsyncSession, user_id: int) -> DraftView | None:
        draft = await drafts_repo.latest(session, user_id)
        return None if draft is None else await self._view(session, draft)

    async def start(
        self, session: AsyncSession, user_id: int, service_id: int, now: datetime
    ) -> Shown | Closed:
        """Open the form: create the draft if there is none, else show where it stands."""
        service = await services_repo.get(session, service_id)
        if service is None or not await legal_services.is_open(session, service, now):
            return Closed()
        empty = self._cipher.encrypt(b"{}", draft_context(user_id, service_id))
        await drafts_repo.create_if_missing(session, user_id, service_id, empty)
        await session.commit()
        draft = await drafts_repo.for_service(session, user_id, service_id)
        locked = None if draft is None else await self._locked(session, user_id, draft.id)
        if locked is None:  # deleted in between by a cancel from another device
            await self._end(session)
            return Closed()
        log_event(logger, "draft.opened", draft_id=locked.id, step=locked.step)
        return Shown(await self._save(session, locked))

    async def show(self, session: AsyncSession, user_id: int, draft_id: int) -> Shown | Gone:
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        return Shown(await self._save(session, draft))

    async def resume(
        self, session: AsyncSession, user_id: int, draft_id: int, now: datetime
    ) -> Shown | Closed | Gone:
        """Reopen a draft to keep answering. Not while its service is closed, so nobody adds
        documents that could not be submitted; the draft itself is kept."""
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        service = await services_repo.get(session, draft.service_id)
        if service is None or not await legal_services.is_open(session, service, now):
            await self._save(session, draft, focused=False)
            return Closed()
        return Shown(await self._save(session, draft))

    async def focused(self, session: AsyncSession, user_id: int) -> DraftView | None:
        draft = await drafts_repo.focused(session, user_id)
        return None if draft is None else await self._view(session, draft)

    async def unfocus(self, session: AsyncSession, user_id: int) -> bool:
        """Stop treating input as answers. True if a form was open."""
        was_open = await drafts_repo.unfocus_all(session, user_id)
        await session.commit()
        return was_open

    async def leave(self, session: AsyncSession, user_id: int, draft_id: int) -> None:
        """Main menu from inside the form: keep the draft, stop treating input as answers."""
        await drafts_repo.unfocus_all(session, user_id)
        await session.commit()
        log_event(logger, "draft.left", user_id=user_id, draft_id=draft_id)

    # Steps
    async def choose(
        self, session: AsyncSession, user_id: int, draft_id: int, step: int, value: str
    ) -> Shown | Stale | Gone:
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        choice = next((c for s, c in CHOICES.items() if s == step), None)
        if draft.step != step or choice is None or value not in choice[1]:
            return Stale(await self._save(session, draft))
        key, _ = choice
        answers = self._answers(draft)
        answers[key] = value
        target = Step(step) if key == "deadline" and value == "yes" else Step(step + 1)
        if key == "deadline" and value == "yes":
            log_event(logger, "draft.deadline_declared", draft_id=draft.id)
        return Shown(await self._save(session, draft, step=target, answers=answers))

    async def back(
        self, session: AsyncSession, user_id: int, draft_id: int, step: int
    ) -> Shown | Stale | Gone | Intro:
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        if draft.step != step:
            return Stale(await self._save(session, draft))
        if step == Step.ROLE:
            view = await self._save(session, draft, focused=False)
            return Intro(view.service)
        return Shown(await self._save(session, draft, step=Step(step - 1)))

    async def advance(
        self, session: AsyncSession, user_id: int, draft_id: int, step: int
    ) -> Shown | Stale | Rejected | Gone:
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        answers = self._answers(draft)
        if draft.step != step:
            return Stale(await self._save(session, draft))
        if step == Step.DESCRIPTION and answers.get("description"):
            return Shown(await self._save(session, draft, step=Step.DOCUMENTS))
        if step == Step.DOCUMENTS:
            if await drafts_repo.count_attachments(session, draft.id) == 0:
                return Rejected("documents_required", await self._save(session, draft))
            return Shown(await self._save(session, draft, step=Step.REVIEW))
        return Stale(await self._save(session, draft))

    async def describe(
        self, session: AsyncSession, user_id: int, draft_id: int, text: str
    ) -> Shown | Rejected | Gone:
        """Save the description typed at step 4. The text is encrypted and never logged."""
        draft = await self._locked(session, user_id, draft_id)
        if draft is None or draft.step != Step.DESCRIPTION or not draft.is_focused:
            await self._end(session)
            return Gone()
        text = text.strip()
        if len(text) < MIN_DESCRIPTION:
            return Rejected("too_short", await self._save(session, draft))
        if len(text) > MAX_DESCRIPTION:
            return Rejected("too_long", await self._save(session, draft))
        answers = self._answers(draft)
        answers["description"] = text
        return Shown(await self._save(session, draft, step=Step.DOCUMENTS, answers=answers))

    # Documents
    async def can_accept_document(
        self, session: AsyncSession, draft: DraftView, file_unique_id: str
    ) -> str | None:
        """Cheap check before downloading. The decisive check is repeated under the lock."""
        if len(draft.documents) >= uploads.MAX_DOCUMENTS:
            return "limit"
        duplicate = await drafts_repo.has_attachment(session, draft.draft_id, file_unique_id)
        # End the read transaction so no pooled connection is held during the download.
        await session.commit()
        return "duplicate" if duplicate else None

    async def add_document(
        self,
        session: AsyncSession,
        user_id: int,
        draft_id: int,
        *,
        data: bytes,
        claimed_type: str | None,
        original_name: str | None,
        file_unique_id: str,
    ) -> Shown | Rejected | Gone:
        """Validate, encrypt and store a document, then attach it to the draft.

        The plain bytes are only in memory. The file is written before the database row so
        that the row never points to a missing file; if the row is not added, the file is
        removed again.
        """
        content_type = uploads.type_from_content(data)
        if len(data) > uploads.MAX_DOCUMENT_BYTES:
            reason = "too_big"
        elif content_type is None or (claimed_type is not None and claimed_type != content_type):
            reason = "bad_type"
        else:
            reason = ""
        if reason or content_type is None:
            log_event(logger, "attachment.rejected", draft_id=draft_id, reason=reason)
            draft = await self._locked(session, user_id, draft_id)
            if draft is None:
                await self._end(session)
                return Gone()
            return Rejected(reason, await self._save(session, draft))

        key = self._storage.new_key()
        blob = self._cipher.encrypt(data, file_context(key))
        await asyncio.to_thread(self._storage.write, key, blob)
        attachment = Attachment(
            owner_user_id=user_id,
            uploaded_by="customer",
            storage_key=key,
            original_name_enc=None
            if original_name is None
            else self._cipher.encrypt_text(original_name, name_context(key)),
            mime_type=content_type,
            size_bytes=len(data),
            sha256_ciphertext=hashlib.sha256(blob).hexdigest(),
            telegram_file_unique_id=file_unique_id,
        )
        try:
            outcome = await self._attach(session, user_id, draft_id, attachment)
        except BaseException:
            # Nothing was committed: the row and its file go together.
            await session.rollback()
            await self._delete_file(key)
            raise
        if isinstance(outcome, int):
            # The row is committed from here on, so the file must stay whatever happens next.
            log_event(
                logger,
                "attachment.accepted",
                draft_id=draft_id,
                attachment_id=outcome,
                size=attachment.size_bytes,
            )
            return await self.show(session, user_id, draft_id)
        await self._delete_file(key)
        if isinstance(outcome, Gone):
            return outcome
        reason, draft = outcome
        return Rejected(reason, await self._save(session, draft))

    async def _attach(
        self, session: AsyncSession, user_id: int, draft_id: int, attachment: Attachment
    ) -> int | tuple[str, FormDraft] | Gone:
        """Add the row under the draft lock and commit. Returns the new id, or why not.

        A draft that is no longer open on the documents step (the person left the form while
        the file was downloading) takes nothing.
        """
        draft = await self._locked(session, user_id, draft_id)
        if draft is None or draft.step != Step.DOCUMENTS or not draft.is_focused:
            await self._end(session)
            return Gone()
        if await drafts_repo.count_attachments(session, draft.id) >= uploads.MAX_DOCUMENTS:
            return ("limit", draft)
        attachment.draft_id = draft.id
        attachment_id = await drafts_repo.add_attachment(session, attachment)
        if attachment_id is None:
            return ("duplicate", draft)
        await drafts_repo.save(session, draft.id, step=None, answers_enc=None, focused=True)
        await session.commit()
        return attachment_id

    async def _delete_file(self, key: str) -> None:
        """Remove an encrypted file. A failure leaves an orphan file (encrypted, without a
        row), which is logged and does not undo what was already committed."""
        try:
            await asyncio.to_thread(self._storage.delete, key)
        except OSError:
            log_event(logger, "attachment.file_delete_failed", level=logging.ERROR)

    async def remove_document(
        self, session: AsyncSession, user_id: int, draft_id: int, step: int, attachment_id: int
    ) -> Shown | Stale | Gone:
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        if draft.step != step or step != Step.DOCUMENTS:
            return Stale(await self._save(session, draft))
        key = await drafts_repo.delete_owned_attachment(session, user_id, draft.id, attachment_id)
        if key is None:
            log_event(
                logger,
                "attachment.not_found_for_user",
                user_id=user_id,
                attachment_id=attachment_id,
            )
            return Stale(await self._save(session, draft))
        view = await self._save(session, draft)
        await self._delete_file(key)
        log_event(logger, "attachment.removed", draft_id=draft.id, attachment_id=attachment_id)
        return Shown(view)

    # Ending a draft
    async def discard(self, session: AsyncSession, user_id: int, draft_id: int) -> Discarded | Gone:
        """Delete the draft, its documents' rows and their encrypted files."""
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            return Gone()
        keys = await drafts_repo.delete_attachments(session, draft.id)
        await drafts_repo.delete_draft(session, draft.id)
        await session.commit()
        for key in keys:
            await self._delete_file(key)
        log_event(logger, "draft.discarded", draft_id=draft_id, documents=len(keys))
        return Discarded()

    async def restart(
        self, session: AsyncSession, user_id: int, draft_id: int, now: datetime
    ) -> Shown | Closed | Gone:
        draft = await drafts_repo.get_owned(session, user_id, draft_id)
        if draft is None:
            return Gone()
        service_id = draft.service_id
        if isinstance(await self.discard(session, user_id, draft_id), Gone):
            return Gone()
        return await self.start(session, user_id, service_id, now)

    async def submit(
        self, session: AsyncSession, user_id: int, draft_id: int, step: int, now: datetime
    ) -> Submitted | Stale | Rejected | ServiceClosed | Gone:
        """Turn the draft into a request with a tracking code, in one transaction.

        The draft row lock serialises concurrent taps. The event's idempotency key
        (submit:<draft_id>) lets a later tap find the request the first one created.
        """
        key = f"submit:{draft_id}"
        draft = await self._locked(session, user_id, draft_id)
        if draft is None:
            await self._end(session)
            existing = await requests_repo.owned_by_event_key(session, user_id, key)
            return Gone() if existing is None else Submitted(existing, first_time=False)
        if draft.step != step or step != Step.REVIEW:
            return Stale(await self._save(session, draft))
        view = await self._view(session, draft)
        if not await legal_services.is_open(session, view.service, now):
            log_event(logger, "request.service_closed", draft_id=draft.id)
            return ServiceClosed(await self._save(session, draft))
        missing = first_missing_step(view.answers, len(view.documents))
        if missing is not None:
            return Rejected("incomplete", await self._save(session, draft, step=missing))

        code = new_tracking_code()
        while await requests_repo.tracking_code_exists(session, code):
            code = new_tracking_code()
        answers = json.dumps(
            view.answers | {"service_code": view.service.code}, ensure_ascii=False
        ).encode("utf-8")
        request = await requests_repo.add(
            session,
            ServiceRequest(
                tracking_code=code,
                user_id=user_id,
                service_id=view.service.id,
                status=INITIAL_STATUS,
                form_version=view.service.form_version,
                answers_enc=self._cipher.encrypt(answers, request_context(code)),
                deadline_declared=False,
            ),
        )
        moved = await drafts_repo.move_attachments_to_request(session, draft.id, request.id)
        await requests_repo.add_event(
            session,
            RequestStatusEvent(
                request_id=request.id,
                from_status=None,
                to_status=INITIAL_STATUS,
                actor_type="customer",
                idempotency_key=key,
            ),
        )
        await requests_repo.record_consent(session, user_id, TERMS_CONSENT, TERMS_VERSION)
        await drafts_repo.delete_draft(session, draft.id)
        await session.commit()
        await session.refresh(request)
        log_event(
            logger,
            "request.submitted",
            request_id=request.id,
            service_id=view.service.id,
            documents=moved,
        )
        return Submitted(request, first_time=True)
