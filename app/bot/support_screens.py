"""Support screens for customers (ش۱-ش۱۴) and staff (ت۱-ت۱۲) (docs/ux/flows.md, برش ۴).

Message text comes from people: it is HTML-escaped and shortened for display only.
"""

from collections.abc import Sequence
from html import escape

from aiogram.types import InlineKeyboardButton

from app.bot.callbacks import (
    InputAct,
    InputButton,
    Nav,
    Screen,
    StaffAct,
    TicketAct,
    TicketButton,
)
from app.bot.case_screens import ROLE_LABELS, Rendered, _b, _home_row, _markup, _s, fit
from app.bot.form_screens import STATUS_LABELS
from app.models import ServiceRequest, StaffMember, SupportTicket
from app.persian import fa_digits, jalali_datetime
from app.services.support import Draft, MessageView, StaffOverview, TicketView
from app.texts import fa

CATEGORY_LABELS = {
    "request": fa.CATEGORY_REQUEST,
    "bot": fa.CATEGORY_BOT,
    "privacy": fa.CATEGORY_PRIVACY,
    "other": fa.CATEGORY_OTHER,
}
TICKET_STATUS = {
    "open": fa.TICKET_STATUS_OPEN,
    "answered": fa.TICKET_STATUS_ANSWERED,
    "closed": fa.TICKET_STATUS_CLOSED,
}
# val of a ticket draft's send button: a repeated press (input already gone) leads to the
# support home, not to «درخواست‌های من».
SENT_MARK = "t"
QUEUE_LABELS = {
    "open": fa.SUPPORT_QUEUE_OPEN,
    "answered": fa.SUPPORT_QUEUE_ANSWERED,
    "mine": fa.SUPPORT_QUEUE_MINE,
    "closed": fa.SUPPORT_QUEUE_CLOSED,
}


def _in(text: str, input_id: int, act: InputAct, val: str = "") -> InlineKeyboardButton:
    return _b(text, InputButton(input_id=input_id, act=act, val=val).pack())


def _nav(text: str, screen: Screen) -> InlineKeyboardButton:
    return _b(text, Nav(screen=screen).pack())


def _ticket(text: str, ticket_id: int, act: TicketAct) -> InlineKeyboardButton:
    return _b(text, TicketButton(ticket_id=ticket_id, act=act).pack())


def _support_and_menu() -> list[InlineKeyboardButton]:
    return [_nav(fa.BTN_SUPPORT, Screen.SUPPORT), _nav(fa.BTN_MAIN_MENU, Screen.HOME)]


def _messages(messages: Sequence[MessageView], values: dict[str, str], *, staff: bool) -> list[str]:
    parts = []
    for i, message in enumerate(messages):
        when = jalali_datetime(message.created_at)
        text = escape(values[f"m{i}"])
        if not message.from_staff:
            template = fa.TICKET_MESSAGE_CUSTOMER if staff else fa.TICKET_MESSAGE_YOU
            parts.append(template.format(date=when, text=text))
        elif staff:
            role = ROLE_LABELS.get(message.role, "")
            parts.append(fa.TICKET_MESSAGE_STAFF.format(role=role, date=when, text=text))
        else:
            parts.append(fa.TICKET_MESSAGE_SUPPORT.format(date=when, text=text))
    return parts


def _message_values(messages: Sequence[MessageView]) -> tuple[dict[str, str], list[str]]:
    values = {f"m{i}": m.text for i, m in enumerate(messages)}
    return values, list(values)  # the oldest is shortened first


# Customer
def home(tickets: Sequence[SupportTicket]) -> Rendered:
    text = fa.SUPPORT_HOME
    rows = []
    if tickets:
        text += "\n\n" + fa.SUPPORT_HOME_TICKETS
        rows = [
            [
                _ticket(
                    fa.SUPPORT_TICKET_BUTTON.format(
                        code=t.ticket_code, status=TICKET_STATUS.get(t.status, "")
                    ),
                    t.id,
                    TicketAct.VIEW,
                )
            ]
            for t in tickets
        ]
    rows.append([_nav(fa.BTN_NEW_TICKET, Screen.NEW_TICKET)])
    rows.append([_nav(fa.BTN_MAIN_MENU, Screen.HOME)])
    return text, _markup(*rows)


def too_many() -> Rendered:
    return fa.SUPPORT_TOO_MANY_OPEN, _markup(_support_and_menu())


def categories(input_id: int) -> Rendered:
    rows = [
        [_in(label, input_id, InputAct.CATEGORY, code)] for code, label in CATEGORY_LABELS.items()
    ]
    rows.append([_nav(fa.BTN_BACK, Screen.SUPPORT)])
    return fa.SUPPORT_CATEGORY_PROMPT, _markup(*rows)


def pick_request(input_id: int, requests: Sequence[ServiceRequest]) -> Rendered:
    rows = [
        [
            _in(
                fa.SUPPORT_REQUEST_BUTTON.format(
                    code=r.tracking_code, status=STATUS_LABELS[r.status]
                ),
                input_id,
                InputAct.REQUEST,
                str(r.id),
            )
        ]
        for r in requests
    ]
    rows.append([_in(fa.BTN_BACK, input_id, InputAct.BACK)])
    return fa.SUPPORT_PICK_REQUEST, _markup(*rows)


def draft(view: Draft, head: str = "") -> Rendered:
    """The message step of a new ticket (ش۴) or of a reply (ش۱۰)."""
    reply = view.kind != "ticket"

    def render(v: dict[str, str]) -> str:
        parts = [head] if head else []
        if reply:
            parts.append(fa.SUPPORT_REPLY_PROMPT)
        else:
            parts.append(fa.SUPPORT_MESSAGE_PROMPT.format(category=CATEGORY_LABELS[view.category]))
        if v["text"] or view.files:
            parts.append(
                fa.SUPPORT_DRAFT_CURRENT.format(text=escape(v["text"]), files=fa_digits(view.files))
            )
        return "\n\n".join(parts)

    text = fit(render, {"text": view.text}, ("text",))
    rows = []
    if reply:
        if view.text:
            rows.append([_in(fa.BTN_SEND_TICKET, view.input_id, InputAct.SEND, SENT_MARK)])
        rows.append([_in(fa.BTN_CANCEL, view.input_id, InputAct.CANCEL)])
    else:
        if view.text:
            rows.append([_in(fa.BTN_CONTINUE, view.input_id, InputAct.REVIEW)])
        rows.append([_in(fa.BTN_BACK, view.input_id, InputAct.BACK)])
        rows.append([_in(fa.BTN_CANCEL, view.input_id, InputAct.CANCEL)])
    return text, _markup(*rows)


def review(view: Draft) -> Rendered:
    text = fit(
        lambda v: fa.SUPPORT_REVIEW.format(
            category=CATEGORY_LABELS[view.category],
            request=request_line(view.request_code),
            files=fa_digits(view.files),
            text=escape(v["text"]),
        ),
        {"text": view.text},
        ("text",),
    )
    return text, _markup(
        [_in(fa.BTN_SEND_TICKET, view.input_id, InputAct.SEND, SENT_MARK)],
        [_in(fa.BTN_BACK, view.input_id, InputAct.BACK)],
        [_in(fa.BTN_CANCEL, view.input_id, InputAct.CANCEL)],
    )


def request_line(code: str | None) -> str:
    """The ticket's request, its code alone on a line so one tap copies it."""
    if code is None:
        return fa.TICKET_NO_REQUEST_LINE
    return fa.TICKET_REQUEST_LINE.format(code=escape(code))


def sent(ticket: SupportTicket, *, reply: bool) -> Rendered:
    template = fa.SUPPORT_REPLY_SENT if reply else fa.SUPPORT_SENT
    return template.format(code=escape(ticket.ticket_code)), _markup(_support_and_menu())


def ticket(view: TicketView) -> Rendered:
    t = view.ticket
    values, order = _message_values(view.messages)

    def render(v: dict[str, str]) -> str:
        head = fa.SUPPORT_TICKET.format(
            code=escape(t.ticket_code),
            category=CATEGORY_LABELS[t.category],
            request=request_line(view.request_code),
            status=TICKET_STATUS.get(t.status, ""),
        )
        if t.erased_at is not None:
            return "\n\n".join([head, fa.TICKET_ERASED])
        return "\n\n".join([head, *_messages(view.messages, v, staff=False)])

    text = fit(render, values, order)
    rows = []
    if t.status != "closed":
        rows.append([_ticket(fa.BTN_TICKET_ADD, t.id, TicketAct.REPLY)])
        rows.append([_ticket(fa.BTN_TICKET_CLOSE_MINE, t.id, TicketAct.CLOSE)])
    rows.append([_nav(fa.BTN_BACK, Screen.SUPPORT), _nav(fa.BTN_MAIN_MENU, Screen.HOME)])
    return text, _markup(*rows)


def close_confirm(ticket_id: int) -> Rendered:
    return fa.SUPPORT_CLOSE_CONFIRM, _markup(
        [_ticket(fa.BTN_CONFIRM_TICKET_CLOSE, ticket_id, TicketAct.CLOSE_YES)],
        [_ticket(fa.BTN_BACK, ticket_id, TicketAct.VIEW)],
    )


def closed_by_you(ticket: SupportTicket) -> Rendered:
    return fa.SUPPORT_CLOSED_BY_YOU.format(code=escape(ticket.ticket_code)), _markup(
        _support_and_menu()
    )


def ticket_full() -> Rendered:
    return fa.SUPPORT_TICKET_FULL, _markup(_support_and_menu())


# Staff
def staff_menu(overview: StaffOverview) -> Rendered:
    counts = {"open": overview.open, "answered": overview.answered, "mine": overview.mine}
    rows = [
        [_s(label.format(n=fa_digits(counts.get(name, 0))), StaffAct.SUPPORT, val=name)]
        for name, label in QUEUE_LABELS.items()
    ]
    rows.append(_home_row())
    return fa.STAFF_SUPPORT, _markup(*rows)


def staff_list(name: str, count: int, tickets: Sequence[SupportTicket]) -> Rendered:
    title = QUEUE_LABELS[name].format(n=fa_digits(count))
    rows = [
        [
            _s(
                fa.TICKET_BUTTON.format(code=t.ticket_code, date=jalali_datetime(t.updated_at)),
                StaffAct.TICKET,
                t.id,
                "n",
            )
        ]
        for t in tickets
    ]
    rows.append([_s(fa.BTN_BACK, StaffAct.SUPPORT)])
    text = fa.STAFF_TICKET_LIST if tickets else fa.STAFF_TICKET_EMPTY
    return text.format(title=title), _markup(*rows)


def staff_ticket(view: TicketView, member: StaffMember) -> Rendered:
    t = view.ticket
    values, order = _message_values(view.messages)
    if view.assignee is None:
        assignee = fa.TICKET_NO_ASSIGNEE
    elif view.assignee.id == member.id:
        assignee = fa.TICKET_ASSIGNEE_YOU
    else:
        assignee = ROLE_LABELS.get(view.assignee.role, "")

    def render(v: dict[str, str]) -> str:
        head = fa.STAFF_TICKET.format(
            code=escape(t.ticket_code),
            category=CATEGORY_LABELS[t.category],
            request=request_line(view.request_code),
            status=TICKET_STATUS.get(t.status, ""),
            assignee=assignee,
            created=jalali_datetime(t.created_at),
        )
        if t.erased_at is not None:
            parts = [head, fa.TICKET_ERASED]
        else:
            parts = [head, *_messages(view.messages, v, staff=True)]
        if view.undelivered:
            parts.append(fa.CASE_UNDELIVERED.format(n=fa_digits(view.undelivered)))
        if view.files:
            parts.append(fa.TICKET_FILES.format(n=fa_digits(len(view.files))))
        parts.append(fa.CASE_AUTO_DELETE)
        return "\n\n".join(parts)

    text = fit(render, values, order)
    files = [
        _s(fa.BTN_TICKET_FILE.format(n=fa_digits(i)), StaffAct.TICKET_FILE, f.id)
        for i, f in enumerate(view.files, start=1)
    ]
    rows = [files[i : i + 4] for i in range(0, len(files), 4)]
    if t.status != "closed":
        rows.append([_s(fa.BTN_TICKET_REPLY, StaffAct.TICKET_REPLY, t.id)])
        if view.assignee is None or not view.assignee.is_active:
            rows.append([_s(fa.BTN_TICKET_TAKE, StaffAct.TICKET_TAKE, t.id)])
        if view.can_refer:
            rows.append([_s(fa.BTN_TICKET_REFER, StaffAct.TICKET_REFER, t.id)])
        rows.append([_s(fa.BTN_TICKET_CLOSE, StaffAct.TICKET_CLOSE, t.id)])
    rows.append([_s(fa.BTN_TICKET_BACK, StaffAct.SUPPORT), _s(fa.BTN_STAFF_HOME, StaffAct.HOME)])
    return text, _markup(*rows)


def file_caption(number: int, code: str) -> str:
    return fa.TICKET_FILE_CAPTION.format(n=fa_digits(number), code=escape(code))


def answer_prompt(input_id: int) -> Rendered:
    return fa.TICKET_ANSWER_PROMPT, _markup([_in(fa.BTN_CANCEL, input_id, InputAct.CANCEL)])


def answer_confirm(input_id: int, text: str) -> Rendered:
    body = fit(
        lambda v: fa.TICKET_ANSWER_CONFIRM.format(text=escape(v["text"])), {"text": text}, ("text",)
    )
    return body, _markup(
        [_in(fa.BTN_SEND_TICKET_ANSWER, input_id, InputAct.SEND)],
        [_in(fa.BTN_REWRITE, input_id, InputAct.REWRITE)],
        [_in(fa.BTN_CANCEL, input_id, InputAct.CANCEL)],
    )


def refer_confirm(ticket_id: int, request_code: str) -> Rendered:
    return fa.TICKET_REFER_CONFIRM.format(code=escape(request_code)), _markup(
        [_s(fa.BTN_CONFIRM_REFER, StaffAct.TICKET_REFER_YES, ticket_id)],
        [_s(fa.BTN_BACK, StaffAct.TICKET, ticket_id, "e")],
    )


def staff_close_confirm(ticket_id: int) -> Rendered:
    return fa.TICKET_CLOSE_CONFIRM, _markup(
        [_s(fa.BTN_CONFIRM_TICKET_CLOSE, StaffAct.TICKET_CLOSE_YES, ticket_id)],
        [_s(fa.BTN_BACK, StaffAct.TICKET, ticket_id, "e")],
    )
