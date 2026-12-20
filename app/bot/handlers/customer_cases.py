"""The customer's side of a case: opening an answer (م۲), the offer (م۶-م۱۲) and the
optional phone number after accepting (م۸-م۱۰)."""

from aiogram import Bot, F, Router
from aiogram.types import (
    CallbackQuery,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import case_screens as cs
from app.bot import form_screens as fs
from app.bot import keyboards as kb
from app.bot import screens
from app.bot.callbacks import OfferAct, OfferButton, OpenAnswer
from app.models import User
from app.services import customer_cases as cc
from app.services import heartbeat, my_requests
from app.services.container import AppServices
from app.texts import fa


async def _not_found(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    """Someone else's id or a missing one: the same answer as in «درخواست‌های من» (D19)."""
    await callback.answer(fa.REQUEST_NOT_FOUND_TOAST)
    requests = await my_requests.list_for(session, db_user.id)
    draft = await services.intake.latest_draft(session, db_user.id)
    await screens.show(callback, bot, fs.my_requests(requests, draft))


async def _request_detail(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
    request_id: int,
    toast: str,
) -> None:
    detail = await my_requests.detail(session, db_user.id, request_id)
    if detail is None:
        await _not_found(callback, bot, session, db_user, services)
        return
    await callback.answer(toast)
    await screens.show(callback, bot, fs.request_detail(detail))


async def open_answer(
    callback: CallbackQuery,
    callback_data: OpenAnswer,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    outcome = await services.customer_cases.open_answer(session, db_user.id, callback_data.info_id)
    if isinstance(outcome, cc.AnswerView):
        await callback.answer()
        await screens.show(callback, bot, cs.answer(outcome))
    elif isinstance(outcome, cc.Closed):
        await _request_detail(
            callback, bot, session, db_user, services, outcome.request_id, fa.ANSWER_CLOSED_TOAST
        )
    else:
        await _not_found(callback, bot, session, db_user, services)


def phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=fa.BTN_SHARE_PHONE, request_contact=True)],
            [KeyboardButton(text=fa.BTN_NO_PHONE)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


async def offer_button(
    callback: CallbackQuery,
    callback_data: OfferButton,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    customer = services.customer_cases
    now = heartbeat.now_utc()
    quote_id = callback_data.quote_id
    act = callback_data.act
    outcome: cc.OfferView | cc.Accepted | cc.Declined | cc.Closed | cc.NotFound
    if act == OfferAct.ACCEPT_YES:
        outcome = await customer.accept(session, db_user.id, quote_id, now)
    elif act == OfferAct.DECLINE_YES:
        outcome = await customer.decline(session, db_user.id, quote_id, now)
    else:
        outcome = await customer.offer(session, db_user.id, quote_id, now)

    if isinstance(outcome, cc.NotFound):
        await _not_found(callback, bot, session, db_user, services)
        return
    if isinstance(outcome, cc.Closed):
        await _request_detail(
            callback, bot, session, db_user, services, outcome.request_id, fa.QUOTE_NOT_OPEN_TOAST
        )
        return
    await callback.answer()
    if isinstance(outcome, cc.Accepted):
        await screens.show(callback, bot, cs.accepted(outcome.request))
        await bot.send_message(callback.from_user.id, fa.PHONE_ASK, reply_markup=phone_keyboard())
    elif isinstance(outcome, cc.Declined):
        await screens.show(callback, bot, cs.declined(outcome.request))
    elif act == OfferAct.ACCEPT:
        await screens.show(callback, bot, cs.accept_confirm(quote_id))
    elif act == OfferAct.DECLINE:
        await screens.show(callback, bot, cs.decline_confirm(quote_id))
    else:
        await screens.show(callback, bot, cs.offer(outcome))


async def _after_phone(message: Message, text: str) -> None:
    await message.answer(text, reply_markup=ReplyKeyboardRemove())
    await message.answer(fa.MAIN_MENU, reply_markup=kb.main_menu())


async def on_contact(
    message: Message, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    contact = message.contact
    sender = message.from_user
    if contact is None or sender is None or contact.user_id != sender.id:
        # Only the person's own number, shared with the button, is accepted.
        await message.answer(fa.PHONE_NOT_OWN)
        return
    outcome = await services.customer_cases.save_phone(session, db_user.id, contact.phone_number)
    replies = {
        "saved": fa.PHONE_SAVED,
        "already": fa.PHONE_ALREADY_SAVED,
        "not_asked": fa.PHONE_NOT_ASKED,
    }
    await _after_phone(message, replies[outcome])


async def on_no_phone(
    message: Message, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    declined = await services.customer_cases.decline_phone(session, db_user.id)
    await _after_phone(message, fa.PHONE_DECLINED if declined else fa.PHONE_NOT_ASKED)


def build_router() -> Router:
    router = Router(name="customer_cases")
    router.callback_query.register(open_answer, OpenAnswer.filter())
    router.callback_query.register(offer_button, OfferButton.filter())
    router.message.register(on_contact, F.contact)
    router.message.register(on_no_phone, F.text == fa.BTN_NO_PHONE)
    return router
