"""Customer support (docs/ux/flows.md, برش ۴, ش۱-ش۱۴), cancelling a request before
acceptance (م۱۶-م۱۷) and getting the result (م۲۱).

Typed text and files for a ticket arrive through app.bot.handlers.inputs, which calls the
functions here. Every id in a button is checked against the person in app.services.
"""

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import case_screens as cs
from app.bot import downloads, screens
from app.bot import form_screens as fs
from app.bot import keyboards as kb
from app.bot import support_screens as ss
from app.bot.callbacks import (
    CancelAct,
    CancelRequest,
    GetResult,
    InputAct,
    InputButton,
    Nav,
    Screen,
    TicketAct,
    TicketButton,
)
from app.bot.handlers import fallback
from app.logging import log_event
from app.models import User
from app.persian import fa_digits
from app.services import customer_cases as cc
from app.services import heartbeat, inputs, my_requests
from app.services import support as support_service
from app.services.container import AppServices
from app.services.inputs import InputState
from app.texts import fa

logger = logging.getLogger(__name__)

CUSTOMER_KINDS = (inputs.TICKET, inputs.TICKET_REPLY)
EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


def _draft_error(reason: str) -> str:
    if reason == "too_short":
        return fa.TEXT_TOO_SHORT.format(min=fa_digits(support_service.MIN_CUSTOMER_TEXT))
    if reason == "too_long":
        return fa.TEXT_TOO_LONG.format(max=fa_digits(support_service.MAX_TEXT))
    if reason == "limit":
        return fa.SUPPORT_FILE_LIMIT
    return fs.document_error(reason)


async def _home_screen(session: AsyncSession, services: AppServices, user: User) -> cs.Rendered:
    return ss.home(await services.support.own_tickets(session, user.id))


# Navigation: ش۱, ش۲
async def to_support(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    await callback.answer()
    await screens.show(callback, bot, await _home_screen(session, services, db_user))


async def new_ticket(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    outcome = await services.support.start_new(session, db_user.id)
    await callback.answer()
    if isinstance(outcome, support_service.TooMany):
        await screens.show(callback, bot, ss.too_many())
        return
    await screens.show(callback, bot, ss.categories(outcome.id))


# A ticket: ش۹-ش۱۲
async def ticket_button(
    callback: CallbackQuery,
    callback_data: TicketButton,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    ticket_id = callback_data.ticket_id
    act = callback_data.act
    support = services.support
    if act == TicketAct.REPLY:
        outcome = await support.start_reply(session, db_user.id, ticket_id)
        if isinstance(outcome, support_service.Draft):
            await callback.answer()
            await screens.show(callback, bot, ss.draft(outcome))
            return
        if isinstance(outcome, support_service.Full):
            await callback.answer()
            await screens.show(callback, bot, ss.ticket_full())
            return
        if isinstance(outcome, support_service.Closed):
            await _show_ticket(
                callback, bot, session, db_user, services, ticket_id, fa.SUPPORT_TICKET_CLOSED_TOAST
            )
            return
        await _not_found(callback, bot, session, db_user, services)
        return
    if act == TicketAct.CLOSE:
        view = await support.own_ticket(session, db_user.id, ticket_id)
        if isinstance(view, support_service.NotFound):
            await _not_found(callback, bot, session, db_user, services)
            return
        await callback.answer()
        if view.ticket.status == "closed":
            await screens.show(callback, bot, ss.ticket(view))
        else:
            await screens.show(callback, bot, ss.close_confirm(ticket_id))
        return
    if act == TicketAct.CLOSE_YES:
        closed = await support.close_own(session, db_user.id, ticket_id, heartbeat.now_utc())
        if isinstance(closed, support_service.NotFound):
            await _not_found(callback, bot, session, db_user, services)
            return
        await callback.answer()
        await screens.show(callback, bot, ss.closed_by_you(closed.ticket))
        return
    await _show_ticket(callback, bot, session, db_user, services, ticket_id)


async def _show_ticket(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    ticket_id: int,
    toast: str | None = None,
) -> None:
    view = await services.support.own_ticket(session, db_user.id, ticket_id)
    if isinstance(view, support_service.NotFound):
        await _not_found(callback, bot, session, db_user, services)
        return
    await callback.answer(toast)
    await screens.show(callback, bot, ss.ticket(view))


async def _not_found(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    await callback.answer(fa.SUPPORT_NOT_FOUND_TOAST)
    await screens.show(callback, bot, await _home_screen(session, services, db_user))


# Typed text and files for a message draft (ش۵, ش۶)
async def draft_text(
    message: Message, session: AsyncSession, db_user: User, services: AppServices, text: str
) -> None:
    outcome = await services.support.draft_text(session, db_user.id, text)
    if isinstance(outcome, support_service.Draft):
        await _reply(message, ss.draft(outcome, head=fa.SUPPORT_TEXT_SAVED))
    elif isinstance(outcome, support_service.DraftRejected):
        await _reply(message, ss.draft(outcome.draft, head=_draft_error(outcome.reason)))
    else:
        await _gone(message, outcome)


async def draft_file(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    download_slots: asyncio.Semaphore,
) -> None:
    incoming = downloads.incoming_file(message)
    if isinstance(incoming, str):
        current = await services.support.current_draft(session, db_user.id)
        if isinstance(current, support_service.Draft):
            await _reply(message, ss.draft(current, head=fs.document_error(incoming)))
        else:
            await _gone(message, current)
        return
    file_id, unique_id, name, claimed = incoming
    checked = await services.support.room_for_file(session, db_user.id, unique_id)
    if isinstance(checked, support_service.DraftRejected):
        await _reply(message, ss.draft(checked.draft, head=_draft_error(checked.reason)))
        return
    if not isinstance(checked, support_service.Draft):
        await _gone(message, checked)
        return
    data = await downloads.download(bot, file_id, download_slots)
    if isinstance(data, str):
        await _reply(message, ss.draft(checked, head=fs.document_error(data)))
        return
    outcome = await services.support.draft_file(
        session,
        db_user.id,
        checked.input_id,
        data=data,
        claimed_type=claimed,
        original_name=name,
        file_unique_id=unique_id,
    )
    if isinstance(outcome, support_service.Draft):
        head = fa.SUPPORT_FILE_RECEIVED
        if message.caption:
            head += "\n" + fa.DOC_CAPTION_IGNORED
        await _reply(message, ss.draft(outcome, head=head))
    elif isinstance(outcome, support_service.DraftRejected):
        await _reply(message, ss.draft(outcome.draft, head=_draft_error(outcome.reason)))
    else:
        await _gone(message, outcome)


async def _reply(message: Message, rendered: cs.Rendered) -> None:
    text, markup = rendered
    await message.answer(text, reply_markup=markup)


async def _gone(
    message: Message, outcome: support_service.Closed | support_service.NotFound
) -> None:
    if isinstance(outcome, support_service.Closed):
        await message.answer(fa.SUPPORT_TICKET_CLOSED_TOAST, reply_markup=kb.main_menu())
    else:
        await message.answer(fa.NON_TEXT_MESSAGE, reply_markup=kb.to_main_menu())


# `in:` buttons of a ticket input (ش۲-ش۸, ش۱۰-ش۱۱)
async def input_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    state: InputState,
    data: InputButton,
) -> None:
    support = services.support
    act = data.act
    if act == InputAct.CANCEL:
        # Nothing is lost: the text and files wait for the next time (no confirmation).
        await services.inputs.unfocus(session, db_user.id)
        await callback.answer()
        if state.kind == inputs.TICKET_REPLY and state.target_id is not None:
            await _show_ticket(callback, bot, session, db_user, services, state.target_id)
        else:
            await screens.show(callback, bot, await _home_screen(session, services, db_user))
        return
    if act == InputAct.CATEGORY and state.kind == inputs.TICKET:
        if data.val == "request":
            requests = await support.own_requests(session, db_user.id)
            if not requests:
                await callback.answer(fa.SUPPORT_NO_REQUESTS_TOAST)
                return
            await callback.answer()
            await screens.show(callback, bot, ss.pick_request(state.id, requests))
            return
        await _chosen(callback, bot, session, db_user, services, state, data.val, None)
        return
    if act == InputAct.REQUEST and state.kind == inputs.TICKET and data.val.isdigit():
        request_id = int(data.val)
        await _chosen(callback, bot, session, db_user, services, state, "request", request_id)
        return
    if act == InputAct.BACK and state.kind == inputs.TICKET:
        if state.step >= 3:
            outcome = await support.back_to_message(session, db_user.id, state.id)
            await _draft_screen(callback, bot, session, db_user, services, outcome)
            return
        back = await support.back_to_category(session, db_user.id, state.id)
        await callback.answer()
        if back is None:
            await screens.show(callback, bot, await _home_screen(session, services, db_user))
            return
        await screens.show(callback, bot, ss.categories(back.id))
        return
    if act == InputAct.REVIEW and state.kind == inputs.TICKET:
        current = await support.current_draft(session, db_user.id, state.id)
        if isinstance(current, support_service.Draft) and not current.text:
            await callback.answer(fa.SUPPORT_TEXT_NEEDED_TOAST)
            return
        reviewed = await support.review(session, db_user.id, state.id)
        if isinstance(reviewed, support_service.Draft):
            await callback.answer()
            await screens.show(callback, bot, ss.review(reviewed))
            return
        await _draft_screen(callback, bot, session, db_user, services, reviewed)
        return
    if act == InputAct.SEND:
        await _send(callback, bot, session, db_user, services, state)
        return
    await fallback.expired_button(callback, bot)


async def _chosen(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    state: InputState,
    category: str,
    request_id: int | None,
) -> None:
    outcome = await services.support.choose_category(
        session, db_user.id, state.id, category, request_id
    )
    if isinstance(outcome, support_service.TooMany):
        await callback.answer()
        await screens.show(callback, bot, ss.too_many())
        return
    await _draft_screen(callback, bot, session, db_user, services, outcome)


async def _draft_screen(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    outcome: support_service.Draft | support_service.Closed | support_service.NotFound,
) -> None:
    if isinstance(outcome, support_service.Draft):
        await callback.answer()
        await screens.show(callback, bot, ss.draft(outcome))
    elif isinstance(outcome, support_service.Closed):
        await _show_ticket(
            callback,
            bot,
            session,
            db_user,
            services,
            outcome.ticket_id,
            fa.SUPPORT_TICKET_CLOSED_TOAST,
        )
    else:
        await callback.answer(fa.EXPIRED_BUTTON_TOAST)
        await screens.show(callback, bot, await _home_screen(session, services, db_user))


async def _send(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    state: InputState,
) -> None:
    outcome = await services.support.send(session, db_user.id, state.id, heartbeat.now_utc())
    reply = state.kind == inputs.TICKET_REPLY
    if isinstance(outcome, support_service.Sent):
        await callback.answer()
        if reply:
            await screens.show(callback, bot, ss.sent(outcome.ticket, reply=True))
        else:  # the ticket code: a new message the person finds later
            await announce(
                callback, bot, ss.sent(outcome.ticket, reply=False), fa.SUPPORT_SENT_NOTE
            )
    elif isinstance(outcome, support_service.Draft):
        await callback.answer(fa.SUPPORT_TEXT_NEEDED_TOAST)
    elif isinstance(outcome, support_service.TooMany):
        await callback.answer()
        await screens.show(callback, bot, ss.too_many())
    elif isinstance(outcome, support_service.Full):
        await callback.answer()
        await screens.show(callback, bot, ss.ticket_full())
    else:
        await _draft_screen(callback, bot, session, db_user, services, outcome)


async def sent_twice(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    """A send button of a ticket draft that is already sent (a double tap)."""
    await callback.answer()
    await screens.show(callback, bot, await _home_screen(session, services, db_user))


# Cancelling a request (م۱۶-م۱۷)
async def cancel_button(
    callback: CallbackQuery,
    callback_data: CancelRequest,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    request_id = callback_data.request_id
    if callback_data.act == CancelAct.CONFIRM:
        detail = await my_requests.detail(session, db_user.id, request_id)
        if detail is None:
            await callback.answer(fa.REQUEST_NOT_FOUND_TOAST)
            await screens.show(callback, bot, await _list(session, db_user, services))
            return
        if not detail.can_cancel:
            await callback.answer(fa.CANCEL_NOT_POSSIBLE_TOAST)
            await screens.show(callback, bot, fs.request_detail(detail))
            return
        await callback.answer()
        await screens.show(callback, bot, cs.cancel_confirm(request_id))
        return
    outcome = await services.customer_cases.cancel(
        session, db_user.id, request_id, heartbeat.now_utc()
    )
    if isinstance(outcome, cc.Cancelled):
        await callback.answer()
        await announce(
            callback, bot, cs.request_cancelled(outcome.request), fa.REQUEST_CANCELLED_NOTE
        )
        return
    if isinstance(outcome, cc.Closed):
        detail = await my_requests.detail(session, db_user.id, request_id)
        await callback.answer(fa.CANCEL_NOT_POSSIBLE_TOAST)
        if detail is not None:
            await screens.show(callback, bot, fs.request_detail(detail))
        return
    await callback.answer(fa.REQUEST_NOT_FOUND_TOAST)
    await screens.show(callback, bot, await _list(session, db_user, services))


async def announce(callback: CallbackQuery, bot: Bot, rendered: cs.Rendered, note: str) -> None:
    """A code or a status change: sent as a new message, and the screen the button was on
    becomes a short note pointing to it (CLAUDE.md; verifier slice 4, F-4). If the new
    message cannot be sent, the screen itself shows it."""
    text, markup = rendered
    try:
        await bot.send_message(callback.from_user.id, text, reply_markup=markup)
    except TelegramAPIError as exc:
        if isinstance(exc, TelegramForbiddenError):
            raise  # blocked the bot: the error handler records it
        log_event(logger, "announce.failed", level=logging.WARNING)
        await screens.show(callback, bot, rendered)
        return
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(note, reply_markup=None)
        except TelegramAPIError:
            log_event(logger, "announce.screen_not_closed", level=logging.WARNING)


async def _list(session: AsyncSession, db_user: User, services: AppServices) -> cs.Rendered:
    requests = await my_requests.list_for(session, db_user.id)
    return fs.my_requests(requests, await services.intake.latest_draft(session, db_user.id))


# The result (م۲۱)
async def result_button(
    callback: CallbackQuery,
    callback_data: GetResult,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    outcome = await services.customer_cases.result(session, db_user.id, callback_data.request_id)
    if isinstance(outcome, cc.NotFound):
        await callback.answer(fa.REQUEST_NOT_FOUND_TOAST)
        await screens.show(callback, bot, await _list(session, db_user, services))
        return
    if isinstance(outcome, cc.Erased):
        detail = await my_requests.detail(session, db_user.id, outcome.request_id)
        await callback.answer(fa.RESULT_ERASED_TOAST)
        if detail is not None:
            await screens.show(callback, bot, fs.request_detail(detail))
        return
    await callback.answer()
    chat = callback.from_user.id
    code = outcome.request.tracking_code
    await bot.send_message(
        chat, cs.result_again(code, outcome.note, len(outcome.files)), reply_markup=cs.result_menu()
    )
    for number, attachment in enumerate(outcome.files, start=1):
        data = await services.documents.read(attachment)
        if data is None:
            log_event(logger, "attachment.integrity_failed", attachment_id=attachment.id)
            await bot.send_message(chat, fa.RESULT_FILE_MISSING.format(n=fa_digits(number)))
            continue
        name = f"{code}-result-{number}.{EXTENSIONS.get(attachment.mime_type, 'bin')}"
        try:
            await bot.send_document(
                chat, BufferedInputFile(data, filename=name), caption=cs.result_caption(number)
            )
        except TelegramAPIError as exc:
            log_event(
                logger,
                "result.send_failed",
                level=logging.WARNING,
                attachment_id=attachment.id,
                error=type(exc).__name__,
            )
            await bot.send_message(chat, fa.RESULT_FILE_MISSING.format(n=fa_digits(number)))


def build_router() -> Router:
    router = Router(name="support")
    router.callback_query.register(to_support, Nav.filter(F.screen == Screen.SUPPORT))
    router.callback_query.register(new_ticket, Nav.filter(F.screen == Screen.NEW_TICKET))
    router.callback_query.register(ticket_button, TicketButton.filter())
    router.callback_query.register(cancel_button, CancelRequest.filter())
    router.callback_query.register(result_button, GetResult.filter())
    return router
