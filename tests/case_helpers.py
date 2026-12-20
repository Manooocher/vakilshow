"""Slice 3 test helpers: staff, a submitted request, the worker, and reading what the bot
showed."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from aiogram.methods import EditMessageText, SendDocument, SendMessage
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import worker
from app.bot.callbacks import Staff, StaffAct
from app.crypto import Cipher
from app.models import (
    AuditLog,
    DocumentAccessLog,
    InformationRequest,
    Notification,
    PendingMessageDeletion,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
    StaffMember,
)
from app.services import heartbeat
from app.texts import fa
from tests.conftest import LAWYER_TG, OWNER_TG, get_staff
from tests.form_helpers import buttons, requests, submit
from tests.harness import FakeTelegram

CUSTOMER = 111
OTHER_CUSTOMER = 222


async def submitted(
    tg: FakeTelegram, session: AsyncSession, user_id: int = CUSTOMER
) -> ServiceRequest:
    """A request submitted through the form; returns it."""
    await submit(tg, user_id)
    return (await requests(session))[-1]


async def staff(session: AsyncSession, telegram_id: int, role: str) -> StaffMember:
    member = await get_staff(session, telegram_id, role)
    await session.commit()
    return member


async def owner(session: AsyncSession) -> StaffMember:
    return await staff(session, OWNER_TG, "OWNER")


async def lawyer(session: AsyncSession) -> StaffMember:
    return await staff(session, LAWYER_TG, "ADMIN")


def case_button(request_id: int, how: str = "n") -> str:
    return Staff(act=StaffAct.CASE, id=request_id, val=how).pack()


def s(act: StaffAct, id_: int = 0, val: str = "") -> str:
    return Staff(act=act, id=id_, val=val).pack()


async def run_worker(
    tg: FakeTelegram,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    now: datetime | None = None,
) -> None:
    await worker.run_once(tg.bot, sessionmaker, cipher, now or heartbeat.now_utc())


def sent_to(tg: FakeTelegram, chat_id: int) -> list[SendMessage]:
    return [m for m in tg.of_type(SendMessage) if m.chat_id == chat_id]


def last_sent(tg: FakeTelegram, chat_id: int) -> SendMessage:
    messages = sent_to(tg, chat_id)
    assert messages, f"nothing sent to {chat_id}"
    return messages[-1]


def last_inline(tg: FakeTelegram) -> SendMessage | EditMessageText:
    """The last screen that has inline buttons."""
    for request in reversed(tg.requests):
        if isinstance(request, SendMessage | EditMessageText) and isinstance(
            request.reply_markup, InlineKeyboardMarkup
        ):
            return request
    raise AssertionError("no screen with buttons")


def labels(markup: Any) -> list[str]:
    return list(buttons(markup))


async def tap(tg: FakeTelegram, user_id: int, label: str) -> None:
    """Press the button with this label on the last screen that has buttons."""
    await tg.press(user_id, buttons(last_inline(tg).reply_markup)[label])


def documents_sent(tg: FakeTelegram) -> list[SendDocument]:
    return tg.of_type(SendDocument)


def reply_keyboard(tg: FakeTelegram) -> ReplyKeyboardMarkup | None:
    for request in reversed(tg.of_type(SendMessage)):
        if isinstance(request.reply_markup, ReplyKeyboardMarkup):
            return request.reply_markup
    return None


async def rows[T](session: AsyncSession, model: type[T]) -> Sequence[T]:
    stmt = select(model).order_by(model.id)  # type: ignore[attr-defined]
    return (await session.scalars(stmt.execution_options(populate_existing=True))).all()


async def count(session: AsyncSession, model: type[Any]) -> int:
    return int((await session.scalar(select(func.count()).select_from(model))) or 0)


async def refreshed(session: AsyncSession, request: ServiceRequest) -> ServiceRequest:
    found = await session.get(ServiceRequest, request.id, populate_existing=True)
    assert found is not None
    return found


def later(hours: float = 0, days: float = 0) -> datetime:
    return heartbeat.now_utc() + timedelta(hours=hours, days=days)


__all__ = [
    "AuditLog",
    "DocumentAccessLog",
    "InformationRequest",
    "Notification",
    "PendingMessageDeletion",
    "Quote",
    "RequestStatusEvent",
    "fa",
]


async def notices(session: AsyncSession, template: str) -> list[Notification]:
    return [n for n in await rows(session, Notification) if n.template_key == template]
