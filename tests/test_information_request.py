"""AC-11 (part 1): the lawyer asks the customer for information; the customer answers with
text and files; the case returns to review. State and scope stay separate."""

import io

from aiogram.methods import GetFile, SendMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import StaffAct
from app.crypto import Cipher
from app.models import (
    Attachment,
    InformationRequest,
    PendingInput,
    RequestStatusEvent,
)
from app.services.cases import answer_context, question_context
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    case_button,
    count,
    labels,
    last_inline,
    last_sent,
    notices,
    refreshed,
    rows,
    run_worker,
    s,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, PDF_BYTES, MakeService
from tests.form_helpers import JPEG_BYTES, buttons
from tests.harness import FakeTelegram

QUESTION = "لطفاً تصویر سند مالکیت فروشنده را هم بفرستید."
ANSWER = "سند به نام پدر فروشنده است؛ وکالت‌نامه را پیوست کردم."


async def ask(tg: FakeTelegram, request_id: int, question: str = QUESTION) -> None:
    await tg.press(LAWYER_TG, case_button(request_id))
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request_id))
    await tg.send_text(LAWYER_TG, question)
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)


async def test_question_round_trip(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    log_stream: io.StringIO,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    tg.clear()
    await tg.press(LAWYER_TG, case_button(request.id))
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    assert tg.last_screen().text == fa.ASK_PROMPT
    await tg.send_text(LAWYER_TG, "کوتاه")
    assert (tg.last_screen().text or "").startswith("این متن ذخیره نشد، چون کوتاه‌تر از ۱۰ حرف")
    await tg.send_text(LAWYER_TG, QUESTION)
    confirm = tg.last_screen()
    assert isinstance(confirm, SendMessage)
    assert confirm.protect_content is True
    assert confirm.text == fa.ASK_CONFIRM.format(question=QUESTION)
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)

    request = await refreshed(session, request)
    assert request.status == "needs_information"
    [info] = await rows(session, InformationRequest)
    assert info.status == "open"
    assert info.question_enc is not None
    assert QUESTION.encode() not in info.question_enc
    assert cipher.decrypt_text(info.question_enc, question_context(request.id)) == QUESTION
    [event] = [e for e in await rows(session, RequestStatusEvent) if e.actor_type == "staff"]
    assert (event.from_status, event.to_status) == ("pending_review", "needs_information")
    assert fa.QUESTION_SENT in tg.texts()
    assert await session.scalar(select(PendingInput.id)) is None, "the staff input is closed"

    # The worker tells the customer.
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    notice = last_sent(tg, CUSTOMER)
    assert notice.text == fa.INFO_REQUESTED.format(code=request.tracking_code, question=QUESTION)
    assert labels(notice.reply_markup) == [fa.BTN_ANSWER, fa.BTN_MY_REQUESTS]

    # The customer answers with text and a file.
    await tap(tg, CUSTOMER, fa.BTN_ANSWER)
    assert labels(tg.last_screen().reply_markup) == [fa.BTN_MAIN_MENU], "nothing to send yet"
    await tg.send_text(CUSTOMER, ANSWER)
    assert (tg.last_screen().text or "").startswith(fa.ANSWER_TEXT_SAVED)
    assert ANSWER in (tg.last_screen().text or "")
    await tg.send_photo(CUSTOMER, JPEG_BYTES, unique_id="ans1")
    assert (tg.last_screen().text or "").startswith(fa.ANSWER_FILE_RECEIVED)
    assert "فایل‌های فرستاده‌شده برای این پرسش: ۱" in (tg.last_screen().text or "")
    await tap(tg, CUSTOMER, fa.BTN_SEND_ANSWER)
    assert tg.last_screen().text == fa.ANSWER_SENT.format(
        code=request.tracking_code, status=fa.STATUS_PENDING_REVIEW
    )

    request = await refreshed(session, request)
    assert request.status == "pending_review"
    [info] = await rows(session, InformationRequest)
    assert info.status == "answered"
    assert info.answer_enc is not None
    assert cipher.decrypt_text(info.answer_enc, answer_context(request.id)) == ANSWER
    answer_files = [a for a in await rows(session, Attachment) if a.information_request_id]
    assert [(a.request_id, a.information_request_id) for a in answer_files] == [
        (request.id, info.id)
    ]

    # The lawyer is told, and the case shows the answer and the new document.
    assert len(await notices(session, "info_answered")) == 1
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, LAWYER_TG).text == fa.INFO_ANSWERED_STAFF.format(
        code=request.tracking_code
    )
    await tap(tg, LAWYER_TG, fa.BTN_OPEN_CASE)
    case = tg.of_type(SendMessage)[-1].text
    assert QUESTION in case
    assert ANSWER in case
    assert "مدارک: ۲ فایل" in case

    logged = log_stream.getvalue()
    assert QUESTION not in logged
    assert ANSWER not in logged


async def test_question_is_sent_once_on_a_double_tap(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, case_button(request.id))
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    await tg.send_text(LAWYER_TG, QUESTION)
    send = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_QUESTION]
    await tg.press(LAWYER_TG, send)
    tg.clear()
    await tg.press(LAWYER_TG, send)
    assert tg.toasts() == [fa.STAFF_STALE_TOAST]
    assert await count(session, InformationRequest) == 1
    assert len(await notices(session, "info_requested")) == 1
    # A second question while one is open is refused: the case is no longer in review.
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    assert tg.toasts() == [fa.STAFF_STALE_TOAST]


async def test_rewrite_and_cancel(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, case_button(request.id))
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    await tg.send_text(LAWYER_TG, "پرسش اول که باید عوض شود.")
    await tap(tg, LAWYER_TG, fa.BTN_REWRITE)
    assert tg.last_screen().text == fa.ASK_PROMPT
    await tg.send_text(LAWYER_TG, QUESTION)
    assert QUESTION in (tg.last_screen().text or "")
    await tap(tg, LAWYER_TG, fa.BTN_CANCEL)
    assert request.tracking_code in (tg.last_screen().text or ""), "back to the case"
    assert (await refreshed(session, request)).status == "pending_review"
    assert await count(session, InformationRequest) == 0


async def test_files_are_not_downloaded_while_staff_type(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    tg.clear()
    await tg.send_document(LAWYER_TG, PDF_BYTES, "x.pdf", "staffdoc")
    assert tg.texts() == [fa.INPUT_EXPECTS_TEXT]
    assert not tg.of_type(GetFile)


async def test_answer_kept_when_leaving_and_empty_answer_refused(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await ask(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    answer_button = labels(last_sent(tg, CUSTOMER).reply_markup)
    assert answer_button[0] == fa.BTN_ANSWER
    await tap(tg, CUSTOMER, fa.BTN_ANSWER)
    from app.models import PendingInput as Input

    [state] = await rows(session, Input)
    from app.bot.callbacks import InputAct, InputButton

    tg.clear()
    await tg.press(CUSTOMER, InputButton(input_id=state.id, act=InputAct.SEND).pack())
    assert tg.toasts() == [fa.ANSWER_EMPTY_TOAST]

    await tg.send_text(CUSTOMER, ANSWER)
    await tg.send_text(CUSTOMER, "/menu")  # leaving closes the input but keeps the text
    tg.clear()
    await tg.send_text(CUSTOMER, "این متن جزو پاسخ نیست")
    assert tg.texts() == [fa.UNKNOWN_TEXT]
    # Back through «درخواست‌های من»: the request offers «پاسخ دادن».
    from app.bot.callbacks import ViewRequest

    await tg.press(CUSTOMER, ViewRequest(request_id=request.id).pack())
    assert fa.BTN_ANSWER in labels(tg.last_screen().reply_markup)
    await tap(tg, CUSTOMER, fa.BTN_ANSWER)
    assert ANSWER in (tg.last_screen().text or "")


async def test_answer_after_the_request_was_rejected_is_refused(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await ask(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    await tap(tg, CUSTOMER, fa.BTN_ANSWER)
    await tg.send_text(CUSTOMER, ANSWER)
    [state] = await rows(session, PendingInput)
    # Meanwhile the lawyer declines the request.
    await tg.press(LAWYER_TG, s(StaffAct.REJECT_YES, request.id, "capacity"))
    [info] = await rows(session, InformationRequest)
    assert info.status == "cancelled"
    from app.bot.callbacks import InputAct, InputButton

    tg.clear()
    await tg.press(CUSTOMER, InputButton(input_id=state.id, act=InputAct.SEND).pack())
    assert tg.toasts() == [fa.ANSWER_CLOSED_TOAST]
    assert (await refreshed(session, request)).status == "rejected"
    await tg.send_photo(CUSTOMER, JPEG_BYTES, unique_id="late")
    assert not [a for a in await rows(session, Attachment) if a.information_request_id]
