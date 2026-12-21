"""AC-21: the person deletes their own data (docs/ux/flows.md, برش ۵, ح۱-ح۵).

Deletion removes what we store, keeps an unlinked skeleton for the office's accounts, waits
while the office is working on a request, and a stale or forged button changes nothing.
"""

from aiogram.methods import EditMessageText, SendMessage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import DeleteAct, DeleteData, Nav, OfferAct, OfferButton, Screen, StaffAct
from app.crypto import Cipher
from app.models import (
    Attachment,
    ConsentRecord,
    ErasureRecord,
    FormDraft,
    InformationRequest,
    Notification,
    PendingInput,
    Quote,
    ReferralEvent,
    SupportMessage,
    SupportTicket,
    User,
)
from app.repositories.cases import OBSOLETE
from app.storage import FileStorage
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    OTHER_CUSTOMER,
    case_button,
    labels,
    last_inline,
    later,
    notices,
    refreshed,
    rows,
    run_worker,
    s,
    sent_to,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, MakeService
from tests.form_helpers import buttons, open_form
from tests.harness import FakeTelegram
from tests.test_information_request import ANSWER
from tests.test_information_request import ask as ask_question
from tests.test_quotes import quote
from tests.test_support import open_ticket

ASK = DeleteData(act=DeleteAct.ASK).pack()


async def user_row(session: AsyncSession, user_id: int) -> User:
    found = await session.get(User, user_id, populate_existing=True)
    assert found is not None
    return found


async def ask(tg: FakeTelegram, user: int = CUSTOMER) -> EditMessageText | SendMessage:
    await tg.press(user, Nav(screen=Screen.PRIVACY).pack())
    await tap(tg, user, fa.BTN_DELETE_MY_DATA)
    return last_inline(tg)


async def test_deletion_erases_what_we_store_and_keeps_an_unlinked_skeleton(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    upload_storage: FileStorage,
) -> None:
    await make_service()
    await tg.send_text(CUSTOMER, "/start tg_channel")
    request = await submitted(tg, session)  # pending_review, one document, intake consent
    await open_ticket(tg, files=1)
    await open_form(tg, CUSTOMER)  # a second, unfinished form
    [ticket] = list(await rows(session, SupportTicket))
    keys = [a.storage_key for a in await rows(session, Attachment)]
    assert keys
    assert all(upload_storage.read(k) is not None for k in keys)
    customer = request.user_id

    screen = await ask(tg)
    assert screen.text == fa.DELETE_CONFIRM.format(pending=fa.DELETE_CONFIRM_PENDING.format(n="۱"))
    assert labels(screen.reply_markup) == [fa.BTN_CONFIRM_DELETE, fa.BTN_BACK]
    confirm = buttons(screen.reply_markup)[fa.BTN_CONFIRM_DELETE]
    tg.clear()
    await tg.press(CUSTOMER, confirm)

    # A new message says what happened; the screen becomes a note pointing to it.
    done = sent_to(tg, CUSTOMER)[-1]
    assert done.text == fa.DELETE_DONE.format(cancelled=fa.DELETE_DONE_CANCELLED.format(n="۱"))
    assert labels(done.reply_markup) == [fa.BTN_MAIN_MENU]
    assert tg.of_type(EditMessageText)[-1].text == fa.DELETE_DONE_NOTE

    # The request: cancelled, content gone, skeleton kept.
    request = await refreshed(session, request)
    assert request.status == "cancelled"
    assert request.answers_enc is None
    assert request.erased_at is not None
    assert request.tracking_code
    for attachment in await rows(session, Attachment):
        assert attachment.status == "deleted"
        assert attachment.original_name_enc is None
        assert attachment.telegram_file_unique_id.startswith("erased:")
    assert all(upload_storage.read(k) is None for k in keys), "files removed from disk"
    # The ticket: closed, messages wiped.
    ticket_now = await session.get(SupportTicket, ticket.id, populate_existing=True)
    assert ticket_now is not None
    assert ticket_now.status == "closed"
    assert ticket_now.erased_at is not None
    assert all(m.body_enc is None for m in await rows(session, SupportMessage))
    # The person.
    person = await user_row(session, customer)
    assert (person.telegram_user_id, person.status, person.first_source_code) == (
        None,
        "deleted",
        None,
    )
    assert person.erased_at is not None
    assert not [r for r in await rows(session, ConsentRecord) if r.user_id == customer]
    assert not [r for r in await rows(session, ReferralEvent) if r.user_id == customer]
    assert not [d for d in await rows(session, FormDraft) if d.user_id == customer]
    erased = {(e.kind, e.target_id, e.reason) for e in await rows(session, ErasureRecord)}
    assert {("user", customer, "person"), ("request", request.id, "person")} <= erased
    assert ("ticket", ticket.id, "person") in erased

    # Staff still hear about the cancellation; nothing more goes to the person.
    tg.clear()
    await run_worker(tg, sessionmaker, cipher)
    [cancelled] = await notices(session, "request_cancelled_staff")
    assert cancelled.status == "sent"
    assert sent_to(tg, LAWYER_TG)
    assert not sent_to(tg, CUSTOMER)
    to_person = [n for n in await rows(session, Notification) if n.recipient_user_id == customer]
    assert all(n.status != "pending" for n in to_person)
    assert all(n.last_error == OBSOLETE for n in to_person if n.status == "failed")


async def test_a_second_tap_or_an_old_button_changes_nothing(
    tg: FakeTelegram, session: AsyncSession
) -> None:
    await tg.send_text(CUSTOMER, "/start")
    screen = await ask(tg)
    confirm = buttons(screen.reply_markup)[fa.BTN_CONFIRM_DELETE]
    await tg.press(CUSTOMER, confirm)
    tg.clear()
    await tg.press(CUSTOMER, confirm)
    assert tg.toasts() == [fa.DELETE_NOTHING_TOAST]
    assert not tg.of_type(SendMessage)
    # Coming back makes a fresh record with the Telegram id only (DELETE_DONE says so).
    users = list(await rows(session, User))
    assert [u.status for u in users] == ["deleted", "active"]
    assert users[1].telegram_user_id == CUSTOMER
    assert [e.kind for e in await rows(session, ErasureRecord)] == ["user"]


async def test_another_persons_button_deletes_nothing(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """User A's confirm button pressed by user B (as a forged callback would be)."""
    await make_service()
    request = await submitted(tg, session)
    screen = await ask(tg)
    confirm = buttons(screen.reply_markup)[fa.BTN_CONFIRM_DELETE]
    await tg.send_text(OTHER_CUSTOMER, "/start")
    tg.clear()
    await tg.press(OTHER_CUSTOMER, confirm)
    assert tg.toasts() == [fa.DELETE_NOTHING_TOAST]
    assert (await refreshed(session, request)).answers_enc is not None
    assert {u.status for u in await rows(session, User)} == {"active"}
    assert not list(await rows(session, ErasureRecord))


async def test_deletion_waits_while_the_office_is_working(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    early = await ask(tg)  # drawn while the request was still pending
    stale_confirm = buttons(early.reply_markup)[fa.BTN_CONFIRM_DELETE]
    # The steps of test_fulfilment.accepted, on this request: offer, accept, no phone.
    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    offer = (await rows(session, Quote))[-1]
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    await tg.send_text(CUSTOMER, fa.BTN_NO_PHONE)
    request = await refreshed(session, request)
    assert request.status == "awaiting_agreement"

    screen = await ask(tg)
    assert screen.text == fa.DELETE_BLOCKED.format(codes=f"<code>{request.tracking_code}</code>")
    assert labels(screen.reply_markup) == [fa.BTN_SUPPORT, fa.BTN_BACK]
    # The confirm button from before the offer was accepted refuses too.
    await tg.press(CUSTOMER, stale_confirm)
    assert last_inline(tg).text == screen.text
    request = await refreshed(session, request)
    assert request.status == "awaiting_agreement"
    assert request.answers_enc is not None
    assert not list(await rows(session, ErasureRecord))


async def test_a_changed_number_of_pending_requests_asks_again(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await tg.send_text(CUSTOMER, "/start")
    screen = await ask(tg)
    assert screen.text == fa.DELETE_CONFIRM.format(pending="")
    confirm = buttons(screen.reply_markup)[fa.BTN_CONFIRM_DELETE]
    request = await submitted(tg, session)
    tg.clear()
    await tg.press(CUSTOMER, confirm)
    assert tg.toasts() == [fa.DELETE_CHANGED_TOAST]
    assert last_inline(tg).text == fa.DELETE_CONFIRM.format(
        pending=fa.DELETE_CONFIRM_PENDING.format(n="۱")
    )
    assert (await refreshed(session, request)).status == "pending_review"


async def test_active_staff_are_refused(tg: FakeTelegram, make_service: MakeService) -> None:
    await make_service()
    screen = await ask(tg, LAWYER_TG)
    assert screen.text == fa.DELETE_STAFF_REFUSED
    assert labels(screen.reply_markup) == [fa.BTN_BACK]


async def test_every_deletion_screen_leads_back_to_the_menu(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """AC-03 re-check for the slice 5 screens."""
    await make_service()
    await tg.send_text(CUSTOMER, "/start")
    await ask(tg)
    await tap(tg, CUSTOMER, fa.BTN_BACK)  # ح۲ → ح۱
    assert labels(last_inline(tg).reply_markup) == [fa.BTN_DELETE_MY_DATA, fa.BTN_BACK]
    await tap(tg, CUSTOMER, fa.BTN_BACK)  # ح۱ → menu
    assert last_inline(tg).text == fa.MAIN_MENU
    await tg.send_text(CUSTOMER, "/privacy")
    assert fa.BTN_DELETE_MY_DATA in labels(last_inline(tg).reply_markup)
    await tg.send_text(CUSTOMER, "/menu")
    assert last_inline(tg).text == fa.MAIN_MENU


async def test_an_expired_offer_is_cancelled_with_what_staff_were_writing(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """quote_expired is still open (verifier slice 5, F1): deletion cancels it and the lawyer
    is told. The question, its answer and the lawyer's unfinished new offer go too (F6)."""
    await make_service()
    request = await submitted(tg, session)
    await ask_question(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    await tap(tg, CUSTOMER, fa.BTN_ANSWER)
    await tg.send_text(CUSTOMER, ANSWER)
    await tap(tg, CUSTOMER, fa.BTN_SEND_ANSWER)
    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    await run_worker(tg, sessionmaker, cipher, later(days=7, hours=1))
    assert (await refreshed(session, request)).status == "quote_expired"
    # The lawyer starts a new offer and leaves it half written.
    await tg.press(LAWYER_TG, case_button(request.id))
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request.id))
    await tg.send_text(LAWYER_TG, "۱۲٬۰۰۰٬۰۰۰")
    assert [i.target_id for i in await rows(session, PendingInput) if i.kind == "quote"] == [
        request.id
    ]

    screen = await ask(tg)
    assert screen.text == fa.DELETE_CONFIRM.format(pending=fa.DELETE_CONFIRM_PENDING.format(n="۱"))
    await tg.press(CUSTOMER, buttons(screen.reply_markup)[fa.BTN_CONFIRM_DELETE])

    request = await refreshed(session, request)
    assert (request.status, request.answers_enc) == ("cancelled", None)
    [info] = await rows(session, InformationRequest)
    assert (info.question_enc, info.answer_enc) == (None, None)
    assert all(q.scope_enc is None for q in await rows(session, Quote))
    assert not await rows(session, PendingInput)
    assert len(await notices(session, "request_cancelled_staff")) == 1
    # The lawyer's old button cannot send an offer to the deleted person.
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request.id))
    assert not [i for i in await rows(session, PendingInput) if i.kind == "quote"]
