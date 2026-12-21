import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Chat, Message, TelegramObject, Update
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import FORM_PREFIXES, INPUT_PREFIX
from app.logging import log_event
from app.models import User
from app.services import users
from app.services.inputs import Inputs
from app.services.intake import Intake
from app.texts import fa

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60.0
# Statuses that mean the bot is (still) in a group or channel.
PRESENT = frozenset({"member", "administrator", "restricted", "creator"})


@dataclass
class _Window:
    started: float
    count: int = 0
    warned: bool = False


class RateLimiter:
    """At most `per_minute` updates from one person in a one-minute window. In memory: a
    restart forgets it, which only gives a burst a fresh minute (flows.md, برش ۶)."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_minute = per_minute
        self._clock = clock
        self._windows: dict[int, _Window] = {}

    def check(self, user_id: int) -> str:
        """allow, warn (first refusal in this window) or drop."""
        now = self._clock()
        if len(self._windows) > 10_000:
            self._windows = {
                k: w for k, w in self._windows.items() if now - w.started < WINDOW_SECONDS
            }
        window = self._windows.get(user_id)
        if window is None or now - window.started >= WINDOW_SECONDS:
            window = self._windows[user_id] = _Window(started=now)
        window.count += 1
        if window.count <= self.per_minute:
            return "allow"
        if window.warned:
            return "drop"
        window.warned = True
        return "warn"


async def _warn(bot: Bot, event: TelegramObject, chat_id: int) -> None:
    update = event if isinstance(event, Update) else None
    try:
        if update is not None and update.callback_query is not None:
            await update.callback_query.answer(fa.RATE_LIMITED_TOAST)
        else:
            await bot.send_message(chat_id, fa.RATE_LIMITED)
    except TelegramAPIError as exc:
        log_event(logger, "rate_limit.notice_failed", error=type(exc).__name__)


async def _leave_group(bot: Bot, event: TelegramObject, chat: Chat) -> None:
    """Leave any group or channel the bot was added to, without a word (ع۳)."""
    update = event if isinstance(event, Update) else None
    joined = update.my_chat_member if update is not None else None
    if joined is not None and joined.new_chat_member.status not in PRESENT:
        return  # it was removed: nothing to leave
    try:
        await bot.leave_chat(chat.id)
        log_event(logger, "group.left", chat_type=chat.type)
    except TelegramAPIError as exc:
        log_event(logger, "group.leave_failed", error=type(exc).__name__)


class PrivateChatSessionMiddleware(BaseMiddleware):
    """Outer update middleware: drop anything not from a person in a private chat, then
    provide a database session and the stored user to the handler."""

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        limiter: RateLimiter | None = None,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._limiter = limiter

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        chat: Chat | None = data.get("event_chat")
        bot: Bot | None = data.get("bot")
        if chat is not None and chat.type != "private":
            if bot is not None:
                await _leave_group(bot, event, chat)
            return None
        if tg_user is None or tg_user.is_bot or chat is None:
            return None
        if self._limiter is not None:
            verdict = self._limiter.check(tg_user.id)
            if verdict != "allow":
                log_event(logger, "rate_limit.refused", first=verdict == "warn")
                if verdict == "warn" and bot is not None:
                    await _warn(bot, event, chat.id)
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
