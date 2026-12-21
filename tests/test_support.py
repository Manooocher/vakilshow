"""Support tickets (docs/ux/flows.md, برش ۴, ش۱-ش۱۴ and ت۱-ت۱۲): one person sees only
their own tickets; staff see them by role; every message is encrypted; limits hold."""

import asyncio

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendDocument, SendMessage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import (
    InputAct,
    InputButton,
    Nav,
    Screen,
    StaffAct,
    TicketAct,
    TicketButton,
)
from app.crypto import Cipher
from app.models import (
    Attachment,
    DocumentAccessLog,
    PendingMessageDeletion,
    SupportMessage,
    SupportTicket,
)
from app.services import heartbeat
from app.services import staff as staff_service
from app.services import support as support_service
from app.services.container import AppServices
from app.services.support import body_context
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    OTHER_CUSTOMER,
    labels,
    last_inline,
    last_sent,
    lawyer,
    notices,
    owner,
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

OPERATOR_TG = 900_010
EDITOR_TG = 900_011
MESSAGE = "سلام. فایل نمونهٔ قرارداد اجاره باز نمی‌شود؛ لطفاً راهنمایی کنید."
ANSWER = "فایل دوباره بارگذاری شد؛ لطفاً یک بار دیگر از بخش فایل‌ها بگیرید."


async def open_ticket(
    tg: FakeTelegram,
    user_id: int = CUSTOMER,
    category: str = fa.CATEGORY_BOT,
    *,
    text: str = MESSAGE,
    files: int = 0,
) -> None:
    await tg.press(user_id, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, user_id, fa.BTN_NEW_TICKET)
    await tap(tg, user_id, category)
    await tg.send_text(user_id, text)
    for i in range(files):
        await tg.send_document(user_id, PDF_BYTES, f"s{i}.pdf", unique_id=f"t{user_id}-{i}")
    await tap(tg, user_id, fa.BTN_CONTINUE)
    await tap(tg, user_id, fa.BTN_SEND_TICKET)


async def tickets(session: AsyncSession) -> list[SupportTicket]:
    return list(await rows(session, SupportTicket))


def ticket_screen(ticket_id: int, how: str = "n") -> str:
    return s(StaffAct.TICKET, ticket_id, how)


async def test_new_ticket_steps_encryption_and_staff_notice(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await staff(session, OPERATOR_TG, "OPERATOR")
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    assert tg.last_screen().text == fa.SUPPORT_HOME
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    assert tg.last_screen().text == fa.SUPPORT_CATEGORY_PROMPT
    await tap(tg, CUSTOMER, fa.CATEGORY_BOT)
    assert tg.last_screen().text == fa.SUPPORT_MESSAGE_PROMPT.format(category=fa.CATEGORY_BOT)
    assert fa.BTN_CONTINUE not in labels(last_inline(tg).reply_markup)
    await tg.send_text(CUSTOMER, "کوتاه")
    assert (tg.last_screen().text or "").startswith(fa.TEXT_TOO_SHORT.format(min="۱۰"))
    await tg.send_text(CUSTOMER, MESSAGE)
    assert (tg.last_screen().text or "").startswith(fa.SUPPORT_TEXT_SAVED)
    for i in range(4):
        await tg.send_document(CUSTOMER, PDF_BYTES, f"s{i}.pdf", unique_id=f"u{i}")
    assert (tg.last_screen().text or "").startswith(fa.SUPPORT_FILE_LIMIT)
    await tap(tg, CUSTOMER, fa.BTN_CONTINUE)
    assert tg.last_screen().text == fa.SUPPORT_REVIEW.format(
        category=fa.CATEGORY_BOT, request=fa.TICKET_NO_REQUEST_LINE, files="۳", text=MESSAGE
    )
    send = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_TICKET]
    await tg.press(CUSTOMER, send)
    await tg.press(CUSTOMER, send)  # a double tap
    [ticket] = await tickets(session)
    assert tg.texts()[-1] == fa.SUPPORT_HOME + "\n\n" + fa.SUPPORT_HOME_TICKETS
    [code_message] = [
        m
        for m in tg.of_type(SendMessage)
        if m.text == fa.SUPPORT_SENT.format(code=ticket.ticket_code)
    ]
    assert labels(code_message.reply_markup) == [fa.BTN_SUPPORT, fa.BTN_MAIN_MENU]
    assert fa.SUPPORT_SENT_NOTE in tg.texts(), "the review screen points to the new message"
    assert ticket.status == "open"
    assert ticket.ticket_code.startswith("S-")
    [message] = await rows(session, SupportMessage)
    assert message.body_enc is not None
    assert MESSAGE.encode() not in message.body_enc
    assert cipher.decrypt_text(message.body_enc, body_context(ticket.id)) == MESSAGE
    files = [a for a in await rows(session, Attachment) if a.ticket_id == ticket.id]
    assert [(a.status, a.support_message_id) for a in files] == [("accepted", message.id)] * 3
    assert len(await notices(session, "ticket_new")) == 1
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, OPERATOR_TG).text == fa.TICKET_NEW_STAFF.format(code=ticket.ticket_code)


async def test_request_category_lists_only_own_requests(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    category = buttons(last_inline(tg).reply_markup)[fa.CATEGORY_REQUEST]
    tg.clear()
    await tg.press(CUSTOMER, category)
    assert tg.toasts() == [fa.SUPPORT_NO_REQUESTS_TOAST]
    await make_service()
    mine = await submitted(tg, session)
    theirs = await submitted(tg, session, OTHER_CUSTOMER)
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_REQUEST)
    assert tg.last_screen().text == fa.SUPPORT_PICK_REQUEST
    choices = labels(last_inline(tg).reply_markup)
    assert any(mine.tracking_code in c for c in choices)
    assert not any(theirs.tracking_code in c for c in choices)
    input_id = InputButton.unpack(buttons(last_inline(tg).reply_markup)[fa.BTN_BACK]).input_id
    tg.clear()
    forged = InputButton(input_id=input_id, act=InputAct.REQUEST, val=str(theirs.id)).pack()
    await tg.press(CUSTOMER, forged)
    assert tg.toasts() == [fa.EXPIRED_BUTTON_TOAST]
    assert all(t.request_id != theirs.id for t in await tickets(session))
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_REQUEST)
    await tap(tg, CUSTOMER, next(c for c in choices if mine.tracking_code in c))
    await tg.send_text(CUSTOMER, MESSAGE)
    await tap(tg, CUSTOMER, fa.BTN_CONTINUE)
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    [ticket] = [t for t in await tickets(session) if t.status == "open"]
    assert (ticket.category, ticket.request_id) == ("request", mine.id)


async def test_another_persons_ticket_is_not_found(
    tg: FakeTelegram, session: AsyncSession, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """AC-04 for tickets: user B asks for A's ticket by id."""
    await open_ticket(tg)
    [ticket] = await tickets(session)
    tg.clear()
    for act in (TicketAct.VIEW, TicketAct.REPLY, TicketAct.CLOSE, TicketAct.CLOSE_YES):
        await tg.press(OTHER_CUSTOMER, TicketButton(ticket_id=ticket.id, act=act).pack())
    assert tg.toasts() == [fa.SUPPORT_NOT_FOUND_TOAST] * 4
    assert not any(MESSAGE in t or ticket.ticket_code in t for t in tg.texts())
    assert (await tickets(session))[0].status == "open"


async def test_open_ticket_and_message_limits(tg: FakeTelegram, session: AsyncSession) -> None:
    for _ in range(support_service.MAX_OPEN):
        await open_ticket(tg)
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    assert tg.last_screen().text == fa.SUPPORT_TOO_MANY_OPEN
    ticket = (await tickets(session))[0]
    for i in range(support_service.MAX_MESSAGES - 1):
        session.add(
            SupportMessage(
                ticket_id=ticket.id,
                sender_type="customer",
                body_enc=b"x" * (i + 1),
                idempotency_key=f"test:{i}",
            )
        )
    await session.commit()
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.REPLY).pack())
    assert tg.last_screen().text == fa.SUPPORT_TICKET_FULL


async def test_staff_answer_reaches_the_customer_and_customer_replies(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    operator = await staff(session, OPERATOR_TG, "OPERATOR")
    await open_ticket(tg, files=1)
    [ticket] = await tickets(session)
    await tg.send_text(OPERATOR_TG, "/staff")
    await tap(tg, OPERATOR_TG, fa.BTN_STAFF_SUPPORT.format(n="۱"))
    await tap(tg, OPERATOR_TG, fa.SUPPORT_QUEUE_OPEN.format(n="۱"))
    await tg.press(OPERATOR_TG, ticket_screen(ticket.id))
    view = tg.last_screen()
    assert isinstance(view, SendMessage), "a protected view is a new message"
    assert view.protect_content is True
    assert MESSAGE in (view.text or "")
    assert labels(view.reply_markup)[:1] == [fa.BTN_TICKET_FILE.format(n="۱")]
    assert fa.BTN_TICKET_REFER not in labels(view.reply_markup), "no request to refer to"
    assert len(await rows(session, PendingMessageDeletion)) >= 1
    file_button = buttons(view.reply_markup)[fa.BTN_TICKET_FILE.format(n="۱")]
    tg.clear()
    await tg.press(OPERATOR_TG, file_button)
    [document] = tg.of_type(SendDocument)
    assert document.protect_content is True
    [access] = await rows(session, DocumentAccessLog)
    assert (access.staff_id, access.result) == (operator.id, "sent")

    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_REPLY, ticket.id))
    assert tg.last_screen().text == fa.TICKET_ANSWER_PROMPT
    await tg.send_text(OPERATOR_TG, ANSWER)
    assert tg.last_screen().text == fa.TICKET_ANSWER_CONFIRM.format(text=ANSWER)
    send = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_TICKET_ANSWER]
    await tg.press(OPERATOR_TG, send)
    await tg.press(OPERATOR_TG, send)  # a double tap
    staff_messages = [m for m in await rows(session, SupportMessage) if m.sender_type == "staff"]
    assert len(staff_messages) == 1
    ticket = (await tickets(session))[0]
    assert (ticket.status, ticket.assigned_staff_id) == ("answered", operator.id)
    await run_worker(tg, sessionmaker, cipher)
    reply = last_sent(tg, CUSTOMER)
    assert reply.text == fa.SUPPORT_REPLY_NOTICE.format(code=ticket.ticket_code, text=ANSWER)

    await tg.press(CUSTOMER, buttons(reply.reply_markup)[fa.BTN_OPEN_TICKET])
    assert ANSWER in (tg.last_screen().text or "")
    await tap(tg, CUSTOMER, fa.BTN_TICKET_ADD)
    await tg.send_text(CUSTOMER, "ممنون؛ اکنون فایل باز شد و مشکلی نیست.")
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    assert tg.last_screen().text == fa.SUPPORT_REPLY_SENT.format(code=ticket.ticket_code)
    assert (await tickets(session))[0].status == "open"
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, OPERATOR_TG).text == fa.TICKET_CUSTOMER_REPLIED_STAFF.format(
        code=ticket.ticket_code
    )


async def test_closing_by_staff_tells_the_customer_and_blocks_new_messages(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await staff(session, OPERATOR_TG, "OPERATOR")
    await open_ticket(tg)
    [ticket] = await tickets(session)
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.REPLY).pack())
    await tg.send_text(CUSTOMER, "یک پرسش دیگر هم دارم که اینجا می‌نویسم.")
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_CLOSE, ticket.id))
    assert tg.last_screen().text == fa.TICKET_CLOSE_CONFIRM
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_CLOSE_YES, ticket.id))
    assert (await tickets(session))[0].status == "closed"
    tg.clear()
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_REPLY, ticket.id))
    assert tg.toasts() == [fa.TICKET_CLOSED_STAFF_TOAST]
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, CUSTOMER).text == fa.SUPPORT_CLOSED_NOTICE.format(code=ticket.ticket_code)
    tg.clear()
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.VIEW).pack())
    assert fa.BTN_TICKET_ADD not in labels(tg.last_screen().reply_markup)
    await tg.send_text(CUSTOMER, "این پیام نباید در تیکت بسته ثبت شود.")
    messages = await rows(session, SupportMessage)
    assert len(messages) == 1


async def test_customer_closes_own_ticket(tg: FakeTelegram, session: AsyncSession) -> None:
    await open_ticket(tg)
    [ticket] = await tickets(session)
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.VIEW).pack())
    await tap(tg, CUSTOMER, fa.BTN_TICKET_CLOSE_MINE)
    assert tg.last_screen().text == fa.SUPPORT_CLOSE_CONFIRM
    await tap(tg, CUSTOMER, fa.BTN_CONFIRM_TICKET_CLOSE)
    assert tg.last_screen().text == fa.SUPPORT_CLOSED_BY_YOU.format(code=ticket.ticket_code)
    assert (await tickets(session))[0].status == "closed"


async def test_who_sees_which_ticket_and_referral_to_the_lawyer(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await make_service()
    the_lawyer = await lawyer(session)
    await owner(session)
    await staff(session, EDITOR_TG, "CONTENT_EDITOR")
    request = await submitted(tg, session)
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_REQUEST)
    choices = labels(last_inline(tg).reply_markup)
    await tap(tg, CUSTOMER, next(c for c in choices if request.tracking_code in c))
    await tg.send_text(CUSTOMER, MESSAGE)
    await tap(tg, CUSTOMER, fa.BTN_CONTINUE)
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    [ticket] = [t for t in await tickets(session) if t.status == "open"]
    await open_ticket(tg, OTHER_CUSTOMER)
    other = next(t for t in await tickets(session) if t.user_id != ticket.user_id)

    tg.clear()
    for telegram_id in (LAWYER_TG, EDITOR_TG):
        await tg.press(telegram_id, ticket_screen(ticket.id))
        await tg.press(telegram_id, s(StaffAct.TICKET_REPLY, ticket.id))
    assert tg.toasts()[:2] == [fa.TICKET_NOT_FOUND_STAFF_TOAST] * 2
    assert not any(MESSAGE in t for t in tg.texts())

    await tg.press(OWNER_TG, ticket_screen(ticket.id))
    assert fa.BTN_TICKET_REFER in labels(tg.last_screen().reply_markup)
    await tap(tg, OWNER_TG, fa.BTN_TICKET_REFER)
    assert tg.last_screen().text == fa.TICKET_REFER_CONFIRM.format(code=request.tracking_code)
    await tap(tg, OWNER_TG, fa.BTN_CONFIRM_REFER)
    assert (await tickets(session))[0].assigned_staff_id == the_lawyer.id
    await run_worker(tg, sessionmaker, cipher)
    assert last_sent(tg, LAWYER_TG).text == fa.TICKET_REFERRED_STAFF.format(code=ticket.ticket_code)
    tg.clear()
    await tg.press(LAWYER_TG, ticket_screen(ticket.id))
    assert MESSAGE in (tg.last_screen().text or "")
    assert fa.BTN_TICKET_REFER not in labels(tg.last_screen().reply_markup)
    await tg.press(LAWYER_TG, ticket_screen(other.id))
    assert tg.toasts()[-1] == fa.TICKET_NOT_FOUND_STAFF_TOAST, "only referred tickets"
    await tg.press(OWNER_TG, ticket_screen(other.id))
    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.TICKET_REFER, other.id))
    assert tg.toasts() == [fa.TICKET_REFER_IMPOSSIBLE_TOAST]


async def test_take_and_search_by_ticket_code(tg: FakeTelegram, session: AsyncSession) -> None:
    operator = await staff(session, OPERATOR_TG, "OPERATOR")
    await open_ticket(tg)
    [ticket] = await tickets(session)
    await tg.send_text(OPERATOR_TG, "/staff")
    await tap(tg, OPERATOR_TG, fa.BTN_STAFF_SEARCH)
    await tg.send_text(OPERATOR_TG, ticket.ticket_code.lower())
    assert MESSAGE in (tg.last_screen().text or "")
    take = buttons(tg.last_screen().reply_markup)[fa.BTN_TICKET_TAKE]
    tg.clear()
    await tg.press(OPERATOR_TG, take)
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_TAKE, ticket.id))  # a double tap
    assert tg.toasts() == [fa.TICKET_TAKEN_TOAST, fa.STAFF_STALE_TOAST]
    assert (await tickets(session))[0].assigned_staff_id == operator.id
    await tg.press(OPERATOR_TG, s(StaffAct.SUPPORT, val="mine"))
    assert ticket.ticket_code in "".join(labels(tg.last_screen().reply_markup))


async def test_changing_the_category_many_times_keeps_one_draft(
    tg: FakeTelegram, session: AsyncSession
) -> None:
    """The draft upsert must keep working after PostgreSQL switches to a generic plan (from
    the sixth execution on one connection), which a bound partial-index predicate breaks."""
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    for category in (fa.CATEGORY_BOT, fa.CATEGORY_PRIVACY, fa.CATEGORY_OTHER) * 3:
        await tap(tg, CUSTOMER, category)
        assert tg.last_screen().text == fa.SUPPORT_MESSAGE_PROMPT.format(category=category)
        await tap(tg, CUSTOMER, fa.BTN_BACK)
    [draft] = await tickets(session)
    assert (draft.status, draft.category) == ("draft", "other")


async def test_concurrent_taps_on_send_answer_store_one_reply(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """verifier slice 4, F-1: polling runs updates as concurrent tasks, so a double tap
    arrives at the same time; the reply is stored and announced once."""
    await staff(session, OPERATOR_TG, "OPERATOR")
    await open_ticket(tg)
    [ticket] = await tickets(session)
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_REPLY, ticket.id))
    await tg.send_text(OPERATOR_TG, ANSWER)
    send = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_TICKET_ANSWER]
    await asyncio.gather(*(tg.press(OPERATOR_TG, send) for _ in range(3)))
    staff_messages = [m for m in await rows(session, SupportMessage) if m.sender_type == "staff"]
    assert len(staff_messages) == 1
    assert len(await notices(session, "support_reply")) == 1


async def test_a_redelivered_send_after_the_reply_was_stored_does_nothing(
    tg: FakeTelegram,
    session: AsyncSession,
    services: AppServices,
) -> None:
    """The handler committed the reply and then failed before answering Telegram, which
    delivers the same tap again."""
    operator = await staff(session, OPERATOR_TG, "OPERATOR")
    await open_ticket(tg)
    [ticket] = await tickets(session)
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_REPLY, ticket.id))
    await tg.send_text(OPERATOR_TG, ANSWER)
    send = buttons(last_inline(tg).reply_markup)[fa.BTN_SEND_TICKET_ANSWER]
    input_id = InputButton.unpack(send).input_id
    outcome = await services.support.answer(session, operator, input_id)
    assert isinstance(outcome, support_service.Sent)
    tg.clear()
    await tg.press(OPERATOR_TG, send)
    assert tg.toasts() == [fa.STAFF_STALE_TOAST]
    again = await services.support.answer(session, operator, input_id)
    assert isinstance(again, support_service.Stale)
    staff_messages = [m for m in await rows(session, SupportMessage) if m.sender_type == "staff"]
    assert len(staff_messages) == 1


async def test_a_ticket_left_with_a_removed_lawyer_can_be_taken_and_failures_are_shown(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """verifier slice 4, F-10 and F-5."""
    await make_service()
    operator = await staff(session, OPERATOR_TG, "OPERATOR")
    boss = await owner(session)
    the_lawyer = await lawyer(session)
    request = await submitted(tg, session)
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_REQUEST)
    choices = labels(last_inline(tg).reply_markup)
    await tap(tg, CUSTOMER, next(c for c in choices if request.tracking_code in c))
    await tg.send_text(CUSTOMER, MESSAGE)
    await tap(tg, CUSTOMER, fa.BTN_CONTINUE)
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    [ticket] = [t for t in await tickets(session) if t.status == "open"]
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_REFER_YES, ticket.id))
    assert (await tickets(session))[0].assigned_staff_id == the_lawyer.id
    assert await staff_service.deactivate(session, boss, the_lawyer.id, heartbeat.now_utc())

    await tg.press(OPERATOR_TG, ticket_screen(ticket.id))
    assert fa.BTN_TICKET_TAKE in labels(tg.last_screen().reply_markup)
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_TAKE, ticket.id))
    assert (await tickets(session))[0].assigned_staff_id == operator.id

    await run_worker(tg, sessionmaker, cipher)  # earlier notices
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_REPLY, ticket.id))
    await tg.send_text(OPERATOR_TG, ANSWER)
    await tap(tg, OPERATOR_TG, fa.BTN_SEND_TICKET_ANSWER)
    tg.session.failures[SendMessage] = TelegramForbiddenError(
        method=SendMessage(chat_id=1, text="x"), message="Forbidden: bot was blocked by the user"
    )
    await run_worker(tg, sessionmaker, cipher)
    [reply] = await notices(session, "support_reply")
    assert reply.status == "undeliverable"
    await tg.press(OPERATOR_TG, ticket_screen(ticket.id))
    assert fa.CASE_UNDELIVERED.format(n="۱") in (tg.last_screen().text or "")
