"""Request form: buttons, typed description and uploaded documents (docs/ux/flows.md, D1-D18).

Handlers translate Telegram to calls on app.services.intake.Intake and its outcomes back to
screens. Rules, ownership checks and transactions are in the service.
"""

import asyncio
import io
import logging
from typing import Any

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import form_screens as fs
from app.bot import screens
from app.bot.callbacks import Form, FormAction, Nav, Screen, StartForm
from app.logging import log_event
from app.models import User
from app.persian import fa_digits
from app.services import heartbeat, uploads
from app.services.intake import (
    Closed,
    Discarded,
    DraftView,
    Gone,
    Intake,
    Intro,
    Rejected,
    ServiceClosed,
    Shown,
    Stale,
    Step,
    Submitted,
)
from app.texts import fa

logger = logging.getLogger(__name__)

DOWNLOAD_TIMEOUT = 60

type Outcome = Shown | Stale | Gone | Intro | Rejected | ServiceClosed | Submitted | Closed


async def entry(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, intake: Intake
) -> None:
    """«درخواست بررسی قرارداد» from the main menu (D1-D3)."""
    await callback.answer()
    outcome = await intake.entry(session, db_user.id, heartbeat.now_utc())
    if isinstance(outcome, Closed):
        rendered = fs.closed()
    elif isinstance(outcome, Intro):
        rendered = fs.intro(outcome.service)
    else:
        rendered = fs.draft_found(outcome.view)
    await screens.show(callback, bot, rendered)


async def start_form(
    callback: CallbackQuery,
    callback_data: StartForm,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
) -> None:
    outcome = await intake.start(session, db_user.id, callback_data.service_id, heartbeat.now_utc())
    await _render(callback, bot, outcome, session, db_user, intake)


async def form_button(
    callback: CallbackQuery,
    callback_data: Form,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
) -> None:
    uid, did, step = db_user.id, callback_data.draft_id, callback_data.step
    now = heartbeat.now_utc()
    match callback_data.action:
        case FormAction.CHOOSE:
            outcome: Outcome = await intake.choose(session, uid, did, step, callback_data.value)
            if isinstance(outcome, Shown) and outcome.view.deadline_blocked:
                await callback.answer()
                await screens.show(callback, bot, fs.deadline_blocked(outcome.view))
                return
        case FormAction.NEXT:
            outcome = await intake.advance(session, uid, did, step)
        case FormAction.BACK:
            outcome = await intake.back(session, uid, did, step)
        case FormAction.SHOW | FormAction.RESUME | FormAction.CANCEL_NO:
            outcome = await intake.resume(session, uid, did, now)
        case FormAction.MENU:
            await intake.leave(session, uid, did)
            await callback.answer()
            await screens.show(callback, bot, fs.menu_draft_kept())
            return
        case FormAction.CANCEL | FormAction.RESTART:
            await _ask_before_discarding(callback, bot, session, db_user, intake, callback_data)
            return
        case FormAction.CANCEL_YES:
            await _discard(callback, bot, session, db_user, intake, did)
            return
        case FormAction.RESTART_YES:
            outcome = await intake.restart(session, uid, did, now)
        case FormAction.REMOVE:
            outcome = await _remove(session, db_user, intake, callback_data)
        case FormAction.SUBMIT:
            outcome = await intake.submit(session, uid, did, step, now)
    await _render(callback, bot, outcome, session, db_user, intake)


async def _ask_before_discarding(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
    data: Form,
) -> None:
    """Confirm only when answers or documents would be lost (CLAUDE.md)."""
    restart = data.action == FormAction.RESTART
    shown = await intake.show(session, db_user.id, data.draft_id)
    if isinstance(shown, Gone):
        await _render(callback, bot, shown, session, db_user, intake)
        return
    if shown.view.has_content:
        await callback.answer()
        await screens.show(callback, bot, fs.discard_confirm(shown.view, restart=restart))
    elif restart:
        await _render(
            callback,
            bot,
            await intake.restart(session, db_user.id, data.draft_id, heartbeat.now_utc()),
            session,
            db_user,
            intake,
        )
    else:
        await _discard(callback, bot, session, db_user, intake, data.draft_id)


async def _discard(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
    draft_id: int,
) -> None:
    outcome = await intake.discard(session, db_user.id, draft_id)
    if isinstance(outcome, Discarded):
        await callback.answer()
        await screens.show(callback, bot, fs.discarded())
    else:
        await _render(callback, bot, outcome, session, db_user, intake)


async def _remove(
    session: AsyncSession, db_user: User, intake: Intake, data: Form
) -> Shown | Stale | Gone:
    if not data.value.isdigit() or not 1 <= int(data.value) < 2**63:
        return await _stale(session, db_user, intake, data.draft_id)
    outcome = await intake.remove_document(
        session, db_user.id, data.draft_id, data.step, int(data.value)
    )
    return outcome


async def _stale(
    session: AsyncSession, db_user: User, intake: Intake, draft_id: int
) -> Stale | Gone:
    shown = await intake.show(session, db_user.id, draft_id)
    return shown if isinstance(shown, Gone) else Stale(shown.view)


async def _render(
    callback: CallbackQuery,
    bot: Bot,
    outcome: Outcome,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
) -> None:
    match outcome:
        case Gone():
            # The main menu is shown, so no form is open any more (a double tap on «شروع از
            # اول» may have opened a new draft meanwhile).
            await intake.unfocus(session, db_user.id)
            await callback.answer(fa.EXPIRED_BUTTON_TOAST)
            await screens.show(callback, bot, screens.home())
        case Closed():
            await callback.answer()
            await screens.show(callback, bot, fs.closed())
        case Intro(service=service):
            await callback.answer()
            await screens.show(callback, bot, fs.intro(service))
        case Stale(view=view):
            await callback.answer(fa.FORM_STALE_TOAST)
            await screens.show(callback, bot, fs.step(view))
        case Rejected(reason=reason, view=view):
            toast = (
                fa.DOCS_REQUIRED_TOAST
                if reason == "documents_required"
                else fa.FORM_INCOMPLETE_TOAST
            )
            await callback.answer(toast)
            await screens.show(callback, bot, fs.step(view))
        case ServiceClosed(view=view):
            await callback.answer()
            await screens.show(callback, bot, fs.service_closed_on_submit(view))
        case Submitted(request=request, first_time=True):
            await callback.answer()
            await _announce_submission(callback, bot, fs.submitted(request))
        case Submitted(request=request, first_time=False):
            # A repeated tap: the tracking code message was already sent.
            await callback.answer(fa.ALREADY_SUBMITTED_TOAST)
            await screens.show(callback, bot, fs.submitted(request))
        case Shown(view=view):
            await callback.answer()
            await screens.show(callback, bot, fs.step(view))


async def _announce_submission(
    callback: CallbackQuery, bot: Bot, rendered: tuple[str, InlineKeyboardMarkup]
) -> None:
    """The request is committed. The tracking code goes out as a new message first; only then
    does the review message become SUBMITTED_NOTE. If the new message cannot be sent, the
    code replaces the review message instead, so the person never sees a false «not done»."""
    text, markup = rendered
    try:
        await bot.send_message(callback.from_user.id, text, reply_markup=markup)
    except TelegramAPIError as exc:
        if isinstance(exc, TelegramForbiddenError):
            raise  # blocked the bot: the error handler records it
        log_event(logger, "request.code_message_failed", level=logging.WARNING)
        await screens.show(callback, bot, rendered)
        return
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(fa.SUBMITTED_NOTE, reply_markup=None)
        except TelegramAPIError:
            log_event(logger, "request.review_not_closed", level=logging.WARNING)


# Messages while the form is open


async def focused_draft(
    message: Message, session: AsyncSession, db_user: User, intake: Intake
) -> bool | dict[str, Any]:
    """Filter: the person is looking at a form screen, so what they send is an answer."""
    view = await intake.focused(session, db_user.id)
    return False if view is None else {"draft": view}


async def on_text(
    message: Message, session: AsyncSession, db_user: User, intake: Intake, draft: DraftView
) -> None:
    if draft.step == Step.DESCRIPTION:
        # The text is encrypted by the service and never logged.
        outcome = await intake.describe(session, db_user.id, draft.draft_id, message.text or "")
        if isinstance(outcome, Shown):
            text, markup = fs.documents(outcome.view)
            await message.answer(fa.DESCRIPTION_SAVED + "\n\n" + text, reply_markup=markup)
        elif isinstance(outcome, Rejected):
            await message.answer(
                fs.description_error(outcome.reason),
                reply_markup=fs.description_keyboard(outcome.view),
            )
        else:
            # The draft moved on while this text was waiting (two texts sent together, or
            # the same update twice). Answer for the step it is at now.
            current = await intake.focused(session, db_user.id)
            if current is None or current.step == Step.DESCRIPTION:
                await message.answer(fa.UNKNOWN_TEXT, reply_markup=screens.home()[1])
            else:
                await _wrong_text(message, current)
        return
    await _wrong_text(message, draft)


async def _wrong_text(message: Message, draft: DraftView) -> None:
    if draft.step == Step.DOCUMENTS:
        await message.answer(fa.EXPECTS_FILE, reply_markup=fs.documents(draft)[1])
        return
    await _use_buttons(message, draft)


async def _use_buttons(message: Message, draft: DraftView) -> None:
    text, markup = fs.step(draft)
    await message.answer(fa.USE_BUTTONS + "\n\n" + text, reply_markup=markup)


async def on_other_message(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
    draft: DraftView,
    download_slots: asyncio.Semaphore,
) -> None:
    """Files, photos and anything else while the form is open. Nothing is downloaded unless
    the form is at the documents step and the file passes the checks that need no download."""
    if draft.step == Step.DESCRIPTION:
        await message.answer(fa.EXPECTS_TEXT, reply_markup=fs.description_keyboard(draft))
        return
    if draft.step != Step.DOCUMENTS:
        await _use_buttons(message, draft)
        return

    if message.document is not None:
        file_id, unique_id = message.document.file_id, message.document.file_unique_id
        size, name = message.document.file_size, message.document.file_name
        claimed = uploads.type_from_name(name)
    elif message.photo:
        largest = message.photo[-1]
        file_id, unique_id, size, name = (
            largest.file_id,
            largest.file_unique_id,
            largest.file_size,
            None,
        )
        claimed = uploads.JPEG
    else:
        claimed = None
    if claimed is None:
        await _document_error(message, draft, "bad_type")
        return
    if uploads.too_big(size):
        await _document_error(message, draft, "too_big")
        return
    problem = await intake.can_accept_document(session, draft, unique_id)
    if problem is not None:
        await _document_error(message, draft, problem)
        return

    data = await _download(bot, file_id, download_slots)
    if isinstance(data, str):
        await _document_error(message, draft, data)
        return
    outcome = await intake.add_document(
        session,
        db_user.id,
        draft.draft_id,
        data=data,
        claimed_type=claimed,
        original_name=name,
        file_unique_id=unique_id,
    )
    if isinstance(outcome, Rejected):
        await _document_error(message, outcome.view, outcome.reason)
    elif isinstance(outcome, Shown):
        text, markup = fs.documents(outcome.view)
        head = fa.DOC_RECEIVED.format(n=fa_digits(len(outcome.view.documents)))
        if message.caption:
            head += "\n" + fa.DOC_CAPTION_IGNORED
        await message.answer(head + "\n\n" + text, reply_markup=markup)
    else:
        await message.answer(fa.NON_TEXT_MESSAGE, reply_markup=screens.home()[1])


async def _download(bot: Bot, file_id: str, slots: asyncio.Semaphore) -> bytes | str:
    """The file's bytes, kept in memory only, or an error reason."""
    async with slots:
        try:
            file = await bot.get_file(file_id)
            if uploads.too_big(file.file_size) or file.file_path is None:
                return "too_big"
            buffer = io.BytesIO()
            await bot.download_file(file.file_path, buffer, timeout=DOWNLOAD_TIMEOUT)
        except TelegramBadRequest as exc:
            log_event(
                logger, "attachment.download_failed", level=logging.WARNING, error="bad_request"
            )
            return "too_big" if "too big" in exc.message.lower() else "download_failed"
        except (TelegramAPIError, TimeoutError, OSError) as exc:
            log_event(
                logger,
                "attachment.download_failed",
                level=logging.WARNING,
                error=type(exc).__name__,
            )
            return "download_failed"
    return buffer.getvalue()


async def _document_error(message: Message, draft: DraftView, reason: str) -> None:
    await message.answer(fs.document_error(reason), reply_markup=fs.documents(draft)[1])


def build_router() -> Router:
    router = Router(name="request_form")
    router.callback_query.register(entry, Nav.filter(F.screen == Screen.REQUEST))
    router.callback_query.register(start_form, StartForm.filter())
    router.callback_query.register(form_button, Form.filter())
    router.message.register(on_text, F.text, focused_draft)
    router.message.register(on_other_message, focused_draft)
    return router
