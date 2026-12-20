"""Staff panel: /staff and every `s:` button (docs/ux/flows.md, برش ۳, ک۱-ک۲۷).

Handlers only translate. Who may see and do what is decided in app.services (staff, cases,
lawyers), on every press: a button someone forged or kept gets the same checks as a fresh one.
"""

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
from app.bot import protected, screens
from app.bot.callbacks import Staff, StaffAct
from app.bot.handlers import fallback
from app.logging import log_event
from app.models import StaffMember, User
from app.services import cases as cases_service
from app.services import heartbeat, inputs, lawyers, notifications
from app.services import staff as staff_service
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
}
EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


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
    telegram_ok = None
    if member.role == "OWNER":
        telegram_ok = await heartbeat.telegram_ok_at(session)
        await session.commit()
    return cs.staff_home(member, overview, telegram_ok)


async def on_staff_command(
    message: Message, session: AsyncSession, db_user: User, services: AppServices
) -> None:
    member = await staff_service.active(session, db_user.id)
    if member is None:
        # The panel's existence is not revealed: the same answer as any unknown text.
        log_event(logger, "staff.access_denied", user_id=db_user.id, via="command")
        await message.answer(fa.UNKNOWN_TEXT, reply_markup=kb.to_main_menu())
        return
    text, markup = await home_screen(session, member, services)
    await message.answer(text, reply_markup=markup)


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
    """Leaving a staff input (question, quote) by a case button discards what was typed."""
    state = await services.inputs.current(session, member.user_id, lock=True)
    if state is not None and state.kind in (inputs.QUESTION, inputs.QUOTE, inputs.SEARCH):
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
    if not staff_service.sees_cases(ctx.member):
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
    await _show(ctx, cs.team(await staff_service.team(ctx.session)), toast)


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
    view = await staff_service.member(ctx.session, ctx.data.id)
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
    services, providers = await lawyers.overview(ctx.session, ctx.now)
    await _show(ctx, cs.lawyers_home(services, providers), toast)


async def _provider(ctx: Ctx, provider_id: int | None = None, toast: str | None = None) -> None:
    view = await lawyers.provider_detail(
        ctx.session, ctx.data.id if provider_id is None else provider_id, ctx.now
    )
    if view is None:
        await _lawyers(ctx, fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, cs.provider(view), toast)


async def _licence_confirm(
    ctx: Ctx, status: str, render: Callable[[lawyers.ProviderView], cs.Rendered]
) -> None:
    view = await lawyers.provider_of_licence(ctx.session, ctx.data.id, ctx.now)
    if view is None or view.licence is None or view.licence.status != status:
        await _lawyers(ctx, fa.STAFF_STALE_TOAST)
        return
    await _show(ctx, render(view))


async def _verify(ctx: Ctx) -> None:
    await _licence_confirm(ctx, "pending", cs.verify_confirm)


async def _revoke(ctx: Ctx) -> None:
    await _licence_confirm(ctx, "verified", cs.revoke_confirm)


async def _licence_change(ctx: Ctx, change: str) -> None:
    before = await lawyers.provider_of_licence(ctx.session, ctx.data.id, ctx.now)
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
    view = await lawyers.service_detail(ctx.session, ctx.data.id, ctx.now)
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
}


def build_router() -> Router:
    router = Router(name="staff")
    router.message.register(on_staff_command, Command("staff"))
    router.callback_query.register(on_staff_button, Staff.filter())
    return router
