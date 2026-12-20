"""Slice 4: OWNER notices (licence expiry, outage), backlog fixes F2, F14, F16, button sizes,
and the AC-03 re-check over the new screens."""

import argparse
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import cli
from app.bot.callbacks import (
    CancelAct,
    CancelRequest,
    GetResult,
    InputAct,
    InputButton,
    Nav,
    OfferAct,
    OfferButton,
    OpenAnswer,
    Screen,
    Staff,
    StaffAct,
    TicketAct,
    TicketButton,
    ViewRequest,
)
from app.config import Settings
from app.crypto import Cipher
from app.models import (
    Attachment,
    ContactDetail,
    InformationRequest,
    PendingInput,
    ProviderLicence,
    Quote,
    SupportTicket,
)
from app.persian import fa_digits, jalali_date, jalali_datetime, tehran_today
from app.repositories import heartbeat as hb_repo
from app.services import heartbeat, inputs, lawyers, reminders
from app.services.container import AppServices
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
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
    staff,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, OWNER_TG, PDF_BYTES, MakeService
from tests.form_helpers import buttons
from tests.harness import FakeTelegram
from tests.test_fulfilment import accepted, record_agreement
from tests.test_quotes import quote
from tests.test_support import OPERATOR_TG, open_ticket


# OWNER notices
async def test_licence_reminders_at_30_and_7_days_once_each(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service(valid_days=25)
    now = heartbeat.now_utc()
    for _ in range(2):
        await reminders.licence_reminders(session, now)
    [first] = await notices(session, "licence_expiring")
    assert first.idempotency_key.endswith(":30:" + str(first.recipient_user_id))
    await run_worker(tg, sessionmaker, cipher)
    [licence] = await rows(session, ProviderLicence)
    left = (licence.valid_until - tehran_today(now)).days
    notice = last_sent(tg, OWNER_TG)
    assert notice.text == fa.LICENCE_EXPIRING_OWNER.format(
        name="وکیل آزمایشی", date=jalali_date(licence.valid_until), days=fa_digits(left)
    )
    assert labels(notice.reply_markup) == [fa.BTN_STAFF_LAWYERS]
    for _ in range(2):
        await reminders.licence_reminders(session, now + timedelta(days=20))
    assert len(await notices(session, "licence_expiring")) == 2


async def test_no_reminder_after_a_renewal_is_verified(
    make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    await make_service(valid_days=25)
    [old] = await rows(session, ProviderLicence)
    new = await lawyers.add_licence(
        session,
        provider_id=old.provider_id,
        licence_number="L-2",
        issuing_body="کانون",
        valid_until=old.valid_until + timedelta(days=365),
    )
    assert new.status == "pending"
    the_owner = await owner(session)
    assert await lawyers.verify_licence(session, the_owner, new.id, heartbeat.now_utc()) == "ok"
    assert await reminders.licence_reminders(session, heartbeat.now_utc()) == 0
    assert await notices(session, "licence_expiring") == []


async def test_add_licence_from_the_cli(
    make_service: MakeService,
    session: AsyncSession,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """verifier F7: a renewal for an existing lawyer, pending until the OWNER verifies it."""
    await make_service()
    [old] = await rows(session, ProviderLicence)
    today = tehran_today(heartbeat.now_utc())

    def args(provider_id: int, valid_until: str) -> argparse.Namespace:
        return argparse.Namespace(
            provider_id=provider_id,
            licence_number="L-2",
            issuer="کانون",
            valid_until=valid_until,
        )

    future = jalali_date(today + timedelta(days=400))
    assert await cli.add_licence(settings, args(old.provider_id, to_latin(future))) == 0
    assert await cli.add_licence(settings, args(999_999, to_latin(future))) == 2
    past = to_latin(jalali_date(today - timedelta(days=1)))
    assert await cli.add_licence(settings, args(old.provider_id, past)) == 2
    assert await cli.add_licence(settings, args(old.provider_id, "1404/12/30")) == 2
    err = capsys.readouterr().err
    assert "no provider with id 999999" in err
    assert "has passed" in err
    licences = await rows(session, ProviderLicence)
    assert [(lic.licence_number, lic.status) for lic in licences] == [
        ("L-1", "verified"),
        ("L-2", "pending"),
    ]


async def test_owner_told_after_an_outage(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await owner(session)
    now = heartbeat.now_utc()
    for gap, lost in (
        (timedelta(minutes=5), None),
        (timedelta(hours=2), False),
        (timedelta(hours=21), True),
    ):
        await hb_repo.start(session, "bot", now - gap)
        await hb_repo.beat(session, "bot", now - gap, telegram_ok=True)
        await session.commit()
        tg.clear()
        await heartbeat.on_startup(sessionmaker, now)
        await run_worker(tg, sessionmaker, cipher)
        sent = [m for m in tg.texts() if m.startswith("ربات مدتی خاموش بود")]
        if lost is None:
            assert sent == []
            continue
        expected = fa.BOT_WAS_DOWN_OWNER.format(
            since=jalali_datetime(now - gap), until=jalali_datetime(now)
        )
        if lost:
            expected += "\n\n" + fa.BOT_UPDATES_MAYBE_LOST
        assert sent == [expected]


# F2: an answer file is not shown to staff before the answer is sent
async def test_answer_files_stay_hidden_until_the_answer_is_sent(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await tg.press(LAWYER_TG, s(StaffAct.ASK, request.id))
    await tg.send_text(LAWYER_TG, "لطفاً صفحهٔ امضای قرارداد را بفرستید.")
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)
    [info] = await rows(session, InformationRequest)
    await tg.press(CUSTOMER, OpenAnswer(info_id=info.id).pack())
    await tg.send_document(CUSTOMER, PDF_BYTES, "page.pdf", unique_id="ans1")
    send_answer = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_ANSWER]
    pending = [a for a in await rows(session, Attachment) if a.information_request_id]
    assert [a.status for a in pending] == ["pending"]
    await tg.press(LAWYER_TG, case_button(request.id))
    assert fa.BTN_CASE_DOC.format(n="۲") not in labels(tg.last_screen().reply_markup)
    await tg.press(CUSTOMER, send_answer)
    sent = [a for a in await rows(session, Attachment) if a.information_request_id]
    assert [a.status for a in sent] == ["accepted"]
    await tg.press(LAWYER_TG, case_button(request.id))
    assert fa.BTN_CASE_DOC.format(n="۲") in labels(tg.last_screen().reply_markup)


# F16: accepting another offer keeps a half-written answer
async def test_accepting_an_offer_keeps_a_half_written_answer(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    asked = await submitted(tg, session)
    offered = await submitted(tg, session)
    await tg.press(LAWYER_TG, s(StaffAct.ASK, asked.id))
    await tg.send_text(LAWYER_TG, "لطفاً صفحهٔ امضای قرارداد را بفرستید.")
    await tap(tg, LAWYER_TG, fa.BTN_SEND_QUESTION)
    await quote(tg, offered.id)
    [info] = await rows(session, InformationRequest)
    [offer] = await rows(session, Quote)
    draft = "صفحهٔ امضا را فردا از دفتر املاک می‌گیرم و می‌فرستم."
    await tg.press(CUSTOMER, OpenAnswer(info_id=info.id).pack())
    await tg.send_text(CUSTOMER, draft)
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    current = await session.scalar(select(PendingInput).where(PendingInput.kind == "phone"))
    assert current is not None, "the phone question replaced the answer input"
    await tg.send_text(CUSTOMER, fa.BTN_NO_PHONE)
    await tg.press(CUSTOMER, OpenAnswer(info_id=info.id).pack())
    assert draft in (tg.last_screen().text or "")
    # and staff do not see the unsent draft
    await tg.press(LAWYER_TG, case_button(asked.id))
    assert draft not in (tg.last_screen().text or "")


# F14: phone replies say what happened
async def test_phone_replies_without_a_question_or_for_a_known_number(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    services: AppServices,
) -> None:
    await make_service()
    await tg.send_contact(CUSTOMER, "+989120000000", CUSTOMER)
    await tg.send_text(CUSTOMER, fa.BTN_NO_PHONE)
    assert [t for t in tg.texts() if t.startswith("اکنون پرسشی")] == [fa.PHONE_NOT_ASKED] * 2
    request = await accepted(tg, session, sessionmaker, cipher)  # declines the phone
    await services.inputs.start(session, request.user_id, inputs.PHONE, request.id)
    await session.commit()
    tg.clear()
    await tg.send_contact(CUSTOMER, "+989120000000", CUSTOMER)
    assert tg.texts()[0] == fa.PHONE_SAVED
    [contact] = await rows(session, ContactDetail)
    assert contact.consent_record_id is not None
    # The question comes back (an old message, a second device): the number is kept once.
    await services.inputs.start(session, request.user_id, inputs.PHONE, request.id)
    await session.commit()
    tg.clear()
    await tg.send_contact(CUSTOMER, "+989120000001", CUSTOMER)
    assert tg.texts()[0] == fa.PHONE_ALREADY_SAVED
    assert len(await rows(session, ContactDetail)) == 1


# Buttons
def to_latin(text: str) -> str:
    return text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))


def test_slice4_callback_data_fits_at_its_largest() -> None:
    largest = 2**63 - 1
    packed = [Staff(act=act, id=largest, val="z" * 20).pack() for act in StaffAct]
    packed += [InputButton(input_id=largest, act=act, val="9" * 20).pack() for act in InputAct]
    packed += [CancelRequest(request_id=largest, act=act).pack() for act in CancelAct]
    packed += [TicketButton(ticket_id=largest, act=act).pack() for act in TicketAct]
    packed.append(GetResult(request_id=largest).pack())
    for data in packed:
        assert len(data.encode()) <= 64, data


# AC-03 re-check
async def test_every_slice4_screen_has_a_way_out_and_menu_closes_inputs(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    exits = {
        fa.BTN_STAFF_HOME,
        fa.BTN_MAIN_MENU,
        fa.BTN_BACK,
        fa.BTN_CANCEL,
        fa.BTN_CASE_BACK,
        fa.BTN_TICKET_BACK,
        fa.BTN_MY_REQUESTS,
        fa.BTN_SUPPORT,
    }
    await make_service()
    await staff(session, OPERATOR_TG, "OPERATOR")
    agreed = await accepted(tg, session, sessionmaker, cipher)
    paying = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, paying.id, payment_first=True)
    working = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, working.id, payment_first=False)
    fresh = await submitted(tg, session)
    await open_ticket(tg)
    [ticket] = await rows(session, SupportTicket)

    async def check(user: int, data: str) -> None:
        await tg.press(user, data)
        shown = set(labels(last_inline(tg).reply_markup))
        assert shown & exits, (data, shown)
        await tg.send_text(user, "/menu")
        assert tg.last_screen().text == fa.MAIN_MENU, data
        focused = select(PendingInput.id).where(PendingInput.is_focused)
        assert await session.scalar(focused) is None, data

    for data in (
        s(StaffAct.AGREEMENT, agreed.id),
        s(StaffAct.PAYMENT, paying.id),
        s(StaffAct.DELIVER, working.id),
        s(StaffAct.STOP, working.id),
        s(StaffAct.STOP_REASON, working.id, "office_unable"),
        s(StaffAct.SUPPORT),
        s(StaffAct.SUPPORT, val="open"),
        s(StaffAct.TICKET, ticket.id),
        s(StaffAct.TICKET_REPLY, ticket.id),
        s(StaffAct.TICKET_CLOSE, ticket.id),
    ):
        await check(LAWYER_TG if "s:u" not in data else OPERATOR_TG, data)
    for data in (
        Nav(screen=Screen.SUPPORT).pack(),
        Nav(screen=Screen.NEW_TICKET).pack(),
        TicketButton(ticket_id=ticket.id, act=TicketAct.VIEW).pack(),
        TicketButton(ticket_id=ticket.id, act=TicketAct.REPLY).pack(),
        TicketButton(ticket_id=ticket.id, act=TicketAct.CLOSE).pack(),
        CancelRequest(request_id=fresh.id, act=CancelAct.CONFIRM).pack(),
        ViewRequest(request_id=fresh.id).pack(),
    ):
        await check(CUSTOMER, data)
    # The message step of a new ticket, which takes text.
    await tg.press(CUSTOMER, Nav(screen=Screen.NEW_TICKET).pack())
    await tap(tg, CUSTOMER, fa.CATEGORY_OTHER)
    assert fa.BTN_CANCEL in labels(last_inline(tg).reply_markup)
    await tg.send_text(CUSTOMER, "/menu")
    assert tg.last_screen().text == fa.MAIN_MENU
    assert (await refreshed(session, fresh)).status == "pending_review"


# F8: the OWNER-only reads check the role in the service, not only in the handler
async def test_owner_only_reads_refuse_other_roles_in_the_service(
    make_service: MakeService, session: AsyncSession
) -> None:
    from app.models import LegalService, Provider
    from app.services import staff as staff_service

    await make_service()
    boss = await owner(session)
    service = (await rows(session, LegalService))[0]
    provider = (await rows(session, Provider))[0]
    [licence] = await rows(session, ProviderLicence)
    now = heartbeat.now_utc()
    assert (await lawyers.overview(session, boss, now))[1]
    assert await lawyers.provider_detail(session, boss, provider.id, now) is not None
    assert await lawyers.service_detail(session, boss, service.id, now) is not None
    assert await staff_service.team(session, boss)
    the_lawyer = await lawyer(session)
    others = [
        the_lawyer,
        await staff(session, OPERATOR_TG, "OPERATOR"),
        await staff(session, 900_011, "CONTENT_EDITOR"),
    ]
    for viewer in others:
        services_, providers = await lawyers.overview(session, viewer, now)
        assert (list(services_), providers) == ([], []), viewer.role
        assert await lawyers.provider_detail(session, viewer, provider.id, now) is None
        assert await lawyers.service_detail(session, viewer, service.id, now) is None
        assert await lawyers.provider_of_licence(session, viewer, licence.id, now) is None
        assert list(await staff_service.team(session, viewer)) == []
        assert await staff_service.member(session, viewer, boss.id) is None


# AC-04: slice 4 case buttons pressed by staff who may not act on the case
async def test_slice4_case_actions_refused_for_other_staff(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    await make_service(code="other", title="خدمت دیگر", lawyer_tg=900_020)
    await staff(session, OPERATOR_TG, "OPERATOR")
    await staff(session, 900_011, "CONTENT_EDITOR")
    agreed = await accepted(tg, session, sessionmaker, cipher)
    working = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, working.id, payment_first=False)
    tg.clear()
    for intruder in (OPERATOR_TG, 900_011, 900_020, CUSTOMER):
        for data in (
            s(StaffAct.AGREEMENT, agreed.id),
            s(StaffAct.PAYMENT, agreed.id),
            s(StaffAct.STOP_YES, agreed.id, "no_agreement"),
            s(StaffAct.DELIVER, working.id),
            s(StaffAct.CLOSE_YES, working.id),
            s(StaffAct.STOP_YES, working.id, "office_unable"),
        ):
            await tg.press(intruder, data)
    assert (await refreshed(session, agreed)).status == "awaiting_agreement"
    assert (await refreshed(session, working)).status == "in_progress"
    shown = " ".join(t for t in tg.texts() if t)
    assert agreed.tracking_code not in shown
    assert working.tracking_code not in shown
    assert await notices(session, "office_stopped") == []
