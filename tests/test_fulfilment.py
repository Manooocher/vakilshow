"""AC-12: every slice 4 transition writes its event and a retryable notification, once.

From an accepted offer: agreement → (payment) → work → result → closed, or the office stops
with a reason. Before acceptance the customer may cancel.
"""

from datetime import timedelta
from pathlib import Path

from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import SendDocument, SendMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import (
    CancelAct,
    CancelRequest,
    GetResult,
    OfferAct,
    OfferButton,
    StaffAct,
    ViewRequest,
)
from app.crypto import Cipher
from app.models import (
    Agreement,
    Attachment,
    Delivery,
    InformationRequest,
    Payment,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
)
from app.persian import fa_digits, jalali_date, tehran_today
from app.services import heartbeat
from app.services.cases import note_context, reference_context
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    OTHER_CUSTOMER,
    case_button,
    labels,
    last_inline,
    last_sent,
    lawyer,
    notices,
    owner,
    refreshed,
    rows,
    run_worker,
    s,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, OWNER_TG, PDF_BYTES, MakeService
from tests.form_helpers import buttons
from tests.harness import FakeTelegram
from tests.test_quotes import quote

NOTE = "قرارداد بررسی شد؛ سه بند پرخطر و پیشنهاد اصلاح هر کدام در فایل آمده است."
REFERENCE = "پیگیری ۴۴۲۱۹۰"


async def accepted(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    user_id: int = CUSTOMER,
) -> ServiceRequest:
    """A request whose offer the customer accepted: awaiting_agreement."""
    request = await submitted(tg, session, user_id)
    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    offer = (await rows(session, Quote))[-1]
    await tg.press(user_id, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    await tg.send_text(user_id, fa.BTN_NO_PHONE)
    request = await refreshed(session, request)
    assert request.status == "awaiting_agreement"
    return request


async def record_agreement(tg: FakeTelegram, request_id: int, *, payment_first: bool) -> None:
    await tg.press(LAWYER_TG, case_button(request_id))
    await tg.press(LAWYER_TG, s(StaffAct.AGREEMENT, request_id))
    await tap(tg, LAWYER_TG, fa.BTN_TODAY)
    await tap(tg, LAWYER_TG, fa.BTN_PAYMENT_FIRST if payment_first else fa.BTN_NO_PAYMENT_FIRST)
    await tap(tg, LAWYER_TG, fa.BTN_CONFIRM_AGREEMENT)


async def record_payment(tg: FakeTelegram, request_id: int) -> None:
    await tg.press(LAWYER_TG, s(StaffAct.PAYMENT, request_id))
    await tg.send_text(LAWYER_TG, REFERENCE)
    await tap(tg, LAWYER_TG, fa.BTN_CONFIRM_PAYMENT)


async def deliver(tg: FakeTelegram, request_id: int, *, files: int = 1) -> None:
    await tg.press(LAWYER_TG, s(StaffAct.DELIVER, request_id))
    await tg.send_text(LAWYER_TG, NOTE)
    for i in range(files):
        await tg.send_document(LAWYER_TG, PDF_BYTES, f"result-{i}.pdf", unique_id=f"res{i}")
    await tap(tg, LAWYER_TG, fa.BTN_REVIEW_DELIVERY)
    await tap(tg, LAWYER_TG, fa.BTN_SEND_DELIVERY)


async def events(session: AsyncSession, request: ServiceRequest) -> list[RequestStatusEvent]:
    return [e for e in await rows(session, RequestStatusEvent) if e.request_id == request.id]


async def test_full_path_each_step_has_its_event_and_notice(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await lawyer(session)
    request = await accepted(tg, session, sessionmaker, cipher)
    code = request.tracking_code

    await record_agreement(tg, request.id, payment_first=True)
    assert (await refreshed(session, request)).status == "awaiting_payment"
    [agreement] = await rows(session, Agreement)
    assert agreement.payment_first is True
    assert agreement.signed_on == tehran_today(heartbeat.now_utc())
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, CUSTOMER).text == fa.AGREEMENT_RECORDED_PAYMENT.format(code=code)

    await record_payment(tg, request.id)
    assert (await refreshed(session, request)).status == "in_progress"
    [payment] = await rows(session, Payment)
    assert payment.reference_enc is not None
    assert REFERENCE.encode() not in payment.reference_enc
    assert cipher.decrypt_text(payment.reference_enc, reference_context(request.id)) == REFERENCE
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, CUSTOMER).text == fa.PAYMENT_RECORDED.format(code=code)

    await deliver(tg, request.id, files=2)
    assert (await refreshed(session, request)).status == "delivered"
    [delivery] = await rows(session, Delivery)
    assert delivery.delivered_at is not None
    assert delivery.note_enc is not None
    assert cipher.decrypt_text(delivery.note_enc, note_context(request.id)) == NOTE
    result_files = [a for a in await rows(session, Attachment) if a.delivery_id == delivery.id]
    assert [a.status for a in result_files] == ["accepted", "accepted"]
    assert {a.owner_user_id for a in result_files} == {request.user_id}
    await run_worker(tg, sessionmaker, cipher)
    notice = last_sent(tg, CUSTOMER)
    assert notice.text == fa.RESULT_DELIVERED.format(code=code, note=NOTE)
    assert labels(notice.reply_markup) == [fa.BTN_GET_RESULT_FILES, fa.BTN_MY_REQUESTS]

    tg.clear()
    await tg.press(CUSTOMER, buttons(notice.reply_markup)[fa.BTN_GET_RESULT_FILES])
    assert tg.of_type(SendMessage)[0].text == fa.RESULT_AGAIN.format(
        code=code, note=NOTE, files=fa_digits(2)
    )
    assert labels(tg.of_type(SendMessage)[0].reply_markup) == [
        fa.BTN_MY_REQUESTS,
        fa.BTN_MAIN_MENU,
    ], "a way back (AC-03)"
    sent = tg.of_type(SendDocument)
    assert [d.caption for d in sent] == [
        fa.RESULT_FILE_CAPTION.format(n="۱"),
        fa.RESULT_FILE_CAPTION.format(n="۲"),
    ]
    assert all(d.protect_content is not True for d in sent), "the result is the customer's own"

    await tg.press(LAWYER_TG, s(StaffAct.CLOSE, request.id))
    assert tg.last_screen().text == fa.CLOSE_CONFIRM
    await tap(tg, LAWYER_TG, fa.BTN_CONFIRM_CLOSE)
    assert (await refreshed(session, request)).status == "closed"
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, CUSTOMER).text == fa.REQUEST_CLOSED_NOTICE.format(code=code)

    path = [(e.from_status, e.to_status) for e in await events(session, request)][-5:]
    assert path == [
        ("awaiting_customer_acceptance", "awaiting_agreement"),
        ("awaiting_agreement", "awaiting_payment"),
        ("awaiting_payment", "in_progress"),
        ("in_progress", "delivered"),
        ("delivered", "closed"),
    ]
    for template in (
        "agreement_recorded",
        "payment_recorded",
        "result_delivered",
        "request_closed",
    ):
        [row] = await notices(session, template)
        assert row.status == "sent"
        assert row.request_id == request.id


async def test_agreement_without_payment_first_starts_the_work(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    assert (await refreshed(session, request)).status == "in_progress"
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, CUSTOMER).text == fa.AGREEMENT_RECORDED_START.format(
        code=request.tracking_code
    )
    assert await rows(session, Payment) == []


async def test_agreement_date_must_be_real_not_future_not_before_submission(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await tg.press(LAWYER_TG, s(StaffAct.AGREEMENT, request.id))
    today = tehran_today(heartbeat.now_utc())
    for typed in (
        "فردا",
        "۱۴۰۵/۱۳/۰۱",
        jalali_date(today + timedelta(days=1)),
        jalali_date(today - timedelta(days=400)),
    ):
        tg.clear()
        await tg.send_text(LAWYER_TG, typed)
        assert (tg.last_screen().text or "").startswith(fa.AGREEMENT_DATE_INVALID), typed
    tg.clear()
    await tg.send_text(LAWYER_TG, jalali_date(today))
    assert tg.last_screen().text == fa.AGREEMENT_PAYMENT_PROMPT.format(date=jalali_date(today))
    assert await rows(session, Agreement) == []


async def test_payment_reference_length_and_rewrite(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=True)
    await tg.press(LAWYER_TG, s(StaffAct.PAYMENT, request.id))
    for typed in ("۱۲", "x" * 65):
        await tg.send_text(LAWYER_TG, typed)
        assert (tg.last_screen().text or "").startswith(fa.PAYMENT_REFERENCE_INVALID)
    await tg.send_text(LAWYER_TG, "AB-1")
    await tap(tg, LAWYER_TG, fa.BTN_REWRITE)
    assert tg.last_screen().text == fa.PAYMENT_REFERENCE_PROMPT
    await tg.send_text(LAWYER_TG, REFERENCE)
    assert tg.last_screen().text == fa.PAYMENT_CONFIRM.format(reference=REFERENCE)
    await tap(tg, LAWYER_TG, fa.BTN_CONFIRM_PAYMENT)
    assert (await refreshed(session, request)).status == "in_progress"


async def test_result_needs_a_note_files_wait_and_are_capped(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    await tg.press(LAWYER_TG, s(StaffAct.DELIVER, request.id))
    assert fa.BTN_REVIEW_DELIVERY not in labels(last_inline(tg).reply_markup)
    for i in range(6):
        await tg.send_document(LAWYER_TG, PDF_BYTES, f"r{i}.pdf", unique_id=f"r{i}")
    assert (tg.last_screen().text or "").startswith(fa.DELIVERY_FILE_LIMIT)
    files = [a for a in await rows(session, Attachment) if a.delivery_id is not None]
    assert [a.status for a in files] == ["pending"] * 5, "unsent result files stay pending"
    # Before sending, the customer sees no result and staff see no result document.
    await tg.press(CUSTOMER, GetResult(request_id=request.id).pack())
    assert tg.toasts()[-1] == fa.REQUEST_NOT_FOUND_TOAST
    await tg.send_text(LAWYER_TG, "کوتاه")
    assert (tg.last_screen().text or "").startswith(fa.TEXT_TOO_SHORT.format(min="۱۰"))
    await tg.send_text(LAWYER_TG, NOTE)
    await tap(tg, LAWYER_TG, fa.BTN_REVIEW_DELIVERY)
    assert tg.last_screen().text == fa.DELIVERY_CONFIRM.format(note=NOTE, files="۵")
    send = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_DELIVERY]
    await tg.press(LAWYER_TG, send)
    await tg.press(LAWYER_TG, send)  # a double tap
    assert (await refreshed(session, request)).status == "delivered"
    assert len(await notices(session, "result_delivered")) == 1
    delivered = [e for e in await events(session, request) if e.to_status == "delivered"]
    assert len(delivered) == 1


async def test_only_the_lawyer_delivers_and_closes_the_owner_may_stop(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await owner(session)
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    await tg.press(OWNER_TG, case_button(request.id))
    actions = labels(tg.last_screen().reply_markup)
    assert fa.BTN_CASE_DELIVER not in actions
    assert fa.BTN_CASE_STOP in actions
    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.DELIVER, request.id))
    assert tg.toasts() == [fa.STAFF_ROLE_TOAST]
    await deliver(tg, request.id)
    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.CLOSE_YES, request.id))
    assert tg.toasts() == [fa.STAFF_ROLE_TOAST]
    assert (await refreshed(session, request)).status == "delivered"


async def test_stop_with_a_reason_from_each_open_state(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    stops = []
    for status, reason in (
        ("awaiting_agreement", "no_agreement"),
        ("awaiting_payment", "no_payment"),
        ("in_progress", "office_unable"),
    ):
        request = await accepted(tg, session, sessionmaker, cipher)
        if status != "awaiting_agreement":
            await record_agreement(tg, request.id, payment_first=status == "awaiting_payment")
        assert (await refreshed(session, request)).status == status
        await tg.press(LAWYER_TG, s(StaffAct.STOP, request.id))
        assert tg.last_screen().text == fa.STOP_REASONS_PROMPT
        await tg.press(LAWYER_TG, s(StaffAct.STOP_REASON, request.id, reason))
        yes = s(StaffAct.STOP_YES, request.id, reason)
        await tg.press(LAWYER_TG, yes)
        await tg.press(LAWYER_TG, yes)  # a double tap
        assert (await refreshed(session, request)).status == "cancelled_by_office"
        [stop] = [e for e in await events(session, request) if e.to_status == "cancelled_by_office"]
        assert stop.reason_code == reason
        stops.append((request, reason))
    assert len(await notices(session, "office_stopped")) == 3
    await run_worker(tg, sessionmaker, cipher)
    request, reason = stops[-1]
    notice = last_sent(tg, CUSTOMER)
    assert notice.text == fa.OFFICE_STOPPED.format(
        code=request.tracking_code, reason=fa.STOP_REASON_OFFICE_UNABLE
    )
    assert labels(notice.reply_markup) == [fa.BTN_SUPPORT, fa.BTN_MY_REQUESTS]
    await tg.press(CUSTOMER, ViewRequest(request_id=request.id).pack())
    assert fa.DETAIL_STOP_REASON.format(reason=fa.STOP_REASON_OFFICE_UNABLE) in (
        tg.last_screen().text or ""
    )
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.STOP, request.id))
    assert fa.STOP_REASONS_PROMPT not in tg.texts(), "a stopped case cannot be stopped again"


async def test_customer_cancels_before_acceptance_and_not_after(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await lawyer(session)
    request = await submitted(tg, session)
    await quote(tg, request.id)  # an open offer is withdrawn by the cancel
    await tg.press(CUSTOMER, ViewRequest(request_id=request.id).pack())
    await tap(tg, CUSTOMER, fa.BTN_CANCEL_SUBMITTED)
    assert tg.last_screen().text == fa.CANCEL_REQUEST_CONFIRM
    yes = buttons(tg.last_screen().reply_markup)[fa.BTN_CONFIRM_CANCEL_REQUEST]
    tg.clear()
    await tg.press(CUSTOMER, yes)
    # The status change and its code arrive as a new message; the confirm screen becomes a note.
    [announced] = tg.of_type(SendMessage)
    assert announced.text == fa.REQUEST_CANCELLED.format(code=request.tracking_code)
    assert labels(announced.reply_markup) == [fa.BTN_MY_REQUESTS, fa.BTN_MAIN_MENU]
    assert tg.last_screen().text == fa.REQUEST_CANCELLED_NOTE
    tg.clear()
    await tg.press(CUSTOMER, yes)  # a double tap
    assert tg.toasts() == [fa.CANCEL_NOT_POSSIBLE_TOAST]
    assert (await refreshed(session, request)).status == "cancelled"
    [offer] = await rows(session, Quote)
    assert offer.status == "withdrawn"
    cancels = [e for e in await events(session, request) if e.to_status == "cancelled"]
    assert [(e.actor_type, e.idempotency_key) for e in cancels] == [
        ("customer", f"cancel:{request.id}")
    ]
    [staff_notice] = await notices(session, "request_cancelled_staff")
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, LAWYER_TG).text == fa.REQUEST_CANCELLED_STAFF.format(
        code=request.tracking_code
    )
    assert staff_notice.request_id == request.id
    await tg.press(LAWYER_TG, case_button(request.id))
    assert fa.CASE_CANCELLED_BY_CUSTOMER in (tg.last_screen().text or "")

    after = await accepted(tg, session, sessionmaker, cipher)
    await tg.press(CUSTOMER, ViewRequest(request_id=after.id).pack())
    assert fa.BTN_CANCEL_SUBMITTED not in labels(tg.last_screen().reply_markup)
    tg.clear()
    await tg.press(CUSTOMER, CancelRequest(request_id=after.id, act=CancelAct.YES).pack())
    assert tg.toasts() == [fa.CANCEL_NOT_POSSIBLE_TOAST]
    assert (await refreshed(session, after)).status == "awaiting_agreement"


async def test_cancel_closes_an_open_question(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    await tg.send_text(LAWYER_TG, "لطفاً صفحهٔ دوم قرارداد را هم بفرستید.")
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)
    await tg.press(CUSTOMER, CancelRequest(request_id=request.id, act=CancelAct.YES).pack())
    assert (await refreshed(session, request)).status == "cancelled"
    [info] = await rows(session, InformationRequest)
    assert info.status == "cancelled"


async def test_another_persons_request_cannot_be_cancelled_or_its_result_fetched(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """AC-04 for slice 4 data: user B asks for A's records by id."""
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    await deliver(tg, request.id)
    pending = await submitted(tg, session)
    tg.clear()
    await tg.press(OTHER_CUSTOMER, GetResult(request_id=request.id).pack())
    await tg.press(OTHER_CUSTOMER, CancelRequest(request_id=pending.id, act=CancelAct.YES).pack())
    await tg.press(
        OTHER_CUSTOMER, CancelRequest(request_id=pending.id, act=CancelAct.CONFIRM).pack()
    )
    assert tg.toasts() == [fa.REQUEST_NOT_FOUND_TOAST] * 3
    assert tg.of_type(SendDocument) == []
    assert not any(NOTE in t for t in tg.texts())
    assert (await refreshed(session, pending)).status == "pending_review"


async def test_a_failed_result_notice_is_retried(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """AC-12: the notice of a transition is retried after a network error."""
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    await run_worker(tg, sessionmaker, cipher)
    await deliver(tg, request.id)
    now = heartbeat.now_utc()
    tg.session.failures[SendMessage] = TelegramNetworkError(
        method=SendMessage(chat_id=1, text="x"), message="timeout"
    )
    await run_worker(tg, sessionmaker, cipher, now)
    [notice] = await notices(session, "result_delivered")
    assert (notice.status, notice.attempts) == ("pending", 1)
    assert notice.next_attempt_at - now == timedelta(seconds=30)
    await run_worker(tg, sessionmaker, cipher, notice.next_attempt_at)
    [notice] = await notices(session, "result_delivered")
    assert (notice.status, notice.attempts) == ("sent", 2)
    assert last_sent(tg, CUSTOMER).text == fa.RESULT_DELIVERED.format(
        code=request.tracking_code, note=NOTE
    )


async def test_a_missing_result_file_is_reported_and_the_rest_sent(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    tmp_path: Path,
) -> None:
    await make_service()
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    await deliver(tg, request.id, files=2)
    first = (
        await session.scalars(
            select(Attachment).where(Attachment.delivery_id.is_not(None)).order_by(Attachment.id)
        )
    ).first()
    assert first is not None
    removed = [p for p in (tmp_path / "uploads").rglob("*") if p.name == first.storage_key]
    assert removed
    for path in removed:
        path.unlink()
    tg.clear()
    await tg.press(CUSTOMER, GetResult(request_id=request.id).pack())
    assert fa.RESULT_FILE_MISSING.format(n="۱") in tg.texts()
    assert [d.caption for d in tg.of_type(SendDocument)] == [fa.RESULT_FILE_CAPTION.format(n="۲")]


async def test_an_offer_withdrawn_by_a_cancel_is_not_sent_and_not_counted_as_failed(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """verifier slice 4, F-2: the worker had not sent the offer when the person cancelled."""
    await make_service()
    request = await submitted(tg, session)
    await run_worker(tg, sessionmaker, cipher)  # the staff notice of the new request
    await quote(tg, request.id)
    await tg.press(CUSTOMER, CancelRequest(request_id=request.id, act=CancelAct.YES).pack())
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    assert not any(t.startswith("پیشنهاد") for t in tg.texts() if t)
    assert fa.BTN_ACCEPT_QUOTE not in [
        label for m in tg.of_type(SendMessage) for label in labels(m.reply_markup)
    ]
    [offer_notice] = await notices(session, "quote_offer")
    assert (offer_notice.status, offer_notice.last_error) == ("failed", "obsolete")
    await tg.press(LAWYER_TG, case_button(request.id))
    assert "هشدار" not in (tg.last_screen().text or ""), "not a delivery failure"
