"""Screens of the request form and of «درخواست‌های من» (docs/ux/flows.md, D1-D21).

Every value that comes from the database or from the person is HTML-escaped here.
"""

from collections.abc import Sequence
from html import escape

from aiogram.types import InlineKeyboardMarkup

from app.bot import keyboards as kb
from app.bot.callbacks import FormAction, Screen
from app.models import LegalService, ServiceRequest
from app.persian import fa_digits, jalali_datetime
from app.services import uploads
from app.services.intake import CHOICES, MAX_DESCRIPTION, MIN_DESCRIPTION, DraftView, Step
from app.services.my_requests import RequestDetail
from app.texts import fa

# Form screens always carry buttons.
type Rendered = tuple[str, InlineKeyboardMarkup]

LABELS: dict[str, dict[str, str]] = {
    "role": {
        "buyer": fa.ROLE_BUYER,
        "seller": fa.ROLE_SELLER,
        "tenant": fa.ROLE_TENANT,
        "landlord": fa.ROLE_LANDLORD,
        "other": fa.ROLE_OTHER,
    },
    "contract": {
        "sale": fa.CONTRACT_SALE,
        "lease": fa.CONTRACT_LEASE,
        "presale": fa.CONTRACT_PRESALE,
        "partnership": fa.CONTRACT_PARTNERSHIP,
        "other": fa.CONTRACT_OTHER,
    },
    "deadline": {"yes": fa.DEADLINE_YES, "no": fa.DEADLINE_NO},
}
STEP_TEXTS = {
    Step.ROLE: fa.STEP_ROLE,
    Step.CONTRACT: fa.STEP_CONTRACT,
    Step.DEADLINE: fa.STEP_DEADLINE,
}
STOP_REASON_LABELS = {
    "no_agreement": fa.STOP_REASON_NO_AGREEMENT,
    "no_payment": fa.STOP_REASON_NO_PAYMENT,
    "customer_withdrew": fa.STOP_REASON_CUSTOMER_WITHDREW,
    "office_unable": fa.STOP_REASON_OFFICE_UNABLE,
}
STATUS_LABELS = {
    "pending_review": fa.STATUS_PENDING_REVIEW,
    "needs_information": fa.STATUS_NEEDS_INFORMATION,
    "awaiting_customer_acceptance": fa.STATUS_AWAITING_CUSTOMER_ACCEPTANCE,
    "awaiting_agreement": fa.STATUS_AWAITING_AGREEMENT,
    "awaiting_payment": fa.STATUS_AWAITING_PAYMENT,
    "in_progress": fa.STATUS_IN_PROGRESS,
    "delivered": fa.STATUS_DELIVERED,
    "closed": fa.STATUS_CLOSED,
    "rejected": fa.STATUS_REJECTED,
    "cancelled": fa.STATUS_CANCELLED,
    "quote_rejected": fa.STATUS_QUOTE_REJECTED,
    "quote_expired": fa.STATUS_QUOTE_EXPIRED,
    "cancelled_by_office": fa.STATUS_CANCELLED_BY_OFFICE,
}


def contact() -> str:
    return fa.OFFICE_CONTACT


def closed() -> Rendered:
    return fa.REQUEST_CLOSED.format(contact=contact()), kb.back_to(Screen.HOME)


def intro(service: LegalService) -> Rendered:
    text = fa.SERVICE_INTRO.format(
        title=escape(service.title),
        description=escape(service.description),
        out_of_scope=escape(service.out_of_scope),
        required_documents=escape(service.required_documents),
    )
    return text, kb.intro(service.id)


def step_name(step: Step) -> str:
    if step == Step.REVIEW:
        return fa.STEP_REVIEW_NAME
    return fa.STEP_OF.format(n=fa_digits(int(step)))


def draft_found(view: DraftView) -> Rendered:
    text = fa.DRAFT_FOUND.format(
        updated=jalali_datetime(view.updated_at), step=step_name(view.step)
    )
    return text, kb.draft_found(view.draft_id, view.step)


def step(view: DraftView) -> Rendered:
    """The screen of the step the draft is at."""
    if view.step in STEP_TEXTS:
        return _choice_step(view)
    if view.step == Step.DESCRIPTION:
        return _description_step(view)
    if view.step == Step.DOCUMENTS:
        return documents(view)
    return review(view)


def _choice_step(view: DraftView) -> Rendered:
    key, codes = CHOICES[view.step]
    text = STEP_TEXTS[view.step]
    chosen = view.answers.get(key)
    if chosen in LABELS[key]:
        text += "\n\n" + fa.CURRENT_CHOICE.format(choice=LABELS[key][chosen])
    options = [(code, LABELS[key][code]) for code in codes]
    return text, kb.form_step(view.draft_id, view.step, options=options)


def deadline_blocked(view: DraftView) -> Rendered:
    text = fa.DEADLINE_BLOCKED.format(contact=contact())
    return text, kb.form_step(view.draft_id, view.step, back_action=FormAction.SHOW)


def _description_step(view: DraftView) -> Rendered:
    text = fa.STEP_DESCRIPTION
    current = view.answers.get("description")
    extra = []
    if current:
        text += "\n\n" + fa.CURRENT_DESCRIPTION.format(text=escape(current))
        extra.append(kb.continue_row(view.draft_id, view.step))
    return text, kb.form_step(view.draft_id, view.step, extra=extra)


def description_keyboard(view: DraftView) -> InlineKeyboardMarkup:
    return _description_step(view)[1]


def description_error(reason: str) -> str:
    if reason == "too_short":
        return fa.DESCRIPTION_TOO_SHORT.format(min=fa_digits(MIN_DESCRIPTION))
    return fa.DESCRIPTION_TOO_LONG.format(max=fa_digits(MAX_DESCRIPTION))


def documents(view: DraftView) -> Rendered:
    text = fa.STEP_DOCUMENTS.format(
        max_mb=fa_digits(uploads.MAX_DOCUMENT_BYTES // (1024 * 1024)),
        max_files=fa_digits(uploads.MAX_DOCUMENTS),
    )
    extra = []
    if not view.documents:
        text += "\n\n" + fa.DOCS_NONE
    else:
        lines = [
            fa.DOC_LINE.format(
                n=fa_digits(n), name=fa.DOC_PHOTO if d.name is None else escape(d.name)
            )
            for n, d in enumerate(view.documents, start=1)
        ]
        text += "\n\n" + fa.DOCS_HEADER + "\n" + "\n".join(lines)
        text += "\n\n" + fa.DOCS_CONTINUE_HINT
        extra = kb.remove_rows(view.draft_id, view.step, [d.id for d in view.documents])
        extra.append(kb.continue_row(view.draft_id, view.step))
    return text, kb.form_step(view.draft_id, view.step, extra=extra)


def document_error(reason: str) -> str:
    texts = {
        "too_big": fa.DOC_TOO_BIG,
        "bad_type": fa.DOC_BAD_TYPE,
        "active_pdf": fa.DOC_ACTIVE_PDF,
        "limit": fa.DOC_LIMIT,
        "duplicate": fa.DOC_DUPLICATE,
        "download_failed": fa.DOC_DOWNLOAD_FAILED,
    }
    return texts[reason].format(
        max_mb=fa_digits(uploads.MAX_DOCUMENT_BYTES // (1024 * 1024)),
        max_files=fa_digits(uploads.MAX_DOCUMENTS),
    )


MESSAGE_LIMIT = 4096  # Telegram counts UTF-16 code units


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def review(view: DraftView) -> Rendered:
    """The review screen. If the description makes the message longer than Telegram allows
    (long terms, or emoji, which count twice), the shown copy is shortened; the stored
    description is not."""

    def render(description: str) -> str:
        return fa.REVIEW.format(
            service=escape(view.service.title),
            role=LABELS["role"].get(view.answers.get("role", ""), ""),
            contract=LABELS["contract"].get(view.answers.get("contract", ""), ""),
            docs=fa_digits(len(view.documents)),
            description=escape(description),
            terms=fa.INTAKE_TERMS,
        )

    description = view.answers.get("description", "")
    text = render(description)
    while utf16_length(text) > MESSAGE_LIMIT and description:
        overflow = utf16_length(text) - MESSAGE_LIMIT + 1
        description = description[: max(len(description) - overflow, 0)]
        text = render(description + "…")
    extra = [kb.submit_row(view.draft_id, view.step)]
    return text, kb.form_step(view.draft_id, view.step, extra=extra)


def discard_confirm(view: DraftView, *, restart: bool) -> Rendered:
    return fa.DISCARD_CONFIRM, kb.discard_confirm(view.draft_id, view.step, restart=restart)


def discarded() -> Rendered:
    return fa.DRAFT_DISCARDED, kb.main_menu()


def menu_draft_kept() -> Rendered:
    return fa.MAIN_MENU_DRAFT_KEPT, kb.main_menu()


def service_closed_on_submit(view: DraftView) -> Rendered:
    text = fa.SERVICE_CLOSED_ON_SUBMIT.format(contact=contact())
    return text, kb.service_closed_on_submit(view.draft_id, view.step)


def submitted(request: ServiceRequest) -> Rendered:
    text = fa.REQUEST_SUBMITTED.format(
        code=escape(request.tracking_code),
        status=STATUS_LABELS[request.status],
        submitted=jalali_datetime(request.submitted_at),
    )
    return text, kb.after_submit()


def my_requests(requests: Sequence[ServiceRequest], draft: DraftView | None) -> Rendered:
    text = fa.MY_REQUESTS if requests else fa.MY_REQUESTS_EMPTY
    buttons = [
        (
            r.id,
            fa.MY_REQUEST_BUTTON.format(status=STATUS_LABELS[r.status], code=r.tracking_code),
        )
        for r in requests
    ]
    entry = None if draft is None else (draft.draft_id, int(draft.step))
    return text, kb.my_requests(buttons, entry)


def request_detail(detail: RequestDetail) -> Rendered:
    text = fa.REQUEST_DETAIL.format(
        service=escape(detail.service.title),
        code=escape(detail.request.tracking_code),
        status=STATUS_LABELS[detail.request.status],
        submitted=jalali_datetime(detail.request.submitted_at),
        docs=fa_digits(detail.documents),
    )
    if detail.request.erased_at is not None:
        text += "\n\n" + fa.DETAIL_ERASED
    elif detail.stop_reason is not None:
        text += "\n\n" + fa.DETAIL_STOP_REASON.format(
            reason=STOP_REASON_LABELS.get(detail.stop_reason, "")
        )
    return text, kb.request_detail(
        detail.open_question,
        detail.open_quote,
        request_id=detail.request.id,
        can_cancel=detail.can_cancel,
        has_result=detail.has_result,
    )
