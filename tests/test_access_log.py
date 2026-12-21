"""AC-21: every view of a case, document, ticket or offline copy is kept, and only the OWNER
reads the log (F11). Also slice 5's fixes: the /staff home is protected (F15), the 48-hour
limit counts from the send time (F13), ticket actions are in the audit log (slice 4 F-6)."""

from aiogram.methods import DeleteMessage, SendMessage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import DeleteAct, DeleteData, Staff, StaffAct
from app.crypto import Cipher
from app.models import AccessLog, Attachment, AuditLog, PendingMessageDeletion
from app.repositories import outbox
from app.texts import fa
from tests.case_helpers import (
    case_button,
    labels,
    later,
    rows,
    run_worker,
    s,
    staff,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, OWNER_TG, MakeService
from tests.harness import FakeTelegram
from tests.test_support import OPERATOR_TG, open_ticket, ticket_screen, tickets


async def test_views_and_refusals_are_logged_and_the_owner_reads_them(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    other = await submitted(tg, session, 222)
    await staff(session, OPERATOR_TG, "OPERATOR")
    await tg.press(LAWYER_TG, case_button(request.id))
    [doc] = [a for a in await rows(session, Attachment) if a.request_id == request.id]
    await tg.press(LAWYER_TG, s(StaffAct.DOC, doc.id))
    await tg.press(OPERATOR_TG, case_button(request.id))  # operators do not see cases
    logged = [
        (a.actor, a.target_type, a.target_id, a.result) for a in await rows(session, AccessLog)
    ]
    assert ("staff", "request", request.id, "shown") in logged
    assert ("staff", "request", request.id, "denied") in logged

    await tg.send_text(OWNER_TG, "/staff")
    await tap(tg, OWNER_TG, fa.BTN_STAFF_PRIVACY)
    await tap(tg, OWNER_TG, fa.BTN_ACCESS_LOG)
    log = tg.last_screen().text or ""
    for what in (fa.ACCESS_WHAT_CASE, fa.ACCESS_WHAT_DOCUMENT, fa.ACCESS_WHAT_CASE_DENIED):
        assert what in log, what
    assert f"<code>{request.tracking_code}</code>" in log
    assert fa.ROLE_LABEL_OPERATOR in log
    assert labels(tg.last_screen().reply_markup) == [fa.BTN_BACK, fa.BTN_STAFF_HOME]

    # One case's log: its views and documents only.
    await tg.press(OWNER_TG, case_button(other.id))
    await tg.press(OWNER_TG, case_button(request.id))
    await tap(tg, OWNER_TG, fa.BTN_CASE_ACCESS)
    one = tg.last_screen().text or ""
    assert one.startswith(fa.CASE_ACCESS_LOG.split("\n")[0])
    assert request.tracking_code in one
    assert other.tracking_code not in one
    assert fa.ACCESS_WHAT_DOCUMENT in one
    assert labels(tg.last_screen().reply_markup) == [fa.BTN_CASE_BACK]


async def test_ticket_views_and_actions_are_kept(tg: FakeTelegram, session: AsyncSession) -> None:
    operator = await staff(session, OPERATOR_TG, "OPERATOR")
    await open_ticket(tg)
    [ticket] = await tickets(session)
    await tg.press(OPERATOR_TG, ticket_screen(ticket.id))
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_TAKE, ticket.id))
    await tg.press(OPERATOR_TG, s(StaffAct.TICKET_CLOSE_YES, ticket.id))
    views = [(a.target_type, a.target_id, a.staff_id) for a in await rows(session, AccessLog)]
    assert ("ticket", ticket.id, operator.id) in views
    audit = [(a.action, a.target_id, a.actor_staff_id) for a in await rows(session, AuditLog)]
    assert ("ticket.taken", ticket.id, operator.id) in audit
    assert ("ticket.closed", ticket.id, operator.id) in audit


async def test_the_staff_home_is_protected_and_deleted_later(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """F15: the home and the queues reached from it (edits of it) cannot be forwarded."""
    await make_service()
    await tg.send_text(LAWYER_TG, "/staff")
    [home] = tg.of_type(SendMessage)
    assert home.protect_content is True
    [deletion] = await rows(session, PendingMessageDeletion)
    assert deletion.chat_id == LAWYER_TG
    assert deletion.sent_at is not None


async def test_the_48_hour_limit_counts_from_the_send_time(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    """F13: a deletion whose due time retries moved is judged by when it was sent."""
    await outbox.schedule_deletion(session, LAWYER_TG, 1, later(hours=-49), later(hours=-1))
    await outbox.schedule_deletion(session, LAWYER_TG, 2, later(hours=-30), later(hours=-1))
    await session.commit()
    await run_worker(tg, sessionmaker, cipher)
    assert [d.message_id for d in tg.of_type(DeleteMessage)] == [2]
    results = {d.message_id: d.result for d in await rows(session, PendingMessageDeletion)}
    assert results == {1: "too_old", 2: "deleted"}


def test_slice_5_buttons_fit_in_64_bytes() -> None:
    big = 2**63 - 1
    packed = [
        DeleteData(act=DeleteAct.YES, uid=big, n=10_000).pack(),
        *(Staff(act=act, id=big).pack() for act in StaffAct),
    ]
    assert max(len(p.encode()) for p in packed) <= 64
