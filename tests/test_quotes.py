"""AC-11 (part 2): the lawyer quotes or declines; the customer accepts or declines; quotes
expire. Each change happens once, from the right state, with its notifications."""

import io

from aiogram.methods import SendMessage
from aiogram.types import ReplyKeyboardRemove
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import OfferAct, OfferButton, StaffAct
from app.crypto import Cipher
from app.models import (
    ConsentRecord,
    ContactDetail,
    PendingInput,
    ProviderLicence,
    Quote,
    RequestStatusEvent,
    ServiceRequest,
)
from app.services import cases as cases_service
from app.services.cases import phone_context, scope_context
from app.services.container import AppServices
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    case_button,
    count,
    labels,
    last_sent,
    later,
    lawyer,
    notices,
    refreshed,
    reply_keyboard,
    rows,
    run_worker,
    s,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, OWNER_TG, MakeService
from tests.form_helpers import buttons
from tests.harness import FakeTelegram

SCOPE = "بررسی کامل قرارداد، یک جلسهٔ مشاوره و پیشنهاد اصلاح بندها."


async def quote(
    tg: FakeTelegram, request_id: int, amount: str = "۱۵٬۰۰۰٬۰۰۰", days: str = "۷ روز"
) -> None:
    await tg.press(LAWYER_TG, case_button(request_id))
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request_id))
    await tg.send_text(LAWYER_TG, amount)
    await tg.send_text(LAWYER_TG, SCOPE)
    await tap(tg, LAWYER_TG, days)
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUOTE)


async def offered(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> tuple[ServiceRequest, Quote]:
    request = await submitted(tg, session)
    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    [offer] = await rows(session, Quote)
    return await refreshed(session, request), offer


async def test_quote_steps_and_offer_to_the_customer(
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
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request.id))
    assert tg.last_screen().text == fa.QUOTE_AMOUNT_PROMPT
    for wrong in ("پانزده میلیون", "0", "-5", "۱۰۰۰۰۰۰۰۰۰۰۰۰"):
        await tg.send_text(LAWYER_TG, wrong)
        assert (tg.last_screen().text or "").startswith("این مبلغ پذیرفته نشد")
    await tg.send_text(LAWYER_TG, "۱۵٬۰۰۰٬۰۰۰")
    assert tg.last_screen().text == fa.QUOTE_SCOPE_PROMPT
    await tap(tg, LAWYER_TG, fa.BTN_BACK)
    assert tg.last_screen().text == fa.QUOTE_AMOUNT_PROMPT
    await tg.send_text(LAWYER_TG, "15000000")
    await tg.send_text(LAWYER_TG, "کوتاه")
    assert (tg.last_screen().text or "").startswith("این متن ذخیره نشد")
    await tg.send_text(LAWYER_TG, SCOPE)
    assert tg.last_screen().text == fa.QUOTE_VALIDITY_PROMPT
    assert labels(tg.last_screen().reply_markup)[:3] == ["۳ روز", "۷ روز", "۱۴ روز"]
    await tap(tg, LAWYER_TG, "۷ روز")
    confirm = tg.last_screen().text or ""
    assert "مبلغ: ۱۵٬۰۰۰٬۰۰۰ تومان" in confirm
    assert SCOPE in confirm
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUOTE)
    assert fa.QUOTE_SENT_STAFF in tg.texts()

    request = await refreshed(session, request)
    assert request.status == "awaiting_customer_acceptance"
    [offer] = await rows(session, Quote)
    assert (offer.amount, offer.currency, offer.status) == (15_000_000, "IRT", "sent")
    assert offer.scope_enc is not None
    assert cipher.decrypt_text(offer.scope_enc, scope_context(request.id)) == SCOPE
    days = (offer.expires_at - offer.created_at).total_seconds() / 86400
    assert 6.99 < days < 7.01

    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    notice = last_sent(tg, CUSTOMER)
    assert "مبلغ: ۱۵٬۰۰۰٬۰۰۰ تومان" in notice.text
    assert SCOPE in notice.text
    assert "پذیرفتن این پیشنهاد به معنای امضای قرارداد یا پرداخت نیست" in notice.text
    assert labels(notice.reply_markup) == [fa.BTN_ACCEPT_QUOTE, fa.BTN_DECLINE_QUOTE]
    assert SCOPE not in log_stream.getvalue()


async def test_accept_then_share_own_phone(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    log_stream: io.StringIO,
) -> None:
    await make_service()
    request, offer = await offered(tg, session, sessionmaker, cipher)
    await tap(tg, CUSTOMER, fa.BTN_ACCEPT_QUOTE)
    assert tg.last_screen().text == fa.QUOTE_ACCEPT_CONFIRM
    confirm = buttons(tg.last_screen().reply_markup)[fa.BTN_CONFIRM_ACCEPT]
    tg.clear()
    await tg.press(CUSTOMER, confirm)
    assert (await refreshed(session, request)).status == "awaiting_agreement"
    phone_ask, accepted = tg.texts()  # the ask is a new message, the screen an edit
    assert phone_ask == fa.PHONE_ASK
    assert accepted.startswith("پیشنهاد را پذیرفتید.")
    keyboard = reply_keyboard(tg)
    assert keyboard is not None
    assert keyboard.keyboard[0][0].request_contact is True
    assert [row[0].text for row in keyboard.keyboard] == [fa.BTN_SHARE_PHONE, fa.BTN_NO_PHONE]
    assert len(await notices(session, "quote_accepted")) == 1
    offer = (await rows(session, Quote))[0]
    assert offer.status == "accepted"

    # Someone else's contact is refused; one's own is stored encrypted with its consent.
    await tg.send_contact(CUSTOMER, "+989120000001", contact_user_id=555)
    assert tg.last_screen().text == fa.PHONE_NOT_OWN
    assert await count(session, ContactDetail) == 0
    tg.clear()
    await tg.send_contact(CUSTOMER, "+989121234567", contact_user_id=CUSTOMER)
    assert tg.texts() == [fa.PHONE_SAVED, fa.MAIN_MENU]
    assert isinstance(tg.of_type(SendMessage)[0].reply_markup, ReplyKeyboardRemove)
    [contact] = await rows(session, ContactDetail)
    assert b"912" not in contact.phone_enc
    assert cipher.decrypt_text(contact.phone_enc, phone_context(request.id)) == "+989121234567"
    consent = await session.get(ConsentRecord, contact.consent_record_id)
    assert consent is not None
    assert (consent.consent_type, consent.version) == ("phone_contact", 1)
    assert "+98912" not in log_stream.getvalue()

    # The lawyer sees the phone in the case.
    tg.clear()
    await tg.press(LAWYER_TG, case_button(request.id))
    assert "تلفن مراجع (با رضایت خودش): +989121234567" in tg.of_type(SendMessage)[-1].text


async def test_phone_can_be_declined_and_is_not_asked_again(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    _, offer = await offered(tg, session, sessionmaker, cipher)
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    tg.clear()
    await tg.send_text(CUSTOMER, fa.BTN_NO_PHONE)
    assert tg.texts() == [fa.PHONE_DECLINED, fa.MAIN_MENU]
    assert await count(session, PendingInput) == 0
    await tg.send_contact(CUSTOMER, "+989121234567", contact_user_id=CUSTOMER)
    assert await count(session, ContactDetail) == 0, "no phone question is waiting"


async def test_decline_closes_the_request(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request, _ = await offered(tg, session, sessionmaker, cipher)
    await tap(tg, CUSTOMER, fa.BTN_DECLINE_QUOTE)
    assert tg.last_screen().text == fa.QUOTE_DECLINE_CONFIRM
    await tap(tg, CUSTOMER, fa.BTN_CONFIRM_DECLINE)
    assert tg.last_screen().text == fa.QUOTE_DECLINED.format(code=request.tracking_code)
    assert (await refreshed(session, request)).status == "quote_rejected"
    assert (await rows(session, Quote))[0].status == "rejected"
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, LAWYER_TG).text == fa.QUOTE_DECLINED_STAFF.format(
        code=request.tracking_code
    )


async def test_accept_counts_once_and_decline_after_accept_is_refused(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request, offer = await offered(tg, session, sessionmaker, cipher)
    accept = OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack()
    await tg.press(CUSTOMER, accept)
    tg.clear()
    await tg.press(CUSTOMER, accept)
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.DECLINE_YES).pack())
    assert tg.toasts() == [fa.QUOTE_NOT_OPEN_TOAST, fa.QUOTE_NOT_OPEN_TOAST]
    events = [e for e in await rows(session, RequestStatusEvent) if e.actor_type == "customer"]
    assert [e.to_status for e in events] == ["pending_review", "awaiting_agreement"]
    assert len(await notices(session, "quote_accepted")) == 1
    assert (await refreshed(session, request)).status == "awaiting_agreement"


async def test_worker_expires_an_offer_and_both_sides_are_told(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request, offer = await offered(tg, session, sessionmaker, cipher)
    tg.clear()
    await run_worker(tg, sessionmaker, cipher, later(days=6))
    assert (await refreshed(session, request)).status == "awaiting_customer_acceptance"
    await run_worker(tg, sessionmaker, cipher, later(days=7, hours=1))
    assert (await refreshed(session, request)).status == "quote_expired"
    assert (await rows(session, Quote))[0].status == "expired"
    await run_worker(tg, sessionmaker, cipher, later(days=7, hours=1))
    assert last_sent(tg, CUSTOMER).text == fa.QUOTE_EXPIRED_NOTICE.format(
        code=request.tracking_code
    )
    assert last_sent(tg, LAWYER_TG).text == fa.QUOTE_EXPIRED_STAFF.format(
        code=request.tracking_code
    )
    tg.clear()
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    assert tg.toasts() == [fa.QUOTE_NOT_OPEN_TOAST]

    # The lawyer may send a new offer; only one offer is open at a time.
    await quote(tg, request.id, amount="18000000", days="۱۴ روز")
    assert (await refreshed(session, request)).status == "awaiting_customer_acceptance"
    assert [q.status for q in await rows(session, Quote)] == ["expired", "sent"]


async def test_accepting_a_late_offer_expires_it_in_the_same_step(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """The worker has not run yet, but the time has passed: acceptance is refused."""
    await make_service()
    request, offer = await offered(tg, session, sessionmaker, cipher)
    await session.execute(
        update(Quote).where(Quote.id == offer.id).values(expires_at=later(hours=-1))
    )
    await session.commit()
    tg.clear()
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    assert tg.toasts() == [fa.QUOTE_NOT_OPEN_TOAST]
    assert (await refreshed(session, request)).status == "quote_expired"
    assert len(await notices(session, "quote_expired")) == 1


async def test_quote_refused_when_the_licence_is_no_longer_valid(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request.id))
    await tg.send_text(LAWYER_TG, "15000000")
    await tg.send_text(LAWYER_TG, SCOPE)
    await tap(tg, LAWYER_TG, "۷ روز")
    await session.execute(update(ProviderLicence).values(status="revoked"))
    await session.commit()
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUOTE)
    assert tg.last_screen().text == fa.QUOTE_LICENCE_INVALID
    assert await count(session, Quote) == 0
    assert (await refreshed(session, request)).status == "pending_review"


async def test_quote_only_from_review_or_after_expiry(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await session.execute(update(ServiceRequest).values(status="needs_information"))
    await session.commit()
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request.id))
    assert tg.toasts() == [fa.STAFF_STALE_TOAST]
    outcome = await services.cases.quote(
        session, await lawyer(session), request.id, amount=1, scope=SCOPE, days=7, now=later()
    )
    assert isinstance(outcome, cases_service.Stale)
    assert await count(session, Quote) == 0


async def test_reject_with_a_reason(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, case_button(request.id))
    await tg.press(LAWYER_TG, s(StaffAct.REJECT, request.id))
    assert tg.last_screen().text == fa.REJECT_REASONS_PROMPT
    await tap(tg, LAWYER_TG, fa.REASON_CONFLICT)
    assert tg.last_screen().text == fa.REJECT_CONFIRM.format(reason=fa.REASON_CONFLICT)
    reject = buttons(tg.last_screen().reply_markup)[fa.BTN_CONFIRM_REJECT]
    await tg.press(LAWYER_TG, reject)
    assert fa.REJECT_DONE_STAFF in tg.texts()
    tg.clear()
    await tg.press(LAWYER_TG, reject)
    assert tg.toasts() == [fa.STAFF_STALE_TOAST]
    request = await refreshed(session, request)
    assert request.status == "rejected"
    [event] = [e for e in await rows(session, RequestStatusEvent) if e.actor_type == "staff"]
    assert event.reason_code == "conflict"
    assert event.actor_staff_id is not None
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, CUSTOMER).text == fa.REQUEST_REJECTED.format(
        code=request.tracking_code, reason=fa.REASON_CONFLICT
    )
    tg.clear()
    await tg.press(OWNER_TG, case_button(request.id))
    case = tg.of_type(SendMessage)[-1]
    assert f"دلیل نپذیرفتن: {fa.REASON_CONFLICT}" in case.text
    assert fa.BTN_CASE_REJECT not in labels(case.reply_markup)
    assert await session.scalar(select(Quote.id)) is None
