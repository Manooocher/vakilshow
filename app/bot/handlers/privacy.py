"""Deletion of the person's data (docs/ux/flows.md, ح۲-ح۵). The privacy page (ح۱) is shown
by the navigation and start handlers."""

import logging

from aiogram import Bot, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import privacy_screens as ps
from app.bot import screens
from app.bot.callbacks import DeleteAct, DeleteData
from app.bot.handlers.support import announce
from app.logging import log_event
from app.models import User
from app.services import heartbeat
from app.services import privacy as privacy_service
from app.services.container import AppServices
from app.texts import fa

logger = logging.getLogger(__name__)


def _check_screen(
    check: privacy_service.StaffRefused | privacy_service.Blocked | privacy_service.Confirm,
) -> screens.Rendered:
    if isinstance(check, privacy_service.StaffRefused):
        return ps.delete_staff_refused()
    if isinstance(check, privacy_service.Blocked):
        return ps.delete_blocked(check)
    return ps.delete_confirm(check)


async def on_delete(
    callback: CallbackQuery,
    callback_data: DeleteData,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    services: AppServices,
) -> None:
    privacy = services.privacy
    if callback_data.act == DeleteAct.ASK:
        await callback.answer()
        await screens.show(callback, bot, _check_screen(await privacy.deletion(session, db_user)))
        return
    expected = privacy_service.Confirm(callback_data.uid, callback_data.n)
    outcome = await privacy.erase_person(session, db_user, expected, heartbeat.now_utc())
    if isinstance(outcome, privacy_service.Nothing):
        await callback.answer(fa.DELETE_NOTHING_TOAST)
        return
    if isinstance(outcome, privacy_service.Changed):
        await callback.answer(fa.DELETE_CHANGED_TOAST)
        await screens.show(callback, bot, ps.delete_confirm(outcome.confirm))
        return
    if not isinstance(outcome, privacy_service.Erased):
        await callback.answer()
        await screens.show(callback, bot, _check_screen(outcome))
        return
    await callback.answer()
    log_event(logger, "privacy.deletion_shown", user_id=db_user.id)
    await announce(callback, bot, ps.delete_done(outcome.cancelled), fa.DELETE_DONE_NOTE)


def build_router() -> Router:
    router = Router(name="privacy")
    router.callback_query.register(on_delete, DeleteData.filter())
    return router
