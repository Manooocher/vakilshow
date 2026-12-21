"""Staff panel: /staff and every `s:` button (docs/ux/flows.md, برش ۳, ک۱-ک۲۷; برش ۴,
ک۲۹-ک۴۵ and ت۱-ت۱۲).

Handlers only translate. Who may see and do what is decided in app.services (staff, cases,
lawyers), on every press: a button someone forged or kept gets the same checks as a fresh one.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import case_screens as cs
from app.bot import keyboards as kb
from app.bot import offline_copy, protected, screens
from app.bot import privacy_screens as ps
from app.bot import support_screens as ss
from app.bot.callbacks import Staff, StaffAct
from app.bot.handlers import fallback
from app.logging import log_event
from app.models import StaffMember, User
from app.services import cases as cases_service
from app.services import heartbeat, inputs, lawyers, notifications
from app.services import staff as staff_service
from app.services import support as support_service
from app.services.container import AppServices
from app.texts import fa

logger = logging.getLogger(__name__)

OWNER_ONLY = {
    StaffAct.TEAM,
    StaffAct.INVITE,
    StaffAct.MEMBER,
    StaffAct.DEACTIVATE,
    StaffAct.DEACTIVATE_YES,
    StaffAct.LAWYERS,
    StaffAct.PROVIDER,
    StaffAct.VERIFY,
    StaffAct.VERIFY_YES,
    StaffAct.REVOKE,
    StaffAct.REVOKE_YES,
    StaffAct.INVITE_LAWYER,
    StaffAct.SERVICE,
    StaffAct.ACTIVATE,
    StaffAct.DEACTIVATE_SERVICE,
    StaffAct.PRIVACY,
    StaffAct.BACKUP,
    StaffAct.ACCESS_LOG,
    StaffAct.CASE_ACCESS,
    StaffAct.OFFLINE_COPY,
}
EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}
STAFF_INPUTS = (
    inputs.QUESTION,
    inputs.QUOTE,
    inputs.SEARCH,
    inputs.AGREEMENT,
    inputs.PAYMENT,
    inputs.DELIVERY,
    inputs.TICKET_ANSWER,
)


@dataclass(frozen=True)
class Ctx:
    callback: CallbackQuery
    data: Staff
    bot: Bot
    session: AsyncSession
    member: StaffMember
    services: AppServices
    now: datetime


async def home_screen(
    session: AsyncSession, member: StaffMember, services: AppServices
) -> cs.Rendered:
    scope = await staff_service.case_scope(session, member)
    overview = None if scope == set() else await services.cases.overview(session, member)
    tickets = None
    if member.role in support_service.SEES_ALL or (member.role == "ADMIN" and overview is not None):
        tickets = await services.support.overview(session, member)
    telegram_ok = None
    if member.role == "OWNER":
        telegram_ok = await heartbeat.telegram_ok_at(session)
        await session.commit()
    return cs.staff_home(member, overview, telegram_ok, tickets)


async def on_staff_command(
    message: Message, bot: Bot, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    member = await staff_service.active(session, db_user.id)
    if member is None:
        # The panel's existence is not revealed: the same answer as any unknown text.
        log_event(logger, "staff.access_denied", user_id=db_user.id, via="command")
        await message.answer(fa.UNKNOWN_TEXT, reply_markup=kb.to_main_menu())
        return
    # Protected and deleted after 24 hours like a case, so the queues it leads to (edits of
    # this message) are protected too (verifier F15).
    text, markup = await home_screen(session, member, services)
    await protected.send(bot, session, message.chat.id, text, markup)


async def on_staff_button(
    callback: CallbackQuery,
    callback_data: Staff,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    member = await staff_service.active(session, db_user.id)
    await session.commit()
    if member is None:
        log_event(
            logger,
            "staff.access_denied",
            user_id=db_user.id,
            via="button",
            act=callback_data.act.value,
        )
        await fallback.expired_button(callback, bot)
        return
    if callback_data.act in OWNER_ONLY and member.role != "OWNER":
        log_event(
            logger,
            "staff.role_denied",
            staff_id=member.id,
            act=callback_data.act.value,
        )
        await callback.answer(fa.STAFF_ROLE_TOAST)
        return
    ctx = Ctx(callback, callback_data, bot, session, member, services, heartbeat.now_utc())
    await ACTIONS[callback_data.act](ctx)


async def _show(ctx: Ctx, rendered: cs.Rendered, toast: str | None = None) -> None:
    await ctx.callback.answer(toast)
    await protected.show(ctx.callback, ctx.bot, ctx.session, rendered)


async def _home(ctx: Ctx, toast: str | None = None) -> None:
    await _show(ctx, await home_screen(ctx.session, ctx.member, ctx.services), toast)


# Queue, case, documents, search
async def _queue(ctx: Ctx) -> None:
    if not staff_service.sees_cases(ctx.member):
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return
    overview = await ctx.services.cases.overview(ctx.session, ctx.member)
    category = ctx.data.val
    if category not in cases_service.QUEUES:
        await _show(ctx, cs.queue_menu(overview))
        return
    found = await ctx.services.cases.queue(ctx.session, ctx.member, category)
    count = len(found) if category == "closed" else overview.counts[category]
    await _show(ctx, cs.queue_list(category, count, found))


async def show_case(ctx: Ctx, request_id: int, *, new: bool, toast: str | None = None) -> None:
    view = await ctx.services.cases.view(ctx.session, ctx.member, request_id)
    if view is None:
        await ctx.callback.answer(fa.STAFF_NOT_FOUND_TOAST)
        return
    if new:
        await ctx.callback.answer(toast)
        await protected.send(ctx.bot, ctx.session, ctx.callback.from_user.id, *cs.case(view))
    else:
        await _show(ctx, cs.case(view), toast)


async def _case(ctx: Ctx) -> None:
    await remove_input(ctx.session, ctx.services, ctx.member)
    await show_case(ctx, ctx.data.id, new=ctx.data.val != "e")


async def remove_input(session: AsyncSession, services: AppServices, member: StaffMember) -> None:
    """Leaving a staff input by a panel button discards what was typed (a result draft and
    its files stay on the case)."""
    state = await services.inputs.current(session, member.user_id, lock=True)
    if state is not None and state.kind in STAFF_INPUTS:
        await services.inputs.remove(session, state)
    await session.commit()


async def _document(ctx: Ctx) -> None:
    found = await ctx.services.cases.document(ctx.session, ctx.member, ctx.data.id)
    if found is None:
        await ctx.callback.answer(fa.STAFF_NOT_FOUND_TOAST)
        return
    attachment, request, number = found
    data = await ctx.services.documents.read(attachment)
    if data is None:
        await ctx.services.cases.log_view(ctx.session, ctx.member, attachment.id, "failed")
        await ctx.callback.answer(fa.DOC_MISSING_TOAST)
        return
    filename = f"{request.tracking_code}-{number}.{EXTENSIONS.get(attachment.mime_type, 'bin')}"
    try:
        sent = await ctx.bot.send_document(
            ctx.callback.from_user.id,
            BufferedInputFile(data, filename=filename),
            caption=cs.document_caption(number, request.tracking_code),
            protect_content=True,
        )
    except TelegramAPIError as exc:
        log_event(
            logger,
            "document.send_failed",
            level=logging.WARNING,
            attachment_id=attachment.id,
            error=type(exc).__name__,
        )
        await ctx.services.cases.log_view(ctx.session, ctx.member, attachment.id, "failed")
        await ctx.callback.answer(fa.DOC_VIEW_FAILED_TOAST)
        return
    await ctx.services.cases.log_view(ctx.session, ctx.member, attachment.id, "sent")
    await notifications.record_protected_message(
        ctx.session, ctx.callback.from_user.id, sent.message_id, ctx.now
    )
    await ctx.callback.answer()


async def _search(ctx: Ctx) -> None:
    if not staff_service.sees_cases(ctx.member) and ctx.member.role != "OPERATOR":
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return
    await ctx.services.inputs.start(ctx.session, ctx.member.user_id, inputs.SEARCH, None)
    await ctx.session.commit()
    await _show(ctx, cs.search_prompt())


# Actions on a case
async def _refused(ctx: Ctx, outcome: object, request_id: int) -> bool:
    """Answer a refusal from the case service. True if there was one."""
    if isinstance(outcome, cases_service.NotFound):
        await ctx.callback.answer(fa.STAFF_NOT_FOUND_TOAST)
        return True
    if isinstance(outcome, cases_service.Denied):
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return True
    if isinstance(outcome, cases_service.Stale):
        await show_case(ctx, request_id, new=False, toast=fa.STAFF_STALE_TOAST)
        return True
    return False


async def _ask(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "ask")
    if await _refused(ctx, outcome, ctx.data.id):
        return
    state = await ctx.services.inputs.start(
        ctx.session, ctx.member.user_id, inputs.QUESTION, ctx.data.id
    )
    state = await ctx.services.inputs.save(ctx.session, state, step=1, data={})
    await ctx.session.commit()
    await _show(ctx, cs.ask_prompt(state))


async def _quote(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "quote")
    if await _refused(ctx, outcome, ctx.data.id):
        return
    state = await ctx.services.inputs.start(
        ctx.session, ctx.member.user_id, inputs.QUOTE, ctx.data.id
    )
    state = await ctx.services.inputs.save(ctx.session, state, step=1, data={})
    await ctx.session.commit()
    await _show(ctx, cs.quote_step(state, ctx.now))


async def _reject(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "reject")
    if await _refused(ctx, outcome, ctx.data.id):
        return
    await _show(ctx, cs.reject_reasons(ctx.data.id))


async def _reject_reason(ctx: Ctx) -> None:
    if ctx.data.val not in cases_service.REJECT_REASONS:
        await show_case(ctx, ctx.data.id, new=False, toast=fa.STAFF_STALE_TOAST)
        return
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "reject")
    if await _refused(ctx, outcome, ctx.data.id):
        return
    await _show(ctx, cs.reject_confirm(ctx.data.id, ctx.data.val))


async def _reject_yes(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.reject(ctx.session, ctx.member, ctx.data.id, ctx.data.val)
    if await _refused(ctx, outcome, ctx.data.id):
        return
    await announce_done(
        ctx.callback,
        ctx.bot,
        ctx.session,
        ctx.services,
        ctx.member,
        fa.REJECT_DONE_STAFF,
        ctx.data.id,
    )


async def announce_done(
    callback: CallbackQuery,
    bot: Bot,
    session: AsyncSession,
    services: AppServices,
    member: StaffMember,
    text: str,
    request_id: int,
) -> None:
    """After a change: this message says what was done, and the fresh case arrives as a new
    protected message."""
    await callback.answer()
    await protected.show(callback, bot, session, cs.done(text))
    view = await services.cases.view(session, member, request_id)
    if view is not None:
        await protected.send(bot, session, callback.from_user.id, *cs.case(view))


# OWNER: team
async def _team(ctx: Ctx, toast: str | None = None) -> None:
    await _show(ctx, cs.team(await staff_service.team(ctx.session, ctx.member)), toast)


async def _invite(ctx: Ctx) -> None:
    role = cs.INVITE_ROLES.get(ctx.data.val)
    invite = (
        None
        if role is None
        else await staff_service.create_invite(ctx.session, ctx.member, role, ctx.now)
    )
    if invite is None:
        await _team(ctx, fa.STAFF_STALE_TOAST)
        return
    me = await ctx.bot.me()
    link = cs.invite_link(me.username or "", invite)
    # Not protected: the OWNER has to pass the link on.
    await ctx.callback.answer()
    await screens.show(
        ctx.callback,
        ctx.bot,
        cs.invite_created(link, invite, cs.staff_button(fa.BTN_BACK, StaffAct.TEAM)),
    )


async def _member(ctx: Ctx) -> None:
    view = await staff_service.member(ctx.session, ctx.member, ctx.data.id)
    await ctx.session.commit()
    if view is None:
        await _team(ctx, fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, cs.member(view))


async def _deactivate(ctx: Ctx) -> None:
    await _show(ctx, cs.deactivate_confirm(ctx.data.id))


async def _deactivate_yes(ctx: Ctx) -> None:
    done = await staff_service.deactivate(ctx.session, ctx.member, ctx.data.id, ctx.now)
    await _team(ctx, fa.STAFF_DEACTIVATED_TOAST if done else fa.STAFF_STALE_TOAST)


# OWNER: lawyers and services
async def _lawyers(ctx: Ctx, toast: str | None = None) -> None:
    services, providers = await lawyers.overview(ctx.session, ctx.member, ctx.now)
    await _show(ctx, cs.lawyers_home(services, providers), toast)


async def _provider(ctx: Ctx, provider_id: int | None = None, toast: str | None = None) -> None:
    view = await lawyers.provider_detail(
        ctx.session, ctx.member, ctx.data.id if provider_id is None else provider_id, ctx.now
    )
    if view is None:
        await _lawyers(ctx, fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, cs.provider(view), toast)


async def _licence_confirm(
    ctx: Ctx, status: str, render: Callable[[lawyers.ProviderView], cs.Rendered]
) -> None:
    view = await lawyers.provider_of_licence(ctx.session, ctx.member, ctx.data.id, ctx.now)
    if view is None or view.licence is None or view.licence.status != status:
        await _lawyers(ctx, fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, render(view))


async def _verify(ctx: Ctx) -> None:
    await _licence_confirm(ctx, "pending", cs.verify_confirm)


async def _revoke(ctx: Ctx) -> None:
    await _licence_confirm(ctx, "verified", cs.revoke_confirm)


async def _licence_change(ctx: Ctx, change: str) -> None:
    before = await lawyers.provider_of_licence(ctx.session, ctx.member, ctx.data.id, ctx.now)
    await ctx.session.commit()
    if change == "verify":
        result = await lawyers.verify_licence(ctx.session, ctx.member, ctx.data.id, ctx.now)
        ok = fa.LICENCE_VERIFIED_TOAST
    else:
        result = await lawyers.revoke_licence(ctx.session, ctx.member, ctx.data.id, ctx.now)
        ok = fa.LICENCE_REVOKED_TOAST
    toast = {
        "ok": ok,
        "expired": fa.VERIFY_EXPIRED_TOAST,
        "denied": fa.STAFF_ROLE_TOAST,
    }.get(result, fa.STAFF_STALE_TOAST)
    if before is None:
        await _lawyers(ctx, toast)
        return
    await _provider(ctx, before.provider.id, toast)


async def _verify_yes(ctx: Ctx) -> None:
    await _licence_change(ctx, "verify")


async def _revoke_yes(ctx: Ctx) -> None:
    await _licence_change(ctx, "revoke")


async def _invite_lawyer(ctx: Ctx) -> None:
    invite = await staff_service.create_invite(
        ctx.session, ctx.member, "ADMIN", ctx.now, provider_id=ctx.data.id
    )
    if invite is None:
        await _provider(ctx, toast=fa.STAFF_STALE_TOAST)
        return
    me = await ctx.bot.me()
    link = cs.invite_link(me.username or "", invite)
    await ctx.callback.answer()
    await screens.show(
        ctx.callback,
        ctx.bot,
        cs.invite_created(
            link, invite, cs.staff_button(fa.BTN_BACK, StaffAct.PROVIDER, ctx.data.id)
        ),
    )


async def _service(ctx: Ctx, toast: str | None = None) -> None:
    view = await lawyers.service_detail(ctx.session, ctx.member, ctx.data.id, ctx.now)
    if view is None:
        await _lawyers(ctx, fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, cs.service(view), toast)


async def _activate(ctx: Ctx) -> None:
    result = await lawyers.activate_service(ctx.session, ctx.member, ctx.data.id, ctx.now)
    toast = {
        "ok": fa.SERVICE_ACTIVATED_TOAST,
        "gate": fa.GATE_BLOCKED_TOAST,
        "denied": fa.STAFF_ROLE_TOAST,
    }.get(result, fa.STAFF_STALE_TOAST)
    await _service(ctx, toast)


async def _deactivate_service(ctx: Ctx) -> None:
    result = await lawyers.deactivate_service(ctx.session, ctx.member, ctx.data.id)
    toast = fa.SERVICE_DEACTIVATED_TOAST if result == "ok" else fa.STAFF_STALE_TOAST
    await _service(ctx, toast)


# Slice 4: agreement, payment, result, close, stop
async def _start_input(ctx: Ctx, action: str, kind: str) -> inputs.InputState | None:
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, action)
    if await _refused(ctx, outcome, ctx.data.id):
        return None
    state = await ctx.services.inputs.start(ctx.session, ctx.member.user_id, kind, ctx.data.id)
    state = await ctx.services.inputs.save(ctx.session, state, step=1, data={}, focused=True)
    await ctx.session.commit()
    return state


async def _agreement(ctx: Ctx) -> None:
    state = await _start_input(ctx, "agreement", inputs.AGREEMENT)
    if state is not None:
        await _show(ctx, cs.agreement_step(state))


async def _payment(ctx: Ctx) -> None:
    state = await _start_input(ctx, "payment", inputs.PAYMENT)
    if state is not None:
        await _show(ctx, cs.payment_step(state))


async def _deliver(ctx: Ctx) -> None:
    draft = await ctx.services.cases.delivery_draft(ctx.session, ctx.member, ctx.data.id)
    if await _refused(ctx, draft, ctx.data.id) or not isinstance(
        draft, cases_service.DeliveryDraft
    ):
        return
    state = await ctx.services.inputs.start(
        ctx.session, ctx.member.user_id, inputs.DELIVERY, ctx.data.id
    )
    state = await ctx.services.inputs.save(ctx.session, state, step=1, focused=True)
    await ctx.session.commit()
    await _show(ctx, cs.delivery(state, draft))


async def _close(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "close")
    if not await _refused(ctx, outcome, ctx.data.id):
        await _show(ctx, cs.close_confirm(ctx.data.id))


async def _close_yes(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.close(ctx.session, ctx.member, ctx.data.id)
    if not await _refused(ctx, outcome, ctx.data.id):
        await _done(ctx, fa.CLOSE_DONE_STAFF)


async def _stop(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "stop")
    if not await _refused(ctx, outcome, ctx.data.id):
        await _show(ctx, cs.stop_reasons(ctx.data.id))


async def _stop_reason(ctx: Ctx) -> None:
    if ctx.data.val not in cases_service.STOP_REASONS:
        await show_case(ctx, ctx.data.id, new=False, toast=fa.STAFF_STALE_TOAST)
        return
    outcome = await ctx.services.cases.check(ctx.session, ctx.member, ctx.data.id, "stop")
    if not await _refused(ctx, outcome, ctx.data.id):
        await _show(ctx, cs.stop_confirm(ctx.data.id, ctx.data.val))


async def _stop_yes(ctx: Ctx) -> None:
    outcome = await ctx.services.cases.stop(ctx.session, ctx.member, ctx.data.id, ctx.data.val)
    if not await _refused(ctx, outcome, ctx.data.id):
        await _done(ctx, fa.STOP_DONE_STAFF)


async def _done(ctx: Ctx, text: str) -> None:
    await announce_done(
        ctx.callback, ctx.bot, ctx.session, ctx.services, ctx.member, text, ctx.data.id
    )


# Slice 4: support tickets
async def _support(ctx: Ctx) -> None:
    await remove_input(ctx.session, ctx.services, ctx.member)
    if not ctx.services.support.sees_tickets(ctx.member):
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return
    overview = await ctx.services.support.overview(ctx.session, ctx.member)
    name = ctx.data.val
    if name not in support_service.STAFF_QUEUES:
        await _show(ctx, ss.staff_menu(overview))
        return
    found = await ctx.services.support.queue(ctx.session, ctx.member, name)
    count = {"open": overview.open, "answered": overview.answered, "mine": overview.mine}
    await _show(ctx, ss.staff_list(name, count.get(name, len(found)), found))


async def show_ticket(ctx: Ctx, ticket_id: int, *, new: bool, toast: str | None = None) -> None:
    view = await ctx.services.support.staff_view(ctx.session, ctx.member, ticket_id)
    if view is None:
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
        return
    rendered = ss.staff_ticket(view, ctx.member)
    if new:
        await ctx.callback.answer(toast)
        await protected.send(ctx.bot, ctx.session, ctx.callback.from_user.id, *rendered)
    else:
        await _show(ctx, rendered, toast)


async def _ticket(ctx: Ctx) -> None:
    await remove_input(ctx.session, ctx.services, ctx.member)
    await show_ticket(ctx, ctx.data.id, new=ctx.data.val != "e")


async def _ticket_file(ctx: Ctx) -> None:
    found = await ctx.services.support.file(ctx.session, ctx.member, ctx.data.id)
    if found is None:
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
        return
    attachment, ticket, number = found
    data = await ctx.services.documents.read(attachment)
    if data is None:
        await ctx.services.support.log_view(ctx.session, ctx.member, attachment.id, "failed")
        await ctx.callback.answer(fa.DOC_MISSING_TOAST)
        return
    filename = f"{ticket.ticket_code}-{number}.{EXTENSIONS.get(attachment.mime_type, 'bin')}"
    try:
        sent = await ctx.bot.send_document(
            ctx.callback.from_user.id,
            BufferedInputFile(data, filename=filename),
            caption=ss.file_caption(number, ticket.ticket_code),
            protect_content=True,
        )
    except TelegramAPIError as exc:
        log_event(
            logger,
            "document.send_failed",
            level=logging.WARNING,
            attachment_id=attachment.id,
            error=type(exc).__name__,
        )
        await ctx.services.support.log_view(ctx.session, ctx.member, attachment.id, "failed")
        await ctx.callback.answer(fa.DOC_VIEW_FAILED_TOAST)
        return
    await ctx.services.support.log_view(ctx.session, ctx.member, attachment.id, "sent")
    await notifications.record_protected_message(
        ctx.session, ctx.callback.from_user.id, sent.message_id, ctx.now
    )
    await ctx.callback.answer()


async def _ticket_reply(ctx: Ctx) -> None:
    outcome = await ctx.services.support.start_answer(ctx.session, ctx.member, ctx.data.id)
    if isinstance(outcome, support_service.NotFound):
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
    elif isinstance(outcome, support_service.Closed):
        await show_ticket(ctx, ctx.data.id, new=False, toast=fa.TICKET_CLOSED_STAFF_TOAST)
    else:
        await _show(ctx, ss.answer_prompt(outcome.id))


async def _ticket_take(ctx: Ctx) -> None:
    outcome = await ctx.services.support.take(ctx.session, ctx.member, ctx.data.id)
    if isinstance(outcome, support_service.NotFound):
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
        return
    toast = fa.TICKET_TAKEN_TOAST if isinstance(outcome, support_service.Sent) else None
    await show_ticket(ctx, ctx.data.id, new=False, toast=toast or fa.STAFF_STALE_TOAST)


async def _ticket_refer(ctx: Ctx) -> None:
    view = await ctx.services.support.staff_view(ctx.session, ctx.member, ctx.data.id)
    if view is None:
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
        return
    if not view.can_refer or view.request_code is None:
        await ctx.callback.answer(fa.TICKET_REFER_IMPOSSIBLE_TOAST)
        return
    await _show(ctx, ss.refer_confirm(ctx.data.id, view.request_code))


async def _ticket_refer_yes(ctx: Ctx) -> None:
    outcome = await ctx.services.support.refer(ctx.session, ctx.member, ctx.data.id)
    if isinstance(outcome, support_service.NotFound):
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
    elif isinstance(outcome, support_service.Impossible):
        await ctx.callback.answer(fa.TICKET_REFER_IMPOSSIBLE_TOAST)
    else:
        await show_ticket(ctx, ctx.data.id, new=False, toast=fa.TICKET_REFERRED_TOAST)


async def _ticket_close(ctx: Ctx) -> None:
    view = await ctx.services.support.staff_view(ctx.session, ctx.member, ctx.data.id)
    if view is None:
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
        return
    if view.ticket.status == "closed":
        await _show(ctx, ss.staff_ticket(view, ctx.member), fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, ss.staff_close_confirm(ctx.data.id))


async def _ticket_close_yes(ctx: Ctx) -> None:
    outcome = await ctx.services.support.close(ctx.session, ctx.member, ctx.data.id, ctx.now)
    if isinstance(outcome, support_service.NotFound):
        await ctx.callback.answer(fa.TICKET_NOT_FOUND_STAFF_TOAST)
        return
    toast = fa.TICKET_CLOSED_TOAST if isinstance(outcome, support_service.Sent) else None
    await show_ticket(ctx, ctx.data.id, new=False, toast=toast or fa.STAFF_STALE_TOAST)


# Privacy panel, access log, offline copy (ک۴۶-ک۵۰; OWNER only, checked above and again in
# the service)
async def _privacy(ctx: Ctx) -> None:
    view = await ctx.services.privacy.panel(ctx.session, ctx.member)
    if view is None:
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return
    await _show(ctx, ps.panel(view))


async def _backup(ctx: Ctx) -> None:
    view = await ctx.services.backups.panel(ctx.session, ctx.member)
    if view is None:
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return
    await _show(ctx, ps.backup_panel(view))


async def _access_log(ctx: Ctx) -> None:
    rows = await ctx.services.privacy.access_log(ctx.session, ctx.member)
    if rows is None:
        await ctx.callback.answer(fa.STAFF_ROLE_TOAST)
        return
    await _show(ctx, ps.access_log(rows))


async def _case_access(ctx: Ctx) -> None:
    code = await ctx.services.privacy.case_code(ctx.session, ctx.member, ctx.data.id)
    rows = await ctx.services.privacy.access_log(ctx.session, ctx.member, ctx.data.id)
    if code is None or rows is None:
        await ctx.callback.answer(fa.STAFF_NOT_FOUND_TOAST)
        return
    await _show(ctx, ps.case_access(code, ctx.data.id, rows))


async def _offline_copy(ctx: Ctx) -> None:
    privacy = ctx.services.privacy
    password = privacy.offline_password
    if password is None:
        await ctx.callback.answer(fa.OFFLINE_COPY_UNSET_TOAST)
        return
    rows = await privacy.open_cases(ctx.session, ctx.member)
    if rows is None:
        await ctx.callback.answer(fa.STAFF_NOT_FOUND_TOAST)
        return
    page = await asyncio.to_thread(offline_copy.render, rows, password, ctx.now)
    sent = True
    try:
        # Not protected: the OWNER must be able to save it (flows.md, ک۴۹).
        await ctx.bot.send_document(
            ctx.callback.from_user.id,
            BufferedInputFile(page, filename=offline_copy.filename(ctx.now)),
            caption=ps.offline_caption(ctx.now, len(rows), daily=False),
        )
    except TelegramAPIError as exc:
        sent = False
        log_event(
            logger, "offline_copy.send_failed", level=logging.WARNING, error=type(exc).__name__
        )
    await privacy.record_offline_copy(
        ctx.session,
        trigger="owner",
        staff_id=ctx.member.id,
        open_count=len(rows),
        digest=await asyncio.to_thread(offline_copy.digest, rows, password),
        sent=sent,
    )
    await ctx.callback.answer(fa.OFFLINE_COPY_SENT_TOAST if sent else fa.OFFLINE_COPY_FAILED_TOAST)


ACTIONS = {
    StaffAct.HOME: _home,
    StaffAct.QUEUE: _queue,
    StaffAct.CASE: _case,
    StaffAct.DOC: _document,
    StaffAct.ASK: _ask,
    StaffAct.QUOTE: _quote,
    StaffAct.REJECT: _reject,
    StaffAct.REJECT_REASON: _reject_reason,
    StaffAct.REJECT_YES: _reject_yes,
    StaffAct.SEARCH: _search,
    StaffAct.TEAM: _team,
    StaffAct.INVITE: _invite,
    StaffAct.MEMBER: _member,
    StaffAct.DEACTIVATE: _deactivate,
    StaffAct.DEACTIVATE_YES: _deactivate_yes,
    StaffAct.LAWYERS: _lawyers,
    StaffAct.PROVIDER: _provider,
    StaffAct.VERIFY: _verify,
    StaffAct.VERIFY_YES: _verify_yes,
    StaffAct.REVOKE: _revoke,
    StaffAct.REVOKE_YES: _revoke_yes,
    StaffAct.INVITE_LAWYER: _invite_lawyer,
    StaffAct.SERVICE: _service,
    StaffAct.ACTIVATE: _activate,
    StaffAct.DEACTIVATE_SERVICE: _deactivate_service,
    StaffAct.AGREEMENT: _agreement,
    StaffAct.PAYMENT: _payment,
    StaffAct.DELIVER: _deliver,
    StaffAct.CLOSE: _close,
    StaffAct.CLOSE_YES: _close_yes,
    StaffAct.STOP: _stop,
    StaffAct.STOP_REASON: _stop_reason,
    StaffAct.STOP_YES: _stop_yes,
    StaffAct.SUPPORT: _support,
    StaffAct.TICKET: _ticket,
    StaffAct.TICKET_FILE: _ticket_file,
    StaffAct.TICKET_REPLY: _ticket_reply,
    StaffAct.TICKET_TAKE: _ticket_take,
    StaffAct.TICKET_REFER: _ticket_refer,
    StaffAct.TICKET_REFER_YES: _ticket_refer_yes,
    StaffAct.TICKET_CLOSE: _ticket_close,
    StaffAct.TICKET_CLOSE_YES: _ticket_close_yes,
    StaffAct.PRIVACY: _privacy,
    StaffAct.BACKUP: _backup,
    StaffAct.ACCESS_LOG: _access_log,
    StaffAct.CASE_ACCESS: _case_access,
    StaffAct.OFFLINE_COPY: _offline_copy,
}


def build_router() -> Router:
    router = Router(name="staff")
    router.message.register(on_staff_command, Command("staff"))
    router.callback_query.register(on_staff_button, Staff.filter())
    return router
