"""Typed input outside the request form, and its `in:` buttons: the staff question (ک۶-ک۸),
the quote steps (ک۹-ک۱۳), the tracking-code search (ک۱۷-ک۱۸), the customer's answer
(م۲-م۵), and from slice 4 the agreement (ک۲۹-ک۳۲), payment (ک۳۳-ک۳۵), result (ک۳۶-ک۴۰),
staff ticket answer (ت۵-ت۷) and the customer's support messages (ش۴-ش۱۱)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from typing import Any

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import case_screens as cs
from app.bot import downloads, protected, screens
from app.bot import form_screens as fs
from app.bot import keyboards as kb
from app.bot import support_screens as ss
from app.bot.callbacks import InputAct, InputButton
from app.bot.handlers import fallback
from app.bot.handlers import support as support_handlers
from app.bot.handlers.staff import announce_done, home_screen
from app.models import ServiceRequest, StaffMember, User
from app.persian import fa_digits, parse_amount, parse_jalali, tehran_today
from app.services import cases as cases_service
from app.services import customer_cases as cc
from app.services import heartbeat, inputs, my_requests
from app.services import staff as staff_service
from app.services import support as support_service
from app.services.container import AppServices
from app.services.inputs import InputState
from app.texts import fa

logger = logging.getLogger(__name__)

# Staff inputs that take text only; a file sent to them is not downloaded.
STAFF_TEXT_KINDS = (
    inputs.QUESTION,
    inputs.QUOTE,
    inputs.SEARCH,
    inputs.AGREEMENT,
    inputs.PAYMENT,
    inputs.TICKET_ANSWER,
)


async def focused_input(
    message: Message, session: AsyncSession, db_user: User, services: AppServices
) -> bool | dict[str, Any]:
    """Filter: the person has an input open for typing (not the phone question, which has
    its own handlers)."""
    state = await services.inputs.focused(session, db_user.id)
    await session.commit()
    if state is None or state.kind == inputs.PHONE:
        return False
    return {"input_state": state}


async def reply(message: Message, rendered: cs.Rendered) -> None:
    text, markup = rendered
    await message.answer(text, reply_markup=markup)


def _length_error(text: str, maximum: int) -> str | None:
    if len(text) < cases_service.MIN_TEXT:
        return fa.TEXT_TOO_SHORT.format(min=fa_digits(cases_service.MIN_TEXT))
    if len(text) > maximum:
        return fa.TEXT_TOO_LONG.format(max=fa_digits(maximum))
    return None


async def _staff_member(
    session: AsyncSession, services: AppServices, state: InputState
) -> StaffMember | None:
    """The active staff member behind a staff input; the input is dropped if they are not."""
    member = await staff_service.active(session, state.user_id)
    if member is None:
        await services.inputs.remove(session, state)
    await session.commit()
    return member


# Typed text
async def on_text(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    input_state: InputState,
) -> None:
    text = message.text or ""
    state = input_state
    if state.kind == inputs.ANSWER:
        await _answer_text(message, session, db_user, services, text)
        return
    if state.kind in support_handlers.CUSTOMER_KINDS:
        await support_handlers.draft_text(message, session, db_user, services, text)
        return
    member = await _staff_member(session, services, state)
    if member is None:
        await fallback.unknown_text(message)
        return
    send = message.chat.id
    if state.kind in SLICE4_TEXT:
        await SLICE4_TEXT[state.kind](message, bot, session, services, member, state, text)
        return
    if state.kind == inputs.SEARCH and text.strip().upper().startswith("S-"):
        ticket_id = await services.support.find(session, member, text)
        if ticket_id is None:
            await reply(message, cs.search_not_found())
            return
        await services.inputs.remove(session, state)
        await session.commit()
        ticket = await services.support.staff_view(session, member, ticket_id)
        if ticket is not None:
            await protected.send(bot, session, send, *ss.staff_ticket(ticket, member))
        return
    if state.kind == inputs.SEARCH:
        request_id = await services.cases.find(session, member, text)
        if request_id is None:
            await reply(message, cs.search_not_found())
            return
        await services.inputs.remove(session, state)
        await session.commit()
        view = await services.cases.view(session, member, request_id)
        if view is not None:
            await protected.send(bot, session, send, *cs.case(view))
        return
    if state.kind == inputs.QUESTION:
        question = text.strip()
        error = _length_error(question, cases_service.MAX_QUESTION)
        if error is not None:
            prompt, markup = cs.ask_prompt(state)
            await protected.send(bot, session, send, error + "\n\n" + prompt, markup)
            return
        state = await services.inputs.save(session, state, step=2, data={"question": question})
        await session.commit()
        await protected.send(bot, session, send, *cs.ask_confirm(state))
        return
    await _quote_text(message, bot, session, services, state, text)


async def _quote_text(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    state: InputState,
    text: str,
) -> None:
    now = heartbeat.now_utc()
    chat = message.chat.id
    if state.step == 1:
        value = parse_amount(text)
        if value is None or not 0 < value < cases_service.MAX_AMOUNT:
            await protected.send(bot, session, chat, *cs.amount_invalid(state))
            return
        state = await services.inputs.save(
            session, state, step=2, data=state.data | {"amount": str(value)}
        )
    elif state.step == 2:
        scope = text.strip()
        error = _length_error(scope, cases_service.MAX_SCOPE)
        if error is not None:
            prompt, markup = cs.quote_step(state, now)
            await protected.send(bot, session, chat, error + "\n\n" + prompt, markup)
            return
        state = await services.inputs.save(
            session, state, step=3, data=state.data | {"scope": scope}
        )
    else:  # the step waits for a button
        prompt, markup = cs.quote_step(state, now)
        await protected.send(bot, session, chat, fa.USE_BUTTONS + "\n\n" + prompt, markup)
        return
    await session.commit()
    await protected.send(bot, session, chat, *cs.quote_step(state, now))


async def _answer_text(
    message: Message,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    text: str,
) -> None:
    outcome = await services.customer_cases.answer_text(session, db_user.id, text)
    if isinstance(outcome, cc.AnswerView):
        await reply(message, cs.answer(outcome, head=fa.ANSWER_TEXT_SAVED))
    elif isinstance(outcome, cc.AnswerRejected):
        head = fa.TEXT_TOO_LONG.format(max=fa_digits(cc.MAX_ANSWER))
        await reply(message, cs.answer(outcome.view, head=head))
    elif isinstance(outcome, cc.Closed):
        await message.answer(fa.ANSWER_CLOSED_TOAST, reply_markup=kb.main_menu())
    else:
        await fallback.unknown_text(message)


# Files and anything else
async def on_other(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    input_state: InputState,
    download_slots: asyncio.Semaphore,
) -> None:
    if input_state.kind in STAFF_TEXT_KINDS:
        await message.answer(fa.INPUT_EXPECTS_TEXT)
        return
    if input_state.kind in support_handlers.CUSTOMER_KINDS:
        await support_handlers.draft_file(message, bot, session, db_user, services, download_slots)
        return
    if input_state.kind == inputs.DELIVERY:
        await _delivery_file(message, bot, session, services, input_state, download_slots)
        return
    incoming = downloads.incoming_file(message)
    if isinstance(incoming, str):
        await _answer_problem(message, session, db_user, services, incoming)
        return
    file_id, unique_id, name, claimed = incoming
    checked = await services.customer_cases.answer_for_file(session, db_user.id, unique_id)
    if not isinstance(checked, cc.AnswerView):
        await _answer_outcome(message, checked)
        return
    data = await downloads.download(bot, file_id, download_slots)
    if isinstance(data, str):
        await reply(message, cs.answer(checked, head=fs.document_error(data)))
        return
    outcome = await services.customer_cases.answer_file(
        session,
        db_user.id,
        checked.input_id,
        data=data,
        claimed_type=claimed,
        original_name=name,
        file_unique_id=unique_id,
    )
    if isinstance(outcome, cc.AnswerView):
        head = fa.ANSWER_FILE_RECEIVED
        if message.caption:
            head += "\n" + fa.DOC_CAPTION_IGNORED
        await reply(message, cs.answer(outcome, head=head))
        return
    await _answer_outcome(message, outcome)


async def _answer_problem(
    message: Message,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    reason: str,
) -> None:
    current = await services.customer_cases.current_answer(session, db_user.id)
    if current is None:
        await message.answer(fa.NON_TEXT_MESSAGE, reply_markup=kb.to_main_menu())
        return
    await reply(message, cs.answer(current, head=fs.document_error(reason)))


async def _answer_outcome(
    message: Message, outcome: cc.AnswerRejected | cc.Closed | cc.NotFound
) -> None:
    if isinstance(outcome, cc.AnswerRejected):
        await reply(message, cs.answer(outcome.view, head=fs.document_error(outcome.reason)))
    elif isinstance(outcome, cc.Closed):
        await message.answer(fa.ANSWER_CLOSED_TOAST, reply_markup=kb.main_menu())
    else:
        await message.answer(fa.NON_TEXT_MESSAGE, reply_markup=kb.to_main_menu())


# Buttons
async def on_button(
    callback: CallbackQuery,
    callback_data: InputButton,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    state = await services.inputs.owned(session, db_user.id, callback_data.input_id, lock=False)
    await session.commit()
    if state is None:
        await _input_gone(callback, bot, session, db_user, services, callback_data)
        return
    if state.kind == inputs.ANSWER:
        await _send_answer(callback, bot, session, db_user, services, state, callback_data)
        return
    if state.kind in support_handlers.CUSTOMER_KINDS:
        await support_handlers.input_button(
            callback, bot, session, db_user, services, state, callback_data
        )
        return
    member = await _staff_member(session, services, state)
    if member is None or state.kind not in (inputs.QUESTION, inputs.QUOTE, *SLICE4_BUTTONS):
        await fallback.expired_button(callback, bot)
        return
    request_id = state.target_id or 0
    act = callback_data.act
    if act == InputAct.CANCEL:
        await services.inputs.remove(session, state)
        await session.commit()
        if state.kind == inputs.TICKET_ANSWER:
            await _show_ticket(callback, bot, session, services, member, request_id)
            return
        await _show_case(callback, bot, session, services, member, request_id)
        return
    if state.kind in SLICE4_BUTTONS:
        await SLICE4_BUTTONS[state.kind](
            callback, bot, session, services, member, state, callback_data
        )
        return
    if state.kind == inputs.QUESTION:
        await _question_button(callback, bot, session, services, member, state, act)
    else:
        await _quote_button(callback, bot, session, services, member, state, callback_data)


async def _input_gone(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    data: InputButton,
) -> None:
    """A button of an input that was sent, cancelled or replaced (or someone else's)."""
    member = await staff_service.active(session, db_user.id)
    await session.commit()
    if member is not None:
        await callback.answer(fa.STAFF_STALE_TOAST)
        await protected.show(callback, bot, session, await home_screen(session, member, services))
        return
    if data.act == InputAct.SEND and data.val == ss.SENT_MARK:
        await support_handlers.sent_twice(callback, bot, session, db_user, services)
        return
    if data.act == InputAct.SEND:
        # Most likely the answer was already sent (a double tap): show the list.
        await callback.answer(fa.ANSWER_CLOSED_TOAST)
        requests = await my_requests.list_for(session, db_user.id)
        draft = await services.intake.latest_draft(session, db_user.id)
        await screens.show(callback, bot, fs.my_requests(requests, draft))
        return
    await fallback.expired_button(callback, bot)


async def _show_case(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    request_id: int,
    toast: str | None = None,
) -> None:
    view = await services.cases.view(session, member, request_id)
    await callback.answer(toast)
    if view is None:
        await protected.show(callback, bot, session, await home_screen(session, member, services))
        return
    await protected.show(callback, bot, session, cs.case(view))


async def _question_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    act: InputAct,
) -> None:
    request_id = state.target_id or 0
    if act == InputAct.REWRITE:
        state = await services.inputs.save(session, state, step=1, focused=True)
        await session.commit()
        await callback.answer()
        await protected.show(callback, bot, session, cs.ask_prompt(state))
        return
    if act != InputAct.SEND or state.step != 2:
        await _show_case(callback, bot, session, services, member, request_id, fa.STAFF_STALE_TOAST)
        return
    outcome = await services.cases.ask(session, member, request_id, state.data.get("question", ""))
    await _finish(callback, bot, session, services, member, state, outcome, fa.QUESTION_SENT)


async def _quote_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    data: InputButton,
) -> None:
    now = heartbeat.now_utc()
    request_id = state.target_id or 0
    act = data.act
    if act == InputAct.BACK and state.step > 1:
        state = await services.inputs.save(session, state, step=state.step - 1, focused=True)
    elif (
        act == InputAct.DAYS
        and state.step == 3
        and data.val.isdigit()
        and int(data.val) in cases_service.VALIDITY_DAYS
    ):
        state = await services.inputs.save(
            session, state, step=4, data=state.data | {"days": data.val}
        )
    elif act == InputAct.SEND and state.step == 4:
        outcome = await services.cases.quote(
            session,
            member,
            request_id,
            amount=int(state.data.get("amount", "0")),
            scope=state.data.get("scope", ""),
            days=int(state.data.get("days", "0")),
            now=now,
        )
        if isinstance(outcome, cases_service.LicenceInvalid):
            await services.inputs.remove(session, state)
            await session.commit()
            await callback.answer()
            await protected.show(callback, bot, session, cs.licence_invalid(request_id))
            return
        await _finish(callback, bot, session, services, member, state, outcome, fa.QUOTE_SENT_STAFF)
        return
    else:
        await callback.answer(fa.STAFF_STALE_TOAST)
        await protected.show(callback, bot, session, cs.quote_step(state, now))
        return
    await session.commit()
    await callback.answer()
    await protected.show(callback, bot, session, cs.quote_step(state, now))


async def _finish(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    outcome: object,
    done_text: str,
) -> None:
    request_id = state.target_id or 0
    current = await services.inputs.owned(session, member.user_id, state.id)
    if current is not None:
        await services.inputs.remove(session, current)
    await session.commit()
    if isinstance(outcome, cases_service.Done):
        await announce_done(callback, bot, session, services, member, done_text, request_id)
    elif isinstance(outcome, cases_service.Denied):
        await callback.answer(fa.STAFF_ROLE_TOAST)
    elif isinstance(outcome, cases_service.NotFound):
        await callback.answer(fa.STAFF_NOT_FOUND_TOAST)
    else:
        await _show_case(callback, bot, session, services, member, request_id, fa.STAFF_STALE_TOAST)


async def _send_answer(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    state: InputState,
    data: InputButton,
) -> None:
    if data.act != InputAct.SEND:
        await fallback.expired_button(callback, bot)
        return
    outcome = await services.customer_cases.send_answer(
        session, db_user.id, state.id, heartbeat.now_utc()
    )
    if isinstance(outcome, cc.AnswerSent):
        await callback.answer()
        await screens.show(callback, bot, cs.answer_sent(outcome.request))
    elif isinstance(outcome, cc.AnswerEmpty):
        await callback.answer(fa.ANSWER_EMPTY_TOAST)
    elif isinstance(outcome, cc.Closed):
        await callback.answer(fa.ANSWER_CLOSED_TOAST)
        detail = await my_requests.detail(session, db_user.id, outcome.request_id)
        if detail is not None:
            await screens.show(callback, bot, fs.request_detail(detail))
    else:
        await _input_gone(callback, bot, session, db_user, services, data)


# Slice 4, staff: agreement, payment, result, ticket answer
type TextHandler = Callable[
    [Message, Bot, AsyncSession, AppServices, StaffMember, InputState, str], Awaitable[None]
]
type ButtonHandler = Callable[
    [CallbackQuery, Bot, AsyncSession, AppServices, StaffMember, InputState, InputButton],
    Awaitable[None],
]


async def _agreement_text(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    text: str,
) -> None:
    chat = message.chat.id
    if state.step != 1:
        prompt, markup = cs.agreement_step(state)
        await protected.send(bot, session, chat, fa.USE_BUTTONS + "\n\n" + prompt, markup)
        return
    try:
        signed = parse_jalali(text)
    except ValueError:
        await protected.send(bot, session, chat, *cs.agreement_date_invalid(state))
        return
    await _agreement_date(bot, session, services, member, state, signed, chat, None)


async def _agreement_date(
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    signed: date,
    chat: int,
    callback: CallbackQuery | None,
) -> None:
    request = await services.cases.check(session, member, state.target_id or 0, "agreement")
    if not isinstance(request, ServiceRequest):
        await services.inputs.remove(session, state)
        await session.commit()
        if callback is not None:
            await _show_case(
                callback,
                bot,
                session,
                services,
                member,
                state.target_id or 0,
                fa.STAFF_STALE_TOAST,
            )
        return
    if not cases_service.agreement_date_ok(signed, request.submitted_at, heartbeat.now_utc()):
        rendered = cs.agreement_date_invalid(state)
    else:
        state = await services.inputs.save(
            session, state, step=2, data={"date": signed.isoformat()}, focused=False
        )
        await session.commit()
        rendered = cs.agreement_step(state)
    if callback is None:
        await protected.send(bot, session, chat, *rendered)
    else:
        await callback.answer()
        await protected.show(callback, bot, session, rendered)


async def _agreement_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    data: InputButton,
) -> None:
    act = data.act
    if act == InputAct.DATE and state.step == 1 and data.val in ("t", "y"):
        today = tehran_today(heartbeat.now_utc())
        signed = today if data.val == "t" else today - timedelta(days=1)
        await _agreement_date(
            bot, session, services, member, state, signed, callback.from_user.id, callback
        )
        return
    if act == InputAct.PAY_FIRST and state.step == 2 and data.val in ("y", "n"):
        state = await services.inputs.save(
            session, state, step=3, data=state.data | {"pf": data.val}
        )
    elif act == InputAct.BACK and state.step > 1:
        state = await services.inputs.save(
            session, state, step=state.step - 1, focused=state.step == 2
        )
    elif act == InputAct.SEND and state.step == 3:
        outcome = await services.cases.record_agreement(
            session,
            member,
            state.target_id or 0,
            signed_on=date.fromisoformat(state.data.get("date", "")),
            payment_first=state.data.get("pf") == "y",
            now=heartbeat.now_utc(),
        )
        if isinstance(outcome, cases_service.Invalid):
            state = await services.inputs.save(session, state, step=1, data={}, focused=True)
            await session.commit()
            await callback.answer()
            await protected.show(callback, bot, session, cs.agreement_date_invalid(state))
            return
        await _finish(
            callback, bot, session, services, member, state, outcome, fa.AGREEMENT_DONE_STAFF
        )
        return
    else:
        await callback.answer(fa.STAFF_STALE_TOAST)
        await protected.show(callback, bot, session, cs.agreement_step(state))
        return
    await session.commit()
    await callback.answer()
    await protected.show(callback, bot, session, cs.agreement_step(state))


async def _payment_text(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    text: str,
) -> None:
    chat = message.chat.id
    reference = text.strip()
    if state.step != 1:
        prompt, markup = cs.payment_step(state)
        await protected.send(bot, session, chat, fa.USE_BUTTONS + "\n\n" + prompt, markup)
        return
    if not cases_service.MIN_REFERENCE <= len(reference) <= cases_service.MAX_REFERENCE:
        await protected.send(bot, session, chat, *cs.payment_invalid(state))
        return
    state = await services.inputs.save(
        session, state, step=2, data={"reference": reference}, focused=False
    )
    await session.commit()
    await protected.send(bot, session, chat, *cs.payment_step(state))


async def _payment_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    data: InputButton,
) -> None:
    if data.act == InputAct.REWRITE:
        state = await services.inputs.save(session, state, step=1, focused=True)
        await session.commit()
        await callback.answer()
        await protected.show(callback, bot, session, cs.payment_step(state))
        return
    if data.act != InputAct.SEND or state.step != 2:
        await callback.answer(fa.STAFF_STALE_TOAST)
        await protected.show(callback, bot, session, cs.payment_step(state))
        return
    outcome = await services.cases.record_payment(
        session, member, state.target_id or 0, state.data.get("reference", "")
    )
    await _finish(callback, bot, session, services, member, state, outcome, fa.PAYMENT_DONE_STAFF)


def _delivery_head(reason: str) -> str:
    if reason == "too_short":
        return fa.TEXT_TOO_SHORT.format(min=fa_digits(cases_service.MIN_TEXT))
    if reason == "too_long":
        return fa.TEXT_TOO_LONG.format(max=fa_digits(cases_service.MAX_NOTE))
    if reason == "limit":
        return fa.DELIVERY_FILE_LIMIT
    return fs.document_error(reason)


async def _delivery_text(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    text: str,
) -> None:
    outcome = await services.cases.delivery_note(session, member, state.target_id or 0, text)
    await _delivery_outcome(
        message, bot, session, services, member, state, outcome, fa.DELIVERY_NOTE_SAVED
    )


async def _delivery_outcome(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    outcome: object,
    head: str,
) -> None:
    chat = message.chat.id
    if isinstance(outcome, cases_service.DeliveryDraft):
        await protected.send(bot, session, chat, *cs.delivery(state, outcome, head))
    elif isinstance(outcome, cases_service.DraftRejected):
        rendered = cs.delivery(state, outcome.draft, _delivery_head(outcome.reason))
        await protected.send(bot, session, chat, *rendered)
    else:  # the case moved on, or the member may no longer send the result
        await services.inputs.remove(session, state)
        await session.commit()
        await message.answer(fa.STAFF_STALE_TOAST)


async def _delivery_file(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    state: InputState,
    download_slots: asyncio.Semaphore,
) -> None:
    member = await _staff_member(session, services, state)
    if member is None:
        await fallback.unknown_text(message)
        return
    request_id = state.target_id or 0
    incoming = downloads.incoming_file(message)
    if isinstance(incoming, str):
        draft = await services.cases.delivery_draft(session, member, request_id)
        await _delivery_outcome(
            message,
            bot,
            session,
            services,
            member,
            state,
            cases_service.DraftRejected(incoming, draft)
            if isinstance(draft, cases_service.DeliveryDraft)
            else draft,
            "",
        )
        return
    file_id, unique_id, name, claimed = incoming
    checked = await services.cases.delivery_room(session, member, request_id, unique_id)
    if not isinstance(checked, cases_service.DeliveryDraft):
        await _delivery_outcome(message, bot, session, services, member, state, checked, "")
        return
    data = await downloads.download(bot, file_id, download_slots)
    if isinstance(data, str):
        rejected = cases_service.DraftRejected(data, checked)
        await _delivery_outcome(message, bot, session, services, member, state, rejected, "")
        return
    outcome = await services.cases.delivery_file(
        session,
        member,
        request_id,
        data=data,
        claimed_type=claimed,
        original_name=name,
        file_unique_id=unique_id,
    )
    head = fa.DELIVERY_FILE_RECEIVED
    if message.caption:
        head += "\n" + fa.DOC_CAPTION_IGNORED
    await _delivery_outcome(message, bot, session, services, member, state, outcome, head)


async def _delivery_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    data: InputButton,
) -> None:
    request_id = state.target_id or 0
    draft = await services.cases.delivery_draft(session, member, request_id)
    if not isinstance(draft, cases_service.DeliveryDraft):
        await services.inputs.remove(session, state)
        await session.commit()
        await _show_case(callback, bot, session, services, member, request_id, fa.STAFF_STALE_TOAST)
        return
    if data.act == InputAct.REVIEW:
        if len(draft.note) < cases_service.MIN_TEXT:
            await callback.answer(fa.DELIVERY_NOTE_NEEDED_TOAST)
            return
        await services.inputs.save(session, state, step=2, focused=False)
        await session.commit()
        await callback.answer()
        await protected.show(callback, bot, session, cs.delivery_confirm(state, draft))
        return
    if data.act == InputAct.BACK:
        state = await services.inputs.save(session, state, step=1, focused=True)
        await session.commit()
        await callback.answer()
        await protected.show(callback, bot, session, cs.delivery(state, draft))
        return
    if data.act == InputAct.SEND and state.step == 2:
        outcome = await services.cases.deliver(session, member, request_id, heartbeat.now_utc())
        if isinstance(outcome, cases_service.DeliveryDraft):
            await callback.answer(fa.DELIVERY_NOTE_NEEDED_TOAST)
            return
        await _finish(
            callback, bot, session, services, member, state, outcome, fa.DELIVERY_DONE_STAFF
        )
        return
    await callback.answer(fa.STAFF_STALE_TOAST)
    await protected.show(callback, bot, session, cs.delivery(state, draft))


async def _ticket_answer_text(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    text: str,
) -> None:
    chat = message.chat.id
    answer = text.strip()
    if len(answer) < support_service.MIN_STAFF_TEXT:
        error = fa.TEXT_TOO_SHORT.format(min=fa_digits(support_service.MIN_STAFF_TEXT))
    elif len(answer) > support_service.MAX_TEXT:
        error = fa.TEXT_TOO_LONG.format(max=fa_digits(support_service.MAX_TEXT))
    else:
        state = await services.inputs.save(
            session, state, step=2, data={"text": answer}, focused=False
        )
        await session.commit()
        await protected.send(bot, session, chat, *ss.answer_confirm(state.id, answer))
        return
    prompt, markup = ss.answer_prompt(state.id)
    await protected.send(bot, session, chat, error + "\n\n" + prompt, markup)


async def _ticket_answer_button(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    state: InputState,
    data: InputButton,
) -> None:
    ticket_id = state.target_id or 0
    if data.act == InputAct.REWRITE:
        state = await services.inputs.save(session, state, step=1, focused=True)
        await session.commit()
        await callback.answer()
        await protected.show(callback, bot, session, ss.answer_prompt(state.id))
        return
    if data.act != InputAct.SEND or state.step != 2:
        await _show_ticket(
            callback, bot, session, services, member, ticket_id, fa.STAFF_STALE_TOAST
        )
        return
    outcome = await services.support.answer(session, member, ticket_id, state.data.get("text", ""))
    current = await services.inputs.owned(session, member.user_id, state.id)
    if current is not None and not isinstance(outcome, support_service.Closed):
        await services.inputs.remove(session, current)
    await session.commit()
    if isinstance(outcome, support_service.Sent):
        await callback.answer()
        await protected.show(callback, bot, session, cs.done(fa.TICKET_ANSWER_SENT))
        view = await services.support.staff_view(session, member, ticket_id)
        if view is not None:
            rendered = ss.staff_ticket(view, member)
            await protected.send(bot, session, callback.from_user.id, *rendered)
    elif isinstance(outcome, support_service.Closed):
        await _show_ticket(
            callback, bot, session, services, member, ticket_id, fa.TICKET_CLOSED_STAFF_TOAST
        )
    else:
        await callback.answer(fa.STAFF_NOT_FOUND_TOAST)


async def _show_ticket(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    ticket_id: int,
    toast: str | None = None,
) -> None:
    view = await services.support.staff_view(session, member, ticket_id)
    await callback.answer(toast)
    if view is None:
        await protected.show(callback, bot, session, await home_screen(session, member, services))
        return
    await protected.show(callback, bot, session, ss.staff_ticket(view, member))


SLICE4_TEXT: dict[str, TextHandler] = {
    inputs.AGREEMENT: _agreement_text,
    inputs.PAYMENT: _payment_text,
    inputs.DELIVERY: _delivery_text,
    inputs.TICKET_ANSWER: _ticket_answer_text,
}
SLICE4_BUTTONS: dict[str, ButtonHandler] = {
    inputs.AGREEMENT: _agreement_button,
    inputs.PAYMENT: _payment_button,
    inputs.DELIVERY: _delivery_button,
    inputs.TICKET_ANSWER: _ticket_answer_button,
}


def build_router() -> Router:
    router = Router(name="inputs")
    router.callback_query.register(on_button, InputButton.filter())
    router.message.register(on_text, F.text, focused_input)
    router.message.register(on_other, focused_input)
    return router
