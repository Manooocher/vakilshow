from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import case_screens as cs
from app.bot import form_screens as fs
from app.bot import keyboards as kb
from app.bot import privacy_screens as ps
from app.bot import screens
from app.models import User
from app.services import heartbeat, staff, users
from app.services.container import AppServices
from app.texts import fa


async def on_start(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
    db_user: User,
    referral_sources: frozenset[str],
) -> None:
    args = command.args
    if args and args.startswith(staff.INVITE_PREFIX):
        # A staff invite is not a referral source (docs/ux/flows.md, ک۲۸).
        await users.record_start(session, db_user, None, referral_sources)
        await _accept_invite(message, session, db_user, args.removeprefix(staff.INVITE_PREFIX))
        return
    await users.record_start(session, db_user, args, referral_sources)
    await message.answer(fa.WELCOME, reply_markup=kb.main_menu())


async def _accept_invite(
    message: Message, session: AsyncSession, db_user: User, token: str
) -> None:
    outcome = await staff.accept_invite(session, db_user.id, token, heartbeat.now_utc())
    if isinstance(outcome, staff.Joined):
        text = fa.INVITE_ACCEPTED.format(role=cs.ROLE_LABELS[outcome.member.role])
    elif isinstance(outcome, staff.AlreadyStaff):
        text = fa.INVITE_ALREADY_STAFF
    else:
        text = fa.INVITE_INVALID
    await message.answer(text, reply_markup=kb.main_menu())


async def on_menu(message: Message, left_form: bool = False) -> None:
    text, markup = fs.menu_draft_kept() if left_form else screens.home()
    await message.answer(text, reply_markup=markup)


async def on_cancel(message: Message, left_form: bool = False) -> None:
    # A form in progress is paused, not deleted: deleting needs the confirm button (D16).
    text = fa.FORM_PAUSED if left_form else fa.NOTHING_TO_CANCEL
    await message.answer(text, reply_markup=kb.main_menu())


async def on_privacy(message: Message, services: AppServices) -> None:
    text, markup = ps.privacy(services.privacy.policy)
    await message.answer(text, reply_markup=markup)


def build_router() -> Router:
    router = Router(name="start")
    router.message.register(on_start, CommandStart())
    router.message.register(on_menu, Command("menu"))
    router.message.register(on_cancel, Command("cancel"))
    router.message.register(on_privacy, Command("privacy"))
    return router
