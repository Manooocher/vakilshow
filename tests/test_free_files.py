"""AC-05: a free file is sent only through the allowed path and only if it is valid."""

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.methods import EditMessageText, SendDocument, SendMessage
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import GetFile, Nav, OpenFile, Screen
from app.models import FileDelivery, FreeFile, User
from app.texts import fa
from tests.conftest import MakeFile
from tests.harness import FakeTelegram


def get_button(markup: object) -> str:
    assert isinstance(markup, InlineKeyboardMarkup)
    for row in markup.inline_keyboard:
        for b in row:
            if b.text == fa.BTN_GET_FILE:
                return str(b.callback_data)
    raise AssertionError("no get-file button")


async def deliveries(session: AsyncSession) -> list[FileDelivery]:
    stmt = select(FileDelivery).execution_options(populate_existing=True)
    return list((await session.scalars(stmt)).all())


async def open_detail(tg: FakeTelegram, file_id: int) -> str:
    await tg.press(111, OpenFile(file_id=file_id).pack())
    return get_button(tg.last_screen().reply_markup)


async def test_list_shows_only_active_files(tg: FakeTelegram, make_file: MakeFile) -> None:
    await make_file(code="a", title="فایل فعال")
    await make_file(code="b", title="فایل غیرفعال", active=False)
    await tg.press(111, Nav(screen=Screen.FILES).pack())
    screen = tg.last_screen()
    assert screen.text == fa.FILES_LIST
    titles = [b.text for row in screen.reply_markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert titles == ["فایل فعال", fa.BTN_BACK]


async def test_detail_shows_type_and_size_in_persian(tg: FakeTelegram, make_file: MakeFile) -> None:
    file = await make_file()
    await tg.press(111, OpenFile(file_id=file.id).pack())
    text = tg.last_screen().text or ""
    assert text.startswith("راهنمای نمونه\n")
    assert "نوع فایل: PDF" in text
    assert "حجم: ۶۴۰ بایت" in text


async def test_get_file_sends_document_logs_delivery_and_caches_file_id(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession
) -> None:
    file = await make_file()
    data = await open_detail(tg, file.id)
    tg.clear()
    await tg.press(111, data)

    docs = tg.of_type(SendDocument)
    assert len(docs) == 1
    assert isinstance(docs[0].document, BufferedInputFile)
    assert docs[0].document.data.startswith(b"%PDF-")
    assert tg.toasts() == [fa.FILE_SENDING_TOAST]
    after = tg.of_type(SendMessage)
    assert after[-1].text == fa.FILE_SENT.format(title=file.title)

    rows = await deliveries(session)
    assert [(r.status, r.free_file_id) for r in rows] == [("sent", file.id)]
    assert rows[0].sent_at is not None
    await session.refresh(file)
    assert file.telegram_file_id is not None

    # A second request (new screen, new key) reuses Telegram's copy.
    data = await open_detail(tg, file.id)
    tg.clear()
    await tg.press(111, data)
    assert tg.of_type(SendDocument)[0].document == file.telegram_file_id
    assert len(await deliveries(session)) == 2


async def test_double_tap_sends_once(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession
) -> None:
    file = await make_file()
    data = await open_detail(tg, file.id)
    tg.clear()
    await tg.press(111, data)
    await tg.press(111, data)
    assert len(tg.of_type(SendDocument)) == 1
    assert tg.toasts() == [fa.FILE_SENDING_TOAST, fa.FILE_ALREADY_SENT_TOAST]
    assert len(await deliveries(session)) == 1


async def test_inactive_file_is_not_sent(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession
) -> None:
    file = await make_file()
    data = await open_detail(tg, file.id)
    await session.execute(update(FreeFile).values(is_active=False))
    await session.commit()
    tg.clear()
    await tg.press(111, data)
    assert tg.of_type(SendDocument) == []
    assert tg.toasts() == [fa.FILE_UNAVAILABLE_TOAST]
    assert tg.last_screen().text == fa.FILES_EMPTY
    assert await deliveries(session) == []


async def test_forged_file_id_is_not_sent(tg: FakeTelegram, session: AsyncSession) -> None:
    await tg.press(111, GetFile(file_id=999999, nonce="abcdEFGH").pack())
    await tg.press(111, OpenFile(file_id=999999).pack())
    assert tg.of_type(SendDocument) == []
    assert tg.toasts() == [fa.FILE_UNAVAILABLE_TOAST, fa.FILE_UNAVAILABLE_TOAST]
    assert await deliveries(session) == []


async def test_corrupted_stored_file_is_not_sent(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession, caplog: object
) -> None:
    file = await make_file()
    await session.execute(update(FreeFile).values(sha256="0" * 64))
    await session.commit()
    await tg.press(111, GetFile(file_id=file.id, nonce="abcdEFGH").pack())
    assert tg.of_type(SendDocument) == []
    assert tg.toasts() == [fa.FILE_UNAVAILABLE_TOAST]
    assert await deliveries(session) == []


async def test_missing_stored_file_is_not_sent(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession
) -> None:
    file = await make_file()
    await session.execute(update(FreeFile).values(storage_key="f" * 32))
    await session.commit()
    await tg.press(111, GetFile(file_id=file.id, nonce="abcdEFGH").pack())
    assert tg.of_type(SendDocument) == []
    assert tg.toasts() == [fa.FILE_UNAVAILABLE_TOAST]


async def test_telegram_error_marks_failure_and_offers_retry(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession
) -> None:
    file = await make_file()
    tg.session.failures[SendDocument] = TelegramBadRequest(
        method=SendDocument(chat_id=1, document="x"), message="Bad Request: file is too big"
    )
    await tg.press(111, GetFile(file_id=file.id, nonce="abcdEFGH").pack())
    failed = tg.of_type(SendMessage)[-1]
    assert failed.text == fa.FILE_SEND_FAILED
    retry = [b for row in failed.reply_markup.inline_keyboard for b in row]  # type: ignore[union-attr]
    assert retry[0].text == fa.BTN_RETRY
    assert retry[0].callback_data == OpenFile(file_id=file.id).pack()
    assert [r.status for r in await deliveries(session)] == ["failed"]

    # Retrying draws a fresh screen with a fresh key, so the file can be sent.
    tg.clear()
    await tg.press(111, str(retry[0].callback_data))
    await tg.press(111, get_button(tg.last_screen().reply_markup))
    assert len(tg.of_type(SendDocument)) == 1


async def test_blocked_person_is_marked(
    tg: FakeTelegram, make_file: MakeFile, session: AsyncSession
) -> None:
    file = await make_file()
    tg.session.failures[SendDocument] = TelegramForbiddenError(
        method=SendDocument(chat_id=1, document="x"),
        message="Forbidden: bot was blocked by the user",
    )
    await tg.press(111, GetFile(file_id=file.id, nonce="abcdEFGH").pack())
    user = (await session.scalars(select(User).execution_options(populate_existing=True))).one()
    assert user.status == "blocked_bot"
    assert tg.of_type(SendMessage) == []


async def test_each_screen_draw_gets_a_new_key(tg: FakeTelegram, make_file: MakeFile) -> None:
    file = await make_file()
    first = await open_detail(tg, file.id)
    second = await open_detail(tg, file.id)
    assert first != second
    assert isinstance(tg.last_screen(), EditMessageText)
