import secrets
from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callbacks import (
    CancelAct,
    CancelRequest,
    Form,
    FormAction,
    GetFile,
    GetResult,
    Nav,
    OfferAct,
    OfferButton,
    OpenAnswer,
    OpenFile,
    Screen,
    StartForm,
    ViewRequest,
)
from app.models import FreeFile
from app.persian import fa_digits
from app.texts import fa


def _button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _nav(text: str, screen: Screen) -> InlineKeyboardButton:
    return _button(text, Nav(screen=screen).pack())


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_nav(fa.BTN_FILES, Screen.FILES)],
            [_nav(fa.BTN_REQUEST, Screen.REQUEST)],
            [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS)],
            [_nav(fa.BTN_SUPPORT, Screen.SUPPORT)],
            [_nav(fa.BTN_PRIVACY, Screen.PRIVACY)],
        ]
    )


def back_to(screen: Screen) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_nav(fa.BTN_BACK, screen)]])


def to_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_nav(fa.BTN_MAIN_MENU, Screen.HOME)]])


def files_list(files: Sequence[FreeFile]) -> InlineKeyboardMarkup:
    rows = [[_button(f.title, OpenFile(file_id=f.id).pack())] for f in files]
    rows.append([_nav(fa.BTN_BACK, Screen.HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def new_nonce() -> str:
    return secrets.token_urlsafe(6)  # 8 characters from [A-Za-z0-9_-]


def file_detail(file_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(fa.BTN_GET_FILE, GetFile(file_id=file_id, nonce=new_nonce()).pack())],
            [_nav(fa.BTN_BACK, Screen.FILES), _nav(fa.BTN_MAIN_MENU, Screen.HOME)],
        ]
    )


def after_file() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_nav(fa.BTN_FILES, Screen.FILES), _nav(fa.BTN_MAIN_MENU, Screen.HOME)]]
    )


def send_failed(file_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(fa.BTN_RETRY, OpenFile(file_id=file_id).pack())],
            [_nav(fa.BTN_MAIN_MENU, Screen.HOME)],
        ]
    )


# Request form


def _form(
    text: str, draft_id: int, step: int, action: FormAction, value: str = ""
) -> InlineKeyboardButton:
    return _button(text, Form(draft_id=draft_id, step=step, action=action, value=value).pack())


def intro(service_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(fa.BTN_START_FORM, StartForm(service_id=service_id).pack())],
            [_nav(fa.BTN_BACK, Screen.HOME)],
        ]
    )


def draft_found(draft_id: int, step: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_form(fa.BTN_RESUME, draft_id, step, FormAction.RESUME)],
            [_form(fa.BTN_RESTART, draft_id, step, FormAction.RESTART)],
            [_nav(fa.BTN_BACK, Screen.HOME)],
        ]
    )


def form_step(
    draft_id: int,
    step: int,
    *,
    options: list[tuple[str, str]] | None = None,
    extra: list[list[InlineKeyboardButton]] | None = None,
    back_action: FormAction = FormAction.BACK,
) -> InlineKeyboardMarkup:
    """A form screen: its own buttons, then back and main menu, then cancel (CLAUDE.md:
    every step has back and cancel)."""
    rows = [
        [_form(label, draft_id, step, FormAction.CHOOSE, code)] for code, label in options or []
    ]
    rows += extra or []
    rows.append(
        [
            _form(fa.BTN_BACK, draft_id, step, back_action),
            _form(fa.BTN_MAIN_MENU, draft_id, step, FormAction.MENU),
        ]
    )
    rows.append([_form(fa.BTN_CANCEL_REQUEST, draft_id, step, FormAction.CANCEL)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def continue_row(draft_id: int, step: int) -> list[InlineKeyboardButton]:
    return [_form(fa.BTN_CONTINUE, draft_id, step, FormAction.NEXT)]


def remove_rows(
    draft_id: int, step: int, document_ids: list[int]
) -> list[list[InlineKeyboardButton]]:
    buttons = [
        _form(
            fa.BTN_REMOVE_DOC.format(n=fa_digits(n)), draft_id, step, FormAction.REMOVE, str(doc_id)
        )
        for n, doc_id in enumerate(document_ids, start=1)
    ]
    return [buttons[i : i + 2] for i in range(0, len(buttons), 2)]


def submit_row(draft_id: int, step: int) -> list[InlineKeyboardButton]:
    return [_form(fa.BTN_SUBMIT, draft_id, step, FormAction.SUBMIT)]


def discard_confirm(draft_id: int, step: int, *, restart: bool) -> InlineKeyboardMarkup:
    if restart:
        yes = _form(fa.BTN_CONFIRM_DISCARD, draft_id, step, FormAction.RESTART_YES)
        no = _nav(fa.BTN_KEEP, Screen.REQUEST)
    else:
        yes = _form(fa.BTN_CONFIRM_DISCARD, draft_id, step, FormAction.CANCEL_YES)
        no = _form(fa.BTN_KEEP, draft_id, step, FormAction.CANCEL_NO)
    menu = _form(fa.BTN_MAIN_MENU, draft_id, step, FormAction.MENU)
    return InlineKeyboardMarkup(inline_keyboard=[[yes], [no], [menu]])


def service_closed_on_submit(draft_id: int, step: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_form(fa.BTN_CANCEL_REQUEST, draft_id, step, FormAction.CANCEL)],
            [_nav(fa.BTN_MAIN_MENU, Screen.HOME)],
        ]
    )


def after_submit() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_nav(fa.BTN_MY_REQUESTS, Screen.MY_REQUESTS)],
            [_nav(fa.BTN_MAIN_MENU, Screen.HOME)],
        ]
    )


# My requests


def my_requests(
    requests: list[tuple[int, str]], draft: tuple[int, int] | None
) -> InlineKeyboardMarkup:
    """requests: (id, button label); draft: (draft id, step) of an unfinished request."""
    rows: list[list[InlineKeyboardButton]] = []
    if draft is not None:
        rows.append([_form(fa.BTN_DRAFT_ENTRY, draft[0], draft[1], FormAction.RESUME)])
    rows += [[_button(label, ViewRequest(request_id=rid).pack())] for rid, label in requests]
    rows.append([_nav(fa.BTN_BACK, Screen.HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def request_detail(
    open_question: int | None = None,
    open_quote: int | None = None,
    *,
    request_id: int = 0,
    can_cancel: bool = False,
    has_result: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if open_question is not None:
        rows.append([_button(fa.BTN_ANSWER, OpenAnswer(info_id=open_question).pack())])
    if open_quote is not None:
        rows.append(
            [
                _button(
                    fa.BTN_VIEW_QUOTE,
                    OfferButton(quote_id=open_quote, act=OfferAct.VIEW).pack(),
                )
            ]
        )
    if has_result:
        rows.append([_button(fa.BTN_GET_RESULT, GetResult(request_id=request_id).pack())])
    if can_cancel:
        cancel = CancelRequest(request_id=request_id, act=CancelAct.CONFIRM).pack()
        rows.append([_button(fa.BTN_CANCEL_SUBMITTED, cancel)])
    rows.append([_nav(fa.BTN_BACK, Screen.MY_REQUESTS), _nav(fa.BTN_MAIN_MENU, Screen.HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)
