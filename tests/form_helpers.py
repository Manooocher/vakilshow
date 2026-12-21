"""Walk the request form as a person would: by pressing the buttons the bot showed."""

from pathlib import Path

from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Nav, Screen
from app.models import Attachment, FormDraft, ServiceRequest
from app.texts import fa
from tests.conftest import PDF_BYTES
from tests.harness import FakeTelegram

# Real images (made with Pillow, 48x48 pixels): the content check follows their structure.
FIXTURES = Path(__file__).resolve().parent / "fixtures"
JPEG_BYTES = (FIXTURES / "page.jpg").read_bytes()
PNG_BYTES = (FIXTURES / "page.png").read_bytes()
DESCRIPTION = "فروشنده می‌گوید سند تا دو ماه دیگر آماده است و بیعانه را نقد می‌خواهد."


def buttons(markup: object) -> dict[str, str]:
    assert isinstance(markup, InlineKeyboardMarkup), "screen has no buttons"
    return {b.text: str(b.callback_data) for row in markup.inline_keyboard for b in row}


def screen(tg: FakeTelegram) -> SendMessage | EditMessageText:
    return tg.last_screen()


async def press(tg: FakeTelegram, user_id: int, label: str) -> None:
    """Press the button with this label on the last screen."""
    await tg.press(user_id, buttons(screen(tg).reply_markup)[label])


async def open_form(tg: FakeTelegram, user_id: int) -> None:
    await tg.press(user_id, Nav(screen=Screen.REQUEST).pack())
    await press(tg, user_id, fa.BTN_START_FORM)


async def fill_to_documents(tg: FakeTelegram, user_id: int) -> None:
    await open_form(tg, user_id)
    await press(tg, user_id, fa.ROLE_BUYER)
    await press(tg, user_id, fa.CONTRACT_SALE)
    await press(tg, user_id, fa.DEADLINE_NO)
    await tg.send_text(user_id, DESCRIPTION)


async def fill_to_review(tg: FakeTelegram, user_id: int, unique_id: str = "doc1") -> None:
    await fill_to_documents(tg, user_id)
    await tg.send_document(user_id, PDF_BYTES, "قرارداد.pdf", unique_id)
    await press(tg, user_id, fa.BTN_CONTINUE)


async def submit(tg: FakeTelegram, user_id: int) -> None:
    await fill_to_review(tg, user_id)
    await press(tg, user_id, fa.BTN_SUBMIT)


async def drafts(session: AsyncSession) -> list[FormDraft]:
    stmt = select(FormDraft).order_by(FormDraft.id).execution_options(populate_existing=True)
    return list((await session.scalars(stmt)).all())


async def requests(session: AsyncSession) -> list[ServiceRequest]:
    stmt = select(ServiceRequest).order_by(ServiceRequest.id)
    return list((await session.scalars(stmt.execution_options(populate_existing=True))).all())


async def attachments(session: AsyncSession) -> list[Attachment]:
    stmt = select(Attachment).order_by(Attachment.id)
    return list((await session.scalars(stmt.execution_options(populate_existing=True))).all())
