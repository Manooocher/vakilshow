"""AC-10: the lawyer of a service (and the OWNER) sees the case and its documents, in
protected messages that are deleted after 24 hours; every document view is logged."""

import io
from pathlib import Path

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageText, SendDocument, SendMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import StaffAct
from app.crypto import Cipher
from app.models import DocumentAccessLog, PendingMessageDeletion
from app.services import heartbeat
from app.storage import FileStorage
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    case_button,
    labels,
    owner,
    rows,
    run_worker,
    s,
    submitted,
)
from tests.conftest import LAWYER_TG, OWNER_TG, PDF_BYTES, MakeService
from tests.form_helpers import DESCRIPTION, attachments
from tests.harness import FakeTelegram


async def test_staff_home_shows_counts_and_the_owner_sees_the_telegram_line(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await submitted(tg, session)
    from app.repositories import heartbeat as hb_repo

    now = heartbeat.now_utc()
    await hb_repo.start(session, "bot", now)
    await hb_repo.beat(session, "bot", now, telegram_ok=True)
    await session.commit()
    tg.clear()
    await tg.send_text(LAWYER_TG, "/staff")
    text = tg.last_screen().text or ""
    assert "نقش شما: مدیر پرونده" in text
    assert "در انتظار بررسی: ۱" in text
    assert "آخرین ارتباط موفق ربات" not in text
    assert labels(tg.last_screen().reply_markup) == [
        fa.BTN_STAFF_QUEUE,
        fa.BTN_STAFF_SUPPORT.format(n="۰"),
        fa.BTN_STAFF_SEARCH,
        fa.BTN_MAIN_MENU,
    ]
    await owner(session)
    await tg.send_text(OWNER_TG, "/staff")
    text = tg.last_screen().text or ""
    assert "نقش شما: مالک" in text
    assert "آخرین ارتباط موفق ربات با تلگرام" in text
    assert fa.BTN_STAFF_TEAM in labels(tg.last_screen().reply_markup)


async def test_lawyer_opens_the_case_from_the_queue_as_a_protected_message(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    tg.clear()
    await tg.send_text(LAWYER_TG, "/staff")
    await tg.press(LAWYER_TG, s(StaffAct.QUEUE))
    await tg.press(LAWYER_TG, s(StaffAct.QUEUE, val="new"))
    queue = tg.last_screen()
    assert isinstance(queue, EditMessageText)
    [case_label] = [x for x in labels(queue.reply_markup) if request.tracking_code in x]
    tg.clear()
    from tests.form_helpers import buttons

    await tg.press(LAWYER_TG, buttons(queue.reply_markup)[case_label])
    [message] = tg.of_type(SendMessage)
    assert message.protect_content is True
    text = message.text
    assert f"<code>{request.tracking_code}</code>" in text
    assert DESCRIPTION in text
    assert "نقش مراجع: خریدار" in text
    assert "مهلت قانونی: ندارد (به گفتهٔ مراجع)" in text
    assert text.endswith(fa.CASE_AUTO_DELETE)
    assert labels(message.reply_markup) == [
        "مدرک ۱",
        fa.BTN_CASE_ASK,
        fa.BTN_CASE_QUOTE,
        fa.BTN_CASE_REJECT,
        fa.BTN_CASE_BACK,
        fa.BTN_STAFF_HOME,
    ]
    # The /staff home (F15) and the case: both protected messages are deleted in 24 hours.
    deletions = await rows(session, PendingMessageDeletion)
    assert len(deletions) == 2
    for deletion in deletions:
        assert deletion.chat_id == LAWYER_TG
        assert deletion.done_at is None
        hours = (deletion.delete_due_at - heartbeat.now_utc()).total_seconds() / 3600
        assert 23.9 < hours <= 24


async def test_owner_sees_every_case_and_may_ask_but_not_quote(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await owner(session)
    tg.clear()
    await tg.press(OWNER_TG, case_button(request.id))
    message = tg.of_type(SendMessage)[-1]
    assert request.tracking_code in message.text
    assert labels(message.reply_markup) == [
        "مدرک ۱",
        fa.BTN_CASE_ASK,
        fa.BTN_CASE_ACCESS,  # the OWNER only (slice 5, ک۴۸)
        fa.BTN_CASE_BACK,
        fa.BTN_STAFF_HOME,
    ]


async def test_document_is_sent_decrypted_protected_and_logged(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, log_stream: io.StringIO
) -> None:
    await make_service()
    request = await submitted(tg, session)
    [doc] = await attachments(session)
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.DOC, doc.id))
    [sent] = tg.of_type(SendDocument)
    assert sent.protect_content is True
    assert sent.chat_id == LAWYER_TG
    assert sent.caption is not None
    assert f"<code>{request.tracking_code}</code>" in sent.caption
    file = sent.document
    assert getattr(file, "data", None) == PDF_BYTES
    assert getattr(file, "filename", "") == f"{request.tracking_code}-1.pdf"
    [log] = await rows(session, DocumentAccessLog)
    assert (log.attachment_id, log.result) == (doc.id, "sent")
    deletions = await rows(session, PendingMessageDeletion)
    assert len(deletions) == 1, "the document message is deleted after 24 hours too"
    logged = log_stream.getvalue()
    assert '"event": "document.viewed"' in logged
    assert "قرارداد.pdf" not in logged, "file names are never logged"


async def test_missing_or_altered_file_is_reported_and_logged(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    upload_storage: FileStorage,
    tmp_path: Path,
) -> None:
    await make_service()
    await submitted(tg, session)
    [doc] = await attachments(session)
    path = next((tmp_path / "uploads").rglob(doc.storage_key))
    path.write_bytes(path.read_bytes()[:-1] + b"x")
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.DOC, doc.id))
    path.unlink()
    await tg.press(LAWYER_TG, s(StaffAct.DOC, doc.id))
    assert tg.toasts() == [fa.DOC_MISSING_TOAST, fa.DOC_MISSING_TOAST]
    assert not tg.of_type(SendDocument)
    assert [r.result for r in await rows(session, DocumentAccessLog)] == ["failed", "failed"]
    del upload_storage


async def test_telegram_error_while_sending_a_document(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await submitted(tg, session)
    [doc] = await attachments(session)
    tg.session.failures[SendDocument] = TelegramBadRequest(
        method=SendDocument(chat_id=1, document="x"), message="Bad Request: file too big"
    )
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.DOC, doc.id))
    assert tg.toasts() == [fa.DOC_VIEW_FAILED_TOAST]
    assert [r.result for r in await rows(session, DocumentAccessLog)] == ["failed"]
    assert await session.scalar(select(PendingMessageDeletion.id)) is None


async def test_search_by_tracking_code_opens_the_case(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.SEARCH))
    assert tg.last_screen().text == fa.SEARCH_PROMPT
    await tg.send_text(LAWYER_TG, "ZZZZ-ZZZZ")
    assert tg.last_screen().text == fa.SEARCH_NOT_FOUND
    await tg.send_text(LAWYER_TG, request.tracking_code.lower())
    message = tg.of_type(SendMessage)[-1]
    assert message.protect_content is True
    assert request.tracking_code in message.text
    tg.clear()
    await tg.send_text(LAWYER_TG, request.tracking_code)
    assert tg.texts() == [fa.UNKNOWN_TEXT], "the search closes once the case is shown"


async def test_long_texts_are_shortened_to_fit_one_message(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """Description 2000, question 1000, answer 2000 and scope 1000 letters do not fit in
    one Telegram message: the view shortens what it shows, never what is stored."""
    from app.bot import case_screens as cs
    from app.bot.form_screens import MESSAGE_LIMIT, utf16_length
    from app.services.cases import CaseView, QuestionView, QuoteView

    await make_service()
    request = await submitted(tg, session)
    from app.models import LegalService

    service = (await session.scalars(select(LegalService))).one()
    now = heartbeat.now_utc()
    view = CaseView(
        request=request,
        service=service,
        answers={"role": "buyer", "contract": "sale", "description": "ا" * 2000},
        documents=[],
        question=QuestionView(now, "پ" * 1000, "ج" * 2000, "answered", 0),
        quote=QuoteView(1, "sent", 10**11, now, "د" * 1000),
        reason_code=None,
        phone="+989120000000",
        undelivered=2,
        actions=frozenset(),
    )
    text, _ = cs.case(view)
    assert utf16_length(text) <= MESSAGE_LIMIT
    assert "…" in text
    assert text.endswith(fa.CASE_AUTO_DELETE)


async def test_every_slice3_screen_has_a_way_out_and_menu_closes_inputs(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """AC-03 re-check: each new screen offers home, menu, back or cancel; /menu always
    reaches the main menu and no input keeps taking text (ENG-34: it is kept, unfocused)."""
    from app.models import LegalService, PendingInput, Provider, ProviderLicence, StaffMember

    exits = {
        fa.BTN_STAFF_HOME,
        fa.BTN_MAIN_MENU,
        fa.BTN_BACK,
        fa.BTN_CANCEL,
        fa.BTN_CASE_BACK,
        fa.BTN_MY_REQUESTS,
    }
    await make_service()
    request = await submitted(tg, session)
    await owner(session)
    service = (await rows(session, LegalService))[0]
    provider = (await rows(session, Provider))[0]
    licence = (await rows(session, ProviderLicence))[0]
    member = next(m for m in await rows(session, StaffMember) if m.role == "ADMIN")
    screens = {
        LAWYER_TG: [
            s(StaffAct.HOME),
            s(StaffAct.QUEUE),
            s(StaffAct.QUEUE, val="new"),
            s(StaffAct.SEARCH),
            s(StaffAct.ASK, request.id),
            s(StaffAct.QUOTE, request.id),
            s(StaffAct.REJECT, request.id),
            s(StaffAct.REJECT_REASON, request.id, "conflict"),
        ],
        OWNER_TG: [
            s(StaffAct.TEAM),
            s(StaffAct.MEMBER, member.id),
            s(StaffAct.DEACTIVATE, member.id),
            s(StaffAct.LAWYERS),
            s(StaffAct.PROVIDER, provider.id),
            s(StaffAct.REVOKE, licence.id),
            s(StaffAct.SERVICE, service.id),
            s(StaffAct.INVITE, val="o"),
        ],
    }
    for user, presses in screens.items():
        for data in presses:
            await tg.press(user, data)
            shown = set(labels(tg.last_screen().reply_markup))
            assert shown & exits, (data, shown)
            await tg.send_text(user, "/menu")
            assert tg.last_screen().text == fa.MAIN_MENU, data
            focused = select(PendingInput.id).where(PendingInput.is_focused)
            assert await session.scalar(focused) is None, data

    # The customer side: answer screen and offer.
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    await tg.send_text(LAWYER_TG, "لطفاً سند مالکیت را بفرستید.")
    from tests.case_helpers import tap

    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)
    await run_worker(tg, sessionmaker, cipher)
    await tap(tg, CUSTOMER, fa.BTN_ANSWER)
    assert fa.BTN_MAIN_MENU in labels(tg.last_screen().reply_markup)
    await tg.send_text(CUSTOMER, "/menu")
    assert tg.last_screen().text == fa.MAIN_MENU
