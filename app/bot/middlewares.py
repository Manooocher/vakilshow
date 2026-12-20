from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Chat, Message, TelegramObject
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import FORM_PREFIXES, INPUT_PREFIX
from app.models import User
from app.services import users
from app.services.inputs import Inputs
from app.services.intake import Intake


class PrivateChatSessionMiddleware(BaseMiddleware):
    """Outer update middleware: drop anything not from a person in a private chat, then
    provide a database session and the stored user to the handler."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        chat: Chat | None = data.get("event_chat")
        if tg_user is None or tg_user.is_bot or chat is None or chat.type != "private":
            return None
        async with self._sessionmaker() as session:
            data["session"] = session
            data["db_user"] = await users.ensure_user(session, tg_user.id)
            return await handler(event, data)


class FormFocusMiddleware(BaseMiddleware):
    """Outer middleware on messages and button presses, run before filters.

    Typed text goes to the request form or to an input (question, quote, answer, search)
    only while that one is focused. A button of the form closes any input; a button of an
    input closes the form; any other button, and any command, closes both
    (docs/ux/flows.md, slice 2 and 3 rules). Handlers receive left_form=True when a form
    was open, so they can say the draft was kept.
    """

    def __init__(self, intake: Intake, inputs: Inputs) -> None:
        self._intake = intake
        self._inputs = inputs

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session: AsyncSession | None = data.get("session")
        db_user: User | None = data.get("db_user")
        if session is None or db_user is None:
            return await handler(event, data)
        if isinstance(event, CallbackQuery):
            button = event.data or ""
            leave_form = not button.startswith(FORM_PREFIXES)
            leave_input = not button.startswith(INPUT_PREFIX)
        else:
            command = isinstance(event, Message) and (event.text or "").startswith("/")
            leave_form = leave_input = command
        if leave_input:
            await self._inputs.unfocus(session, db_user.id)
        if leave_form:
            data["left_form"] = await self._intake.unfocus(session, db_user.id)
        return await handler(event, data)
