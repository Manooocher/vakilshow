from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Chat, Message, TelegramObject
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import FORM_PREFIXES
from app.models import User
from app.services import users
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

    A button that is not part of the form, or any command, closes the form: from then on
    text and files are not taken as answers (docs/ux/flows.md, slice 2 rules). Handlers
    receive left_form=True when a form was open, so they can say the draft was kept.
    """

    def __init__(self, intake: Intake) -> None:
        self._intake = intake

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        leaves = (
            isinstance(event, CallbackQuery) and not (event.data or "").startswith(FORM_PREFIXES)
        ) or (isinstance(event, Message) and (event.text or "").startswith("/"))
        session: AsyncSession | None = data.get("session")
        db_user: User | None = data.get("db_user")
        if leaves and session is not None and db_user is not None:
            data["left_form"] = await self._intake.unfocus(session, db_user.id)
        return await handler(event, data)
