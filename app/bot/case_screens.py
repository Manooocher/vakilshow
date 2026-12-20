"""Screens of the staff panel and of the customer's answers and offers
(docs/ux/flows.md, برش ۳, ک۱-ک۲۸ and م۱-م۱۵).

Every value that comes from the database or from a person is HTML-escaped here. Texts that
can be long are shortened for display only, so a message stays within Telegram's limit.
"""

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from html import escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callbacks import (
    InputAct,
    InputButton,
    Nav,
    OfferAct,
    OfferButton,
    OpenAnswer,
    Screen,
    Staff,
    StaffAct,
)
from app.bot.form_screens import LABELS, MESSAGE_LIMIT, STATUS_LABELS, utf16_length
from app.models import LegalService, ServiceRequest, StaffMember
from app.persian import amount, fa_digits, jalali_date, jalali_datetime, tehran_today
from app.services import cases as cases_service
from app.services import lawyers
from app.services.cases import CaseView, Overview
from app.services.customer_cases import AnswerView, OfferView
from app.services.inputs import InputState
from app.services.notices import Content
from app.services.staff import Invite, MemberView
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
    "closed": fa.QUEUE_CLOSED,
}
QUOTE_STATUS = {
    "sent": fa.QUOTE_STATUS_SENT,
    "accepted": fa.QUOTE_STATUS_ACCEPTED,
    "rejected": fa.QUOTE_STATUS_REJECTED,
    "expired": fa.QUOTE_STATUS_EXPIRED,
}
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
    member: StaffMember, overview: Overview | None, telegram_ok_at: datetime | None
) -> Rendered:
    role = ROLE_LABELS[member.role]
    if overview is None:
        return fa.STAFF_HOME_NO_CASES.format(role=role), _markup(
            [_nav(fa.BTN_MAIN_MENU, Screen.HOME)]
        )
    counts = overview.counts
    text = fa.STAFF_HOME.format(
        role=role,
        new=fa_digits(counts["new"]),
        info=fa_digits(counts["info"]),
        offer=fa_digits(counts["offer"]),
        agreed=fa_digits(counts["agreed"]),
        undelivered=fa_digits(overview.undelivered),
    )
    rows = [[_s(fa.BTN_STAFF_QUEUE, StaffAct.QUEUE)], [_s(fa.BTN_STAFF_SEARCH, StaffAct.SEARCH)]]
    if member.role == "OWNER":
        if telegram_ok_at is not None:
            text += "\n" + fa.STAFF_TELEGRAM_STATUS.format(when=jalali_datetime(telegram_ok_at))
        rows += [
            [_s(fa.BTN_STAFF_LAWYERS, StaffAct.LAWYERS)],
            [_s(fa.BTN_STAFF_TEAM, StaffAct.TEAM)],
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
def case(view: CaseView) -> Rendered:
    request = view.request
    answers = view.answers
    values = {
        "description": answers.get("description", ""),
        "question": "",
        "answer": "",
        "scope": "",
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
        if view.reason_code is not None:
            parts.append(fa.CASE_REJECTED_REASON.format(reason=REASONS.get(view.reason_code, "")))
        if view.phone is not None:
            parts.append(fa.CASE_PHONE.format(phone=escape(view.phone)))
        if view.undelivered:
            parts.append(fa.CASE_UNDELIVERED.format(n=fa_digits(view.undelivered)))
        parts.append(fa.CASE_AUTO_DELETE)
        return "\n\n".join(parts)

    text = fit(render, values, ("answer", "description", "question", "scope"))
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
    raise ValueError(f"unknown template {content.template}")
