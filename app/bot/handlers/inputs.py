"""Typed input outside the request form, and its `in:` buttons: the staff question (ک۶-ک۸),
the quote steps (ک۹-ک۱۳), the tracking-code search (ک۱۷-ک۱۸) and the customer's answer
(م۲-م۵)."""

import asyncio
import logging
from typing import Any

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import case_screens as cs
from app.bot import downloads, protected, screens
from app.bot import form_screens as fs
from app.bot import keyboards as kb
from app.bot.callbacks import InputAct, InputButton
from app.bot.handlers import fallback
from app.bot.handlers.staff import announce_done, home_screen
from app.models import StaffMember, User
from app.persian import fa_digits, parse_amount
from app.services import cases as cases_service
from app.services import customer_cases as cc
from app.services import heartbeat, inputs, my_requests
from app.services import staff as staff_service
from app.services.container import AppServices
from app.services.inputs import InputState
from app.texts import fa

logger = logging.getLogger(__name__)

STAFF_KINDS = (inputs.QUESTION, inputs.QUOTE, inputs.SEARCH)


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
    member = await _staff_member(session, services, state)
    if member is None:
        await fallback.unknown_text(message)
        return
    send = message.chat.id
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
    if input_state.kind in STAFF_KINDS:
        # Staff inputs take text only; nothing is downloaded.
        await message.answer(fa.INPUT_EXPECTS_TEXT)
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
    member = await _staff_member(session, services, state)
    if member is None or state.kind not in (inputs.QUESTION, inputs.QUOTE):
        await fallback.expired_button(callback, bot)
        return
    request_id = state.target_id or 0
    act = callback_data.act
    if act == InputAct.CANCEL:
        await services.inputs.remove(session, state)
        await session.commit()
        await _show_case(callback, bot, session, services, member, request_id)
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


def build_router() -> Router:
    router = Router(name="inputs")
    router.callback_query.register(on_button, InputButton.filter())
    router.message.register(on_text, F.text, focused_input)
    router.message.register(on_other, focused_input)
    return router
