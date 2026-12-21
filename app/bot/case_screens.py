"""Screens of the staff panel and of the customer's answers and offers
(docs/ux/flows.md, برش ۳, ک۱-ک۲۸ and م۱-م۱۵; برش ۴, ک۲۹-ک۴۵ and م۱۶-م۲۳).

Every value that comes from the database or from a person is HTML-escaped here. Texts that
can be long are shortened for display only, so a message stays within Telegram's limit.
"""

from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from html import escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot import backup_text
from app.bot.callbacks import (
    CancelAct,
    CancelRequest,
    GetResult,
    InputAct,
    InputButton,
    Nav,
    OfferAct,
    OfferButton,
    OpenAnswer,
    Screen,
    Staff,
    StaffAct,
    TicketAct,
    TicketButton,
    ViewRequest,
)
from app.bot.form_screens import (
    LABELS,
    MESSAGE_LIMIT,
    STATUS_LABELS,
    STOP_REASON_LABELS,
    utf16_length,
)
from app.models import LegalService, ServiceRequest, StaffMember
from app.persian import amount, fa_digits, jalali_date, jalali_datetime, tehran_today
from app.services import cases as cases_service
from app.services import heartbeat, lawyers
from app.services.cases import CaseView, Overview
from app.services.customer_cases import AnswerView, OfferView
from app.services.inputs import InputState
from app.services.notices import Content
from app.services.staff import Invite, MemberView
from app.services.support import StaffOverview
from app.texts import fa

type Rendered = tuple[str, InlineKeyboardMarkup | None]

ROLE_LABELS = {
    "OWNER": fa.ROLE_LABEL_OWNER,
    "ADMIN": fa.ROLE_LABEL_ADMIN,
    "OPERATOR": fa.ROLE_LABEL_OPERATOR,
    "CONTENT_EDITOR": fa.ROLE_LABEL_CONTENT_EDITOR,
}
INVITE_ROLES = {"a": "ADMIN", "o": "OPERATOR", "e": "CONTENT_EDITOR"}
QUEUE_LABELS = {
    "new": fa.QUEUE_NEW,
    "info": fa.QUEUE_INFO,
    "offer": fa.QUEUE_OFFER,
    "agreed": fa.QUEUE_AGREED,
    "work": fa.QUEUE_WORK,
    "closed": fa.QUEUE_CLOSED,
}
QUOTE_STATUS = {
    "sent": fa.QUOTE_STATUS_SENT,
    "accepted": fa.QUOTE_STATUS_ACCEPTED,
    "rejected": fa.QUOTE_STATUS_REJECTED,
    "expired": fa.QUOTE_STATUS_EXPIRED,
    "withdrawn": fa.QUOTE_STATUS_WITHDRAWN,
}
STOP_REASONS = STOP_REASON_LABELS
REASONS = {
    "out_of_scope": fa.REASON_OUT_OF_SCOPE,
    "deadline": fa.REASON_DEADLINE,
    "conflict": fa.REASON_CONFLICT,
    "capacity": fa.REASON_CAPACITY,
}
GATE_TEXTS = {
    lawyers.NO_PROVIDER: fa.GATE_NO_PROVIDER,
    lawyers.LICENCE: fa.GATE_LICENCE,
    lawyers.NOT_LINKED: fa.GATE_NOT_LINKED,
    lawyers.FORBIDDEN_TITLE: fa.GATE_FORBIDDEN_TITLE,
}
# Inline keyboards hold at most 100 buttons; documents get at most this many.
MAX_DOC_BUTTONS = 80


def _b(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def staff_button(text: str, act: StaffAct, id_: int = 0, val: str = "") -> InlineKeyboardButton:
    return _b(text, Staff(act=act, id=id_, val=val).pack())


_s = staff_button


def _in(text: str, input_id: int, act: InputAct, val: str = "") -> InlineKeyboardButton:
    return _b(text, InputButton(input_id=input_id, act=act, val=val).pack())


def _nav(text: str, screen: Screen) -> InlineKeyboardButton:
    return _b(text, Nav(screen=screen).pack())


def _markup(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


def _home_row() -> list[InlineKeyboardButton]:
    return [_s(fa.BTN_STAFF_HOME, StaffAct.HOME)]


def fit(
    render: Callable[[dict[str, str]], str], values: dict[str, str], order: Sequence[str]
) -> str:
    """Render, shortening the values named in `order` (first one first) with "…" until the
    text fits in one message. Shortens only what is shown, never what is stored."""
    current = dict(values)
    text = render(current)
    for key in order:
        while utf16_length(text) > MESSAGE_LIMIT and current[key]:
            overflow = utf16_length(text) - MESSAGE_LIMIT + 1
            kept = current[key].removesuffix("…")
            current[key] = kept[: max(len(kept) - overflow, 0)] + "…"
            if current[key] == "…":
                current[key] = ""
            text = render(current)
    return text


def money(value: int) -> str:
    return amount(value)


# Staff: home, queue, search
def staff_home(
    member: StaffMember,
    overview: Overview | None,
    telegram_ok_at: datetime | None,
    tickets: StaffOverview | None = None,
) -> Rendered:
    role = ROLE_LABELS[member.role]
    support_row = (
        []
        if tickets is None
        else [_s(fa.BTN_STAFF_SUPPORT.format(n=fa_digits(tickets.open)), StaffAct.SUPPORT)]
    )
    if overview is None:
        if tickets is not None and member.role == "OPERATOR":
            text = fa.STAFF_HOME_SUPPORT.format(
                role=role, open=fa_digits(tickets.open), mine=fa_digits(tickets.mine)
            )
            return text, _markup(
                support_row,
                [_s(fa.BTN_STAFF_SEARCH, StaffAct.SEARCH)],
                [_nav(fa.BTN_MAIN_MENU, Screen.HOME)],
            )
        return fa.STAFF_HOME_NO_CASES.format(role=role), _markup(
            support_row, [_nav(fa.BTN_MAIN_MENU, Screen.HOME)]
        )
    counts = overview.counts
    text = fa.STAFF_HOME.format(
        role=role,
        new=fa_digits(counts["new"]),
        info=fa_digits(counts["info"]),
        offer=fa_digits(counts["offer"]),
        agreed=fa_digits(counts["agreed"]),
        work=fa_digits(counts["work"]),
        undelivered=fa_digits(overview.undelivered),
    )
    rows = [
        [_s(fa.BTN_STAFF_QUEUE, StaffAct.QUEUE)],
        support_row,
        [_s(fa.BTN_STAFF_SEARCH, StaffAct.SEARCH)],
    ]
    if member.role == "OWNER":
        if telegram_ok_at is not None:
            text += "\n" + fa.STAFF_TELEGRAM_STATUS.format(when=jalali_datetime(telegram_ok_at))
        rows += [
            [_s(fa.BTN_STAFF_LAWYERS, StaffAct.LAWYERS)],
            [_s(fa.BTN_STAFF_TEAM, StaffAct.TEAM)],
            [_s(fa.BTN_STAFF_PRIVACY, StaffAct.PRIVACY)],
            [_s(fa.BTN_STAFF_BACKUP, StaffAct.BACKUP)],
        ]
    rows.append([_nav(fa.BTN_MAIN_MENU, Screen.HOME)])
    return text, _markup(*rows)


def queue_menu(overview: Overview) -> Rendered:
    rows = [
        [_s(label.format(n=fa_digits(overview.counts.get(name, 0))), StaffAct.QUEUE, val=name)]
        for name, label in QUEUE_LABELS.items()
    ]
    rows.append(_home_row())
    return fa.STAFF_QUEUE, _markup(*rows)


def queue_list(category: str, count: int, requests: Sequence[ServiceRequest]) -> Rendered:
    title = QUEUE_LABELS[category].format(n=fa_digits(count))
    rows = [
        [
            _s(
                fa.CASE_BUTTON.format(code=r.tracking_code, date=jalali_datetime(r.submitted_at)),
                StaffAct.CASE,
                r.id,
                "n",
            )
        ]
        for r in requests
    ]
    rows.append([_s(fa.BTN_BACK, StaffAct.QUEUE)])
    text = fa.STAFF_QUEUE_LIST if requests else fa.STAFF_QUEUE_EMPTY
    return text.format(title=title), _markup(*rows)


def search_prompt() -> Rendered:
    return fa.SEARCH_PROMPT, _markup(_home_row())


def search_not_found() -> Rendered:
    return fa.SEARCH_NOT_FOUND, _markup(_home_row())


# Staff: the case
def _erased_case(view: CaseView) -> Rendered:
    request = view.request
    parts = [
        fa.STAFF_CASE_ERASED.format(
            code=escape(request.tracking_code),
            status=STATUS_LABELS[request.status],
            service=escape(view.service.title),
            submitted=jalali_datetime(request.submitted_at),
            erased=fa.CASE_ERASED,
        )
    ]
    if view.reason_code is not None and request.status == "cancelled_by_office":
        parts.append(fa.CASE_STOP_REASON.format(reason=STOP_REASONS.get(view.reason_code, "")))
    elif view.reason_code is not None:
        parts.append(fa.CASE_REJECTED_REASON.format(reason=REASONS.get(view.reason_code, "")))
    if view.cancelled_by_customer:
        parts.append(fa.CASE_CANCELLED_BY_CUSTOMER)
    parts.append(fa.CASE_AUTO_DELETE)
    rows = []
    if view.sees_access_log:
        rows.append([_s(fa.BTN_CASE_ACCESS, StaffAct.CASE_ACCESS, request.id)])
    rows.append([_s(fa.BTN_CASE_BACK, StaffAct.QUEUE), _s(fa.BTN_STAFF_HOME, StaffAct.HOME)])
    return "\n\n".join(parts), _markup(*rows)


def case(view: CaseView) -> Rendered:
    request = view.request
    if request.erased_at is not None:
        return _erased_case(view)
    answers = view.answers
    values = {
        "description": answers.get("description", ""),
        "question": "",
        "answer": "",
        "scope": "",
        "note": "" if view.delivery is None else view.delivery.note,
    }
    if view.question is not None:
        values["question"] = view.question.question
        values["answer"] = view.question.answer or ""
    if view.quote is not None:
        values["scope"] = view.quote.scope

    def render(v: dict[str, str]) -> str:
        parts = [
            fa.STAFF_CASE.format(
                code=escape(request.tracking_code),
                status=STATUS_LABELS[request.status],
                service=escape(view.service.title),
                submitted=jalali_datetime(request.submitted_at),
                role=LABELS["role"].get(answers.get("role", ""), ""),
                contract=LABELS["contract"].get(answers.get("contract", ""), ""),
                deadline=fa.CASE_DEADLINE_NO,
                description=escape(v["description"]),
                docs=fa_digits(len(view.documents)),
            )
        ]
        if view.question is not None:
            answer = v["answer"] if view.question.answer is not None else ""
            parts.append(
                fa.CASE_INFO_SECTION.format(
                    asked=jalali_datetime(view.question.asked_at),
                    question=escape(v["question"]),
                    answer=escape(answer) if answer else fa.CASE_INFO_PENDING,
                )
            )
        if view.quote is not None:
            parts.append(
                fa.CASE_QUOTE_SECTION.format(
                    status=QUOTE_STATUS.get(view.quote.status, ""),
                    amount=money(view.quote.amount),
                    expires=jalali_datetime(view.quote.expires_at),
                    scope=escape(v["scope"]),
                )
            )
        if view.agreement is not None:
            parts.append(
                fa.CASE_AGREEMENT_SECTION.format(
                    date=jalali_date(view.agreement.signed_on),
                    payment_first=fa.YES if view.agreement.payment_first else fa.NO,
                )
            )
        if view.payment is not None:
            parts.append(
                fa.CASE_PAYMENT_SECTION.format(
                    date=jalali_datetime(view.payment.verified_at),
                    reference=escape(view.payment.reference),
                )
            )
        if view.delivery is not None and view.delivery.delivered_at is not None:
            parts.append(
                fa.CASE_DELIVERY_SECTION.format(
                    date=jalali_datetime(view.delivery.delivered_at),
                    files=fa_digits(view.delivery.files),
                    note=escape(v["note"]),
                )
            )
        if view.reason_code is not None and request.status == "cancelled_by_office":
            parts.append(fa.CASE_STOP_REASON.format(reason=STOP_REASONS.get(view.reason_code, "")))
        elif view.reason_code is not None:
            parts.append(fa.CASE_REJECTED_REASON.format(reason=REASONS.get(view.reason_code, "")))
        if view.cancelled_by_customer:
            parts.append(fa.CASE_CANCELLED_BY_CUSTOMER)
        if view.phone is not None:
            parts.append(fa.CASE_PHONE.format(phone=escape(view.phone)))
        if view.undelivered:
            parts.append(fa.CASE_UNDELIVERED.format(n=fa_digits(view.undelivered)))
        parts.append(fa.CASE_AUTO_DELETE)
        return "\n\n".join(parts)

    text = fit(render, values, ("answer", "description", "note", "question", "scope"))
    doc_buttons = [
        _s(fa.BTN_CASE_DOC.format(n=fa_digits(i)), StaffAct.DOC, doc.id)
        for i, doc in enumerate(view.documents[:MAX_DOC_BUTTONS], start=1)
    ]
    rows = [doc_buttons[i : i + 4] for i in range(0, len(doc_buttons), 4)]
    if "ask" in view.actions:
        rows.append([_s(fa.BTN_CASE_ASK, StaffAct.ASK, request.id)])
    if "quote" in view.actions:
        rows.append([_s(fa.BTN_CASE_QUOTE, StaffAct.QUOTE, request.id)])
    if "reject" in view.actions:
        rows.append([_s(fa.BTN_CASE_REJECT, StaffAct.REJECT, request.id)])
    for action, label, act in (
        ("agreement", fa.BTN_CASE_AGREEMENT, StaffAct.AGREEMENT),
        ("payment", fa.BTN_CASE_PAYMENT, StaffAct.PAYMENT),
        ("deliver", fa.BTN_CASE_DELIVER, StaffAct.DELIVER),
        ("close", fa.BTN_CASE_CLOSE, StaffAct.CLOSE),
        ("stop", fa.BTN_CASE_STOP, StaffAct.STOP),
    ):
        if action in view.actions:
            rows.append([_s(label, act, request.id)])
    if view.sees_access_log:
        rows.append([_s(fa.BTN_CASE_ACCESS, StaffAct.CASE_ACCESS, request.id)])
    rows.append([_s(fa.BTN_CASE_BACK, StaffAct.QUEUE), _s(fa.BTN_STAFF_HOME, StaffAct.HOME)])
    return text, _markup(*rows)


def document_caption(number: int, code: str) -> str:
    return fa.DOC_CAPTION.format(n=fa_digits(number), code=escape(code))


def open_case_row(request_id: int) -> list[InlineKeyboardButton]:
    return [_s(fa.BTN_OPEN_CASE, StaffAct.CASE, request_id, "e")]


# Staff: information request
def ask_prompt(state: InputState) -> Rendered:
    return fa.ASK_PROMPT, _markup([_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)])


def ask_confirm(state: InputState) -> Rendered:
    question = state.data.get("question", "")
    text = fa.ASK_CONFIRM.format(question=escape(question))
    return text, _markup(
        [_in(fa.BTN_SEND_QUESTION, state.id, InputAct.SEND)],
        [_in(fa.BTN_REWRITE, state.id, InputAct.REWRITE)],
        [_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)],
    )


# Staff: quote, steps 1-4
def quote_step(state: InputState, now: datetime) -> Rendered:
    cancel = [_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)]
    back = [_in(fa.BTN_BACK, state.id, InputAct.BACK)]
    if state.step == 1:
        return fa.QUOTE_AMOUNT_PROMPT, _markup(cancel)
    if state.step == 2:
        return fa.QUOTE_SCOPE_PROMPT, _markup(back, cancel)
    if state.step == 3:
        days = [
            _in(fa.BTN_DAYS.format(n=fa_digits(d)), state.id, InputAct.DAYS, str(d))
            for d in cases_service.VALIDITY_DAYS
        ]
        return fa.QUOTE_VALIDITY_PROMPT, _markup(days, back, cancel)
    days_chosen = int(state.data.get("days", "0") or 0)
    text = fa.QUOTE_CONFIRM.format(
        amount=money(int(state.data.get("amount", "0") or 0)),
        expires=jalali_datetime(now + timedelta(days=days_chosen)),
        scope=escape(state.data.get("scope", "")),
    )
    return text, _markup([_in(fa.BTN_SEND_QUOTE, state.id, InputAct.SEND)], back, cancel)


def amount_invalid(state: InputState) -> Rendered:
    text = fa.QUOTE_AMOUNT_INVALID.format(max=money(cases_service.MAX_AMOUNT))
    return text, _markup([_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)])


def licence_invalid(request_id: int) -> Rendered:
    return fa.QUOTE_LICENCE_INVALID, _markup(open_case_row(request_id))


# Staff: rejection
def reject_reasons(request_id: int) -> Rendered:
    rows = [
        [_s(label, StaffAct.REJECT_REASON, request_id, code)] for code, label in REASONS.items()
    ]
    rows.append([_s(fa.BTN_CANCEL, StaffAct.CASE, request_id, "e")])
    return fa.REJECT_REASONS_PROMPT, _markup(*rows)


def reject_confirm(request_id: int, reason: str) -> Rendered:
    return fa.REJECT_CONFIRM.format(reason=REASONS[reason]), _markup(
        [_s(fa.BTN_CONFIRM_REJECT, StaffAct.REJECT_YES, request_id, reason)],
        [_s(fa.BTN_BACK, StaffAct.REJECT, request_id)],
    )


def done(text: str) -> Rendered:
    return text, None


# OWNER: team and invites
def team(members: Sequence[StaffMember]) -> Rendered:
    rows = [
        [
            _s(
                fa.STAFF_MEMBER_BUTTON.format(
                    role=ROLE_LABELS[m.role],
                    id=fa_digits(m.id),
                    date=jalali_date(tehran_today(m.created_at)),
                ),
                StaffAct.MEMBER,
                m.id,
            )
        ]
        for m in members
    ]
    rows += [
        [_s(fa.BTN_INVITE_ADMIN, StaffAct.INVITE, val="a")],
        [_s(fa.BTN_INVITE_OPERATOR, StaffAct.INVITE, val="o")],
        [_s(fa.BTN_INVITE_EDITOR, StaffAct.INVITE, val="e")],
        _home_row(),
    ]
    return fa.STAFF_TEAM.format(n=fa_digits(len(members))), _markup(*rows)


def invite_link(bot_username: str, invite: Invite) -> str:
    return f"https://t.me/{bot_username}?start=inv_{invite.token}"


def invite_created(link: str, invite: Invite, back: InlineKeyboardButton) -> Rendered:
    text = fa.INVITE_CREATED.format(
        role=ROLE_LABELS[invite.role],
        expires=jalali_datetime(invite.expires_at),
        link=escape(link),
    )
    return text, _markup([back])


def member(view: MemberView) -> Rendered:
    m = view.member
    text = fa.STAFF_MEMBER.format(
        role=ROLE_LABELS[m.role],
        id=fa_digits(m.id),
        date=jalali_date(tehran_today(m.created_at)),
        provider=escape(view.provider_name) if view.provider_name else fa.STAFF_NOT_A_LAWYER,
    )
    rows = []
    if m.role != "OWNER":
        rows.append([_s(fa.BTN_DEACTIVATE, StaffAct.DEACTIVATE, m.id)])
    rows.append([_s(fa.BTN_BACK, StaffAct.TEAM)])
    return text, _markup(*rows)


def deactivate_confirm(staff_id: int) -> Rendered:
    return fa.DEACTIVATE_CONFIRM, _markup(
        [_s(fa.BTN_CONFIRM_DEACTIVATE, StaffAct.DEACTIVATE_YES, staff_id)],
        [_s(fa.BTN_BACK, StaffAct.MEMBER, staff_id)],
    )


# OWNER: lawyers and services
def licence_label(view: lawyers.ProviderView) -> str:
    state = view.licence_state
    if state == "verified" and view.licence is not None:
        return fa.LICENCE_VERIFIED.format(date=jalali_date(view.licence.valid_until))
    return {
        "pending": fa.LICENCE_PENDING,
        "revoked": fa.LICENCE_REVOKED,
        "expired": fa.LICENCE_EXPIRED,
    }.get(state, fa.LICENCE_NONE)


def lawyers_home(
    services: Sequence[LegalService], providers: Sequence[lawyers.ProviderView]
) -> Rendered:
    rows = [
        [
            _s(
                fa.SERVICE_BUTTON.format(
                    title=s.title,
                    state=fa.SERVICE_ACTIVE if s.is_active else fa.SERVICE_INACTIVE,
                ),
                StaffAct.SERVICE,
                s.id,
            )
        ]
        for s in services
    ]
    rows += [
        [
            _s(
                fa.PROVIDER_BUTTON.format(name=p.provider.display_name, licence=licence_label(p)),
                StaffAct.PROVIDER,
                p.provider.id,
            )
        ]
        for p in providers
    ]
    rows.append(_home_row())
    return fa.LAWYERS_HOME, _markup(*rows)


def provider(view: lawyers.ProviderView) -> Rendered:
    p = view.provider
    link_state = (
        fa.PROVIDER_LINKED.format(id=fa_digits(view.linked.id))
        if view.linked is not None
        else fa.PROVIDER_UNLINKED
    )
    rows: list[list[InlineKeyboardButton]] = []
    licence = view.licence
    if licence is None:
        text = fa.PROVIDER_NO_LICENCE.format(name=escape(p.display_name), link_state=link_state)
    else:
        text = fa.PROVIDER_DETAIL.format(
            name=escape(p.display_name),
            number=escape(licence.licence_number),
            issuer=escape(licence.issuing_body),
            valid_until=jalali_date(licence.valid_until),
            status=licence_label(view),
            link_state=link_state,
        )
        if licence.status == "pending":
            rows.append([_s(fa.BTN_VERIFY_LICENCE, StaffAct.VERIFY, licence.id)])
        elif licence.status == "verified":
            rows.append([_s(fa.BTN_REVOKE_LICENCE, StaffAct.REVOKE, licence.id)])
    if view.linked is None:
        rows.append([_s(fa.BTN_INVITE_LAWYER, StaffAct.INVITE_LAWYER, p.id)])
    rows.append([_s(fa.BTN_BACK, StaffAct.LAWYERS)])
    return text, _markup(*rows)


def verify_confirm(view: lawyers.ProviderView) -> Rendered:
    licence = view.licence
    if licence is None:  # the caller checked
        raise ValueError("no licence")
    text = fa.VERIFY_CONFIRM.format(
        number=escape(licence.licence_number),
        issuer=escape(licence.issuing_body),
        valid_until=jalali_date(licence.valid_until),
    )
    return text, _markup(
        [_s(fa.BTN_CONFIRM_VERIFY, StaffAct.VERIFY_YES, licence.id)],
        [_s(fa.BTN_BACK, StaffAct.PROVIDER, view.provider.id)],
    )


def revoke_confirm(view: lawyers.ProviderView) -> Rendered:
    licence = view.licence
    if licence is None:
        raise ValueError("no licence")
    return fa.REVOKE_CONFIRM, _markup(
        [_s(fa.BTN_CONFIRM_REVOKE, StaffAct.REVOKE_YES, licence.id)],
        [_s(fa.BTN_BACK, StaffAct.PROVIDER, view.provider.id)],
    )


def service(view: lawyers.ServiceView) -> Rendered:
    s = view.service
    text = fa.SERVICE_DETAIL.format(
        title=escape(s.title),
        state=fa.SERVICE_ACTIVE if s.is_active else fa.SERVICE_INACTIVE,
        provider=escape(view.provider.provider.display_name)
        if view.provider is not None
        else fa.SERVICE_NO_PROVIDER,
        licence=licence_label(view.provider) if view.provider is not None else fa.LICENCE_NONE,
    )
    if view.problems and not s.is_active:
        problems = "\n".join(GATE_TEXTS[p] for p in view.problems)
        text += "\n\n" + fa.SERVICE_GATE_PROBLEMS.format(problems=problems)
    action = (
        _s(fa.BTN_DEACTIVATE_SERVICE, StaffAct.DEACTIVATE_SERVICE, s.id)
        if s.is_active
        else _s(fa.BTN_ACTIVATE, StaffAct.ACTIVATE, s.id)
    )
    return text, _markup([action], [_s(fa.BTN_BACK, StaffAct.LAWYERS)])


# Customer: answering a question
def answer(view: AnswerView, head: str = "") -> Rendered:
    def render(v: dict[str, str]) -> str:
        parts = [head] if head else []
        parts.append(fa.ANSWER_SCREEN.format(question=escape(v["question"])))
        if v["text"]:
            parts.append(fa.ANSWER_CURRENT.format(text=escape(v["text"])))
        if view.files:
            parts.append(fa.ANSWER_FILES.format(n=fa_digits(view.files)))
        return "\n\n".join(parts)

    text = fit(render, {"question": view.question, "text": view.text}, ("text", "question"))
    rows = []
    if view.text or view.files:
        rows.append([_in(fa.BTN_SEND_ANSWER, view.input_id, InputAct.SEND)])
    rows.append([_nav(fa.BTN_MAIN_MENU, Screen.HOME)])
    return text, _markup(*rows)


def answer_sent(request: ServiceRequest) -> Rendered:
    text = fa.ANSWER_SENT.format(
        code=escape(request.tracking_code), status=STATUS_LABELS[request.status]
    )
    return text, after_customer_action()


def after_customer_action() -> InlineKeyboardMarkup:
    return _markup(
        [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS)], [_nav(fa.BTN_MAIN_MENU, Screen.HOME)]
    )


# Customer: offers
def offer_buttons(quote_id: int) -> InlineKeyboardMarkup:
    return _markup(
        [_b(fa.BTN_ACCEPT_QUOTE, OfferButton(quote_id=quote_id, act=OfferAct.ACCEPT).pack())],
        [_b(fa.BTN_DECLINE_QUOTE, OfferButton(quote_id=quote_id, act=OfferAct.DECLINE).pack())],
    )


def offer_text(code: str, amount_: int, scope: str, expires_at: datetime) -> str:
    return fit(
        lambda v: fa.QUOTE_OFFER.format(
            code=escape(code),
            amount=money(amount_),
            scope=escape(v["scope"]),
            expires=jalali_datetime(expires_at),
        ),
        {"scope": scope},
        ("scope",),
    )


def offer(view: OfferView) -> Rendered:
    text = offer_text(
        view.request.tracking_code, view.quote.amount, view.scope, view.quote.expires_at
    )
    return text, offer_buttons(view.quote.id)


def accept_confirm(quote_id: int) -> Rendered:
    return fa.QUOTE_ACCEPT_CONFIRM, _markup(
        [_b(fa.BTN_CONFIRM_ACCEPT, OfferButton(quote_id=quote_id, act=OfferAct.ACCEPT_YES).pack())],
        [_b(fa.BTN_BACK, OfferButton(quote_id=quote_id, act=OfferAct.VIEW).pack())],
    )


def decline_confirm(quote_id: int) -> Rendered:
    return fa.QUOTE_DECLINE_CONFIRM, _markup(
        [
            _b(
                fa.BTN_CONFIRM_DECLINE,
                OfferButton(quote_id=quote_id, act=OfferAct.DECLINE_YES).pack(),
            )
        ],
        [_b(fa.BTN_BACK, OfferButton(quote_id=quote_id, act=OfferAct.VIEW).pack())],
    )


def accepted(request: ServiceRequest) -> Rendered:
    text = fa.QUOTE_ACCEPTED.format(
        code=escape(request.tracking_code), next_step=fa.AGREEMENT_NEXT_STEP
    )
    return text, None


def declined(request: ServiceRequest) -> Rendered:
    return fa.QUOTE_DECLINED.format(code=escape(request.tracking_code)), after_customer_action()


# Notifications (rendered by the worker at send time)
def notice(content: Content) -> Rendered:
    code = escape(content.code)
    staff_texts = {
        "new_request": fa.NEW_REQUEST_STAFF,
        "info_answered": fa.INFO_ANSWERED_STAFF,
        "quote_accepted": fa.QUOTE_ACCEPTED_STAFF,
        "quote_declined": fa.QUOTE_DECLINED_STAFF,
        "quote_expired_staff": fa.QUOTE_EXPIRED_STAFF,
    }
    if content.template in staff_texts:
        return staff_texts[content.template].format(code=code), _markup(
            [_s(fa.BTN_OPEN_CASE, StaffAct.CASE, content.request_id, "n")]
        )
    if content.template == "staff_joined":
        text = fa.STAFF_JOINED_OWNER.format(
            role=ROLE_LABELS.get(content.role, ""), id=fa_digits(content.staff_id)
        )
        return text, _markup(_home_row())
    if content.template == "info_requested":
        text = fit(
            lambda v: fa.INFO_REQUESTED.format(code=code, question=escape(v["question"])),
            {"question": content.question},
            ("question",),
        )
        return text, _markup(
            [_b(fa.BTN_ANSWER, OpenAnswer(info_id=content.info_id).pack())],
            [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS)],
        )
    if content.template == "quote_offer":
        if content.expires_at is None:  # impossible: set for every offer
            raise ValueError("offer without expiry")
        text = offer_text(content.code, content.amount, content.scope, content.expires_at)
        return text, offer_buttons(content.quote_id)
    if content.template == "quote_expired":
        return fa.QUOTE_EXPIRED_NOTICE.format(code=code), _markup(
            [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS)]
        )
    if content.template == "request_rejected":
        text = fa.REQUEST_REJECTED.format(code=code, reason=REASONS.get(content.reason, ""))
        return text, after_customer_action()
    rendered = slice4_notice(content)
    if rendered is None:
        raise ValueError(f"unknown template {content.template}")
    return rendered


# Slice 4, staff: agreement (ک۲۹-ک۳۲)
def agreement_step(state: InputState) -> Rendered:
    cancel = [_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)]
    back = [_in(fa.BTN_BACK, state.id, InputAct.BACK)]
    if state.step <= 1:
        days = [
            _in(fa.BTN_TODAY, state.id, InputAct.DATE, "t"),
            _in(fa.BTN_YESTERDAY, state.id, InputAct.DATE, "y"),
        ]
        return fa.AGREEMENT_DATE_PROMPT, _markup(days, cancel)
    signed = jalali_date(date.fromisoformat(state.data.get("date", "")))
    if state.step == 2:
        return fa.AGREEMENT_PAYMENT_PROMPT.format(date=signed), _markup(
            [_in(fa.BTN_PAYMENT_FIRST, state.id, InputAct.PAY_FIRST, "y")],
            [_in(fa.BTN_NO_PAYMENT_FIRST, state.id, InputAct.PAY_FIRST, "n")],
            back,
            cancel,
        )
    status = "awaiting_payment" if state.data.get("pf") == "y" else "in_progress"
    text = fa.AGREEMENT_CONFIRM.format(date=signed, status=STATUS_LABELS[status])
    return text, _markup([_in(fa.BTN_CONFIRM_AGREEMENT, state.id, InputAct.SEND)], back, cancel)


def agreement_date_invalid(state: InputState) -> Rendered:
    prompt, markup = agreement_step(state)
    return fa.AGREEMENT_DATE_INVALID + "\n\n" + prompt, markup


# Slice 4, staff: payment (ک۳۳-ک۳۵)
def payment_step(state: InputState) -> Rendered:
    cancel = [_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)]
    if state.step <= 1:
        return fa.PAYMENT_REFERENCE_PROMPT, _markup(cancel)
    text = fa.PAYMENT_CONFIRM.format(reference=escape(state.data.get("reference", "")))
    return text, _markup(
        [_in(fa.BTN_CONFIRM_PAYMENT, state.id, InputAct.SEND)],
        [_in(fa.BTN_REWRITE, state.id, InputAct.REWRITE)],
        cancel,
    )


def payment_invalid(state: InputState) -> Rendered:
    prompt, markup = payment_step(state)
    return fa.PAYMENT_REFERENCE_INVALID + "\n\n" + prompt, markup


# Slice 4, staff: result (ک۳۶-ک۴۰)
def delivery(state: InputState, draft: cases_service.DeliveryDraft, head: str = "") -> Rendered:
    def render(v: dict[str, str]) -> str:
        parts = [head] if head else []
        parts.append(fa.DELIVERY_PROMPT)
        if v["note"] or draft.files:
            parts.append(
                fa.DELIVERY_CURRENT.format(note=escape(v["note"]), files=fa_digits(draft.files))
            )
        return "\n\n".join(parts)

    text = fit(render, {"note": draft.note}, ("note",))
    rows = []
    if draft.note:
        rows.append([_in(fa.BTN_REVIEW_DELIVERY, state.id, InputAct.REVIEW)])
    rows.append([_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)])
    return text, _markup(*rows)


def delivery_confirm(state: InputState, draft: cases_service.DeliveryDraft) -> Rendered:
    text = fit(
        lambda v: fa.DELIVERY_CONFIRM.format(note=escape(v["note"]), files=fa_digits(draft.files)),
        {"note": draft.note},
        ("note",),
    )
    return text, _markup(
        [_in(fa.BTN_SEND_DELIVERY, state.id, InputAct.SEND)],
        [_in(fa.BTN_BACK, state.id, InputAct.BACK)],
        [_in(fa.BTN_CANCEL, state.id, InputAct.CANCEL)],
    )


# Slice 4, staff: close and stop (ک۴۱-ک۴۵)
def close_confirm(request_id: int) -> Rendered:
    return fa.CLOSE_CONFIRM, _markup(
        [_s(fa.BTN_CONFIRM_CLOSE, StaffAct.CLOSE_YES, request_id)],
        [_s(fa.BTN_BACK, StaffAct.CASE, request_id, "e")],
    )


def stop_reasons(request_id: int) -> Rendered:
    rows = [
        [_s(label, StaffAct.STOP_REASON, request_id, code)] for code, label in STOP_REASONS.items()
    ]
    rows.append([_s(fa.BTN_CANCEL, StaffAct.CASE, request_id, "e")])
    return fa.STOP_REASONS_PROMPT, _markup(*rows)


def stop_confirm(request_id: int, reason: str) -> Rendered:
    return fa.STOP_CONFIRM.format(reason=STOP_REASONS[reason]), _markup(
        [_s(fa.BTN_CONFIRM_STOP, StaffAct.STOP_YES, request_id, reason)],
        [_s(fa.BTN_BACK, StaffAct.STOP, request_id)],
    )


# Slice 4, customer: cancel and result (م۱۶-م۲۱)
def cancel_confirm(request_id: int) -> Rendered:
    return fa.CANCEL_REQUEST_CONFIRM, _markup(
        [
            _b(
                fa.BTN_CONFIRM_CANCEL_REQUEST,
                CancelRequest(request_id=request_id, act=CancelAct.YES).pack(),
            )
        ],
        [_b(fa.BTN_BACK, ViewRequest(request_id=request_id).pack())],
    )


def request_cancelled(request: ServiceRequest) -> Rendered:
    return fa.REQUEST_CANCELLED.format(code=escape(request.tracking_code)), _markup(
        [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS), _nav(fa.BTN_MAIN_MENU, Screen.HOME)]
    )


def result_menu() -> InlineKeyboardMarkup:
    return _markup(
        [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS), _nav(fa.BTN_MAIN_MENU, Screen.HOME)]
    )


def result_again(code: str, note: str, files: int) -> str:
    return fit(
        lambda v: fa.RESULT_AGAIN.format(
            code=escape(code), note=escape(v["note"]), files=fa_digits(files)
        ),
        {"note": note},
        ("note",),
    )


def result_caption(number: int) -> str:
    return fa.RESULT_FILE_CAPTION.format(n=fa_digits(number))


def _bot_down(content: Content) -> str:
    if content.since is None or content.until is None:  # impossible: both are set
        raise ValueError("outage without times")
    text = fa.BOT_WAS_DOWN_OWNER.format(
        since=jalali_datetime(content.since), until=jalali_datetime(content.until)
    )
    if content.until - content.since >= heartbeat.UPDATES_AT_RISK_AFTER:
        text += "\n\n" + fa.BOT_UPDATES_MAYBE_LOST
    return text


def _backup_notice(content: Content) -> str:
    last = backup_text.last_good(content.since, content.size, content.records, content.files)
    if content.template == "backup_stale":
        return fa.BACKUP_STALE_NOTICE.format(hours=fa_digits(content.hours), last=last)
    if content.until is None:  # impossible: a failed run has its end time
        raise ValueError("failed backup without a time")
    return fa.BACKUP_FAILED_NOTICE.format(
        date=jalali_datetime(content.until), reason=backup_text.reason(content.reason), last=last
    )


def slice4_notice(content: Content) -> Rendered | None:
    """Notices added in slice 4; None for a template this function does not know."""
    code = escape(content.code)
    mine = [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS)]
    support = [_nav(fa.BTN_SUPPORT, Screen.SUPPORT)]
    template = content.template
    if template == "agreement_recorded":
        text = (
            fa.AGREEMENT_RECORDED_PAYMENT if content.payment_first else fa.AGREEMENT_RECORDED_START
        )
        return text.format(code=code), _markup(mine)
    if template == "payment_recorded":
        return fa.PAYMENT_RECORDED.format(code=code), _markup(mine)
    if template == "result_delivered":
        text = fit(
            lambda v: fa.RESULT_DELIVERED.format(code=code, note=escape(v["note"])),
            {"note": content.note},
            ("note",),
        )
        files = (
            [_b(fa.BTN_GET_RESULT_FILES, GetResult(request_id=content.request_id).pack())]
            if content.files
            else []
        )
        return text, _markup(files, mine)
    if template == "request_closed":
        return fa.REQUEST_CLOSED_NOTICE.format(code=code), _markup(mine)
    if template == "office_stopped":
        text = fa.OFFICE_STOPPED.format(code=code, reason=STOP_REASONS.get(content.reason, ""))
        return text, _markup(support, mine)
    if template == "request_cancelled_staff":
        return fa.REQUEST_CANCELLED_STAFF.format(code=code), _markup(
            [_s(fa.BTN_OPEN_CASE, StaffAct.CASE, content.request_id, "n")]
        )
    ticket_staff = {
        "ticket_new": fa.TICKET_NEW_STAFF,
        "ticket_customer_replied": fa.TICKET_CUSTOMER_REPLIED_STAFF,
        "ticket_referred": fa.TICKET_REFERRED_STAFF,
    }
    if template in ticket_staff:
        return ticket_staff[template].format(code=code), _markup(
            [_s(fa.BTN_OPEN_TICKET_STAFF, StaffAct.TICKET, content.ticket_id, "n")]
        )
    if template == "support_reply":
        text = fit(
            lambda v: fa.SUPPORT_REPLY_NOTICE.format(code=code, text=escape(v["text"])),
            {"text": content.text},
            ("text",),
        )
        view = TicketButton(ticket_id=content.ticket_id, act=TicketAct.VIEW).pack()
        return text, _markup([_b(fa.BTN_OPEN_TICKET, view)], support)
    if template == "support_closed":
        return fa.SUPPORT_CLOSED_NOTICE.format(code=code), _markup(support)
    if template == "licence_expiring":
        if content.day is None:  # impossible: set for every licence
            raise ValueError("licence without a date")
        text = fa.LICENCE_EXPIRING_OWNER.format(
            name=escape(content.name), date=jalali_date(content.day), days=fa_digits(content.days)
        )
        return text, _markup([_s(fa.BTN_STAFF_LAWYERS, StaffAct.LAWYERS)])
    if template == "bot_was_down":
        return _bot_down(content), _markup(_home_row())
    if template in ("backup_failed", "backup_stale"):
        return _backup_notice(content), _markup(_home_row())
    return None
