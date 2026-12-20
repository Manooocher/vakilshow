"""«درخواست‌های من» (docs/ux/flows.md, D19, D21). Only the person's own requests."""

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import form_screens as fs
from app.bot import screens
from app.bot.callbacks import Nav, Screen, ViewRequest
from app.models import User
from app.services import my_requests
from app.services.intake import Intake
from app.texts import fa


async def _list(session: AsyncSession, db_user: User, intake: Intake) -> screens.Rendered:
    requests = await my_requests.list_for(session, db_user.id)
    return fs.my_requests(requests, await intake.latest_draft(session, db_user.id))


async def to_list(
    callback: CallbackQuery, bot: Bot, session: AsyncSession, db_user: User, intake: Intake
) -> None:
    await callback.answer()
    await screens.show(callback, bot, await _list(session, db_user, intake))


async def view_request(
    callback: CallbackQuery,
    callback_data: ViewRequest,
    bot: Bot,
    session: AsyncSession,
    db_user: User,
    intake: Intake,
) -> None:
    detail = await my_requests.detail(session, db_user.id, callback_data.request_id)
    if detail is None:
        # Same answer for a missing id and for someone else's: nothing is revealed.
        await callback.answer(fa.REQUEST_NOT_FOUND_TOAST)
        await screens.show(callback, bot, await _list(session, db_user, intake))
        return
    await callback.answer()
    await screens.show(callback, bot, fs.request_detail(detail))


def build_router() -> Router:
    router = Router(name="my_requests")
    router.callback_query.register(to_list, Nav.filter(F.screen == Screen.MY_REQUESTS))
    router.callback_query.register(view_request, ViewRequest.filter())
    return router
