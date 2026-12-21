"""AC-21 retention evidence: periods come from configuration (OD_D13); unset erases nothing.

Finished requests, closed tickets and abandoned drafts are erased after their period, once,
with a record; orphan files are removed; the person and staff see what is left.
"""

import os
from datetime import datetime

from aiogram.methods import EditMessageText
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import (
    CancelAct,
    CancelRequest,
    GetResult,
    Nav,
    OfferAct,
    OfferButton,
    Screen,
    StaffAct,
    TicketAct,
    TicketButton,
    ViewRequest,
)
from app.crypto import Cipher
from app.models import (
    Attachment,
    ContactDetail,
    Delivery,
    ErasureRecord,
    FormDraft,
    Payment,
    PendingInput,
    Quote,
    RequestStatusEvent,
    RetentionRun,
    SupportMessage,
    SupportTicket,
)
from app.services.container import AppServices
from app.services.privacy import RetentionPolicy, SweepCounts
from app.storage import FileStorage
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    case_button,
    labels,
    later,
    refreshed,
    rows,
    run_worker,
    s,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, PDF_BYTES, MakeService
from tests.form_helpers import fill_to_documents
from tests.harness import FakeTelegram
from tests.test_fulfilment import accepted, deliver, record_agreement, record_payment
from tests.test_quotes import quote
from tests.test_support import MESSAGE, open_ticket

POLICY = RetentionPolicy(draft_days=10, finished_days=30, ticket_days=20)
PHONE = "+989121234567"


async def start_ticket_draft(tg: FakeTelegram) -> None:
    """Category chosen and text typed; not yet sent."""
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_BOT)
    await tg.send_text(CUSTOMER, MESSAGE)


def totals(counts: SweepCounts) -> tuple[int, int, int, int, int]:
    return (counts.drafts, counts.requests, counts.tickets, counts.inputs, counts.files)


async def cancel(tg: FakeTelegram, request_id: int) -> None:
    await tg.press(CUSTOMER, CancelRequest(request_id=request_id, act=CancelAct.YES).pack())


async def close_ticket(tg: FakeTelegram, session: AsyncSession) -> SupportTicket:
    [ticket] = list(await rows(session, SupportTicket))
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.VIEW).pack())
    await tap(tg, CUSTOMER, fa.BTN_TICKET_CLOSE_MINE)
    await tap(tg, CUSTOMER, fa.BTN_CONFIRM_TICKET_CLOSE)
    return ticket


async def sweep(
    services: AppServices,
    sessionmaker: async_sessionmaker[AsyncSession],
    now: datetime,
    *,
    dry_run: bool = False,
) -> SweepCounts:
    return await services.privacy.sweep(sessionmaker, now, dry_run=dry_run)


async def test_unset_periods_erase_nothing(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await cancel(tg, request.id)
    await open_ticket(tg)
    await close_ticket(tg, session)
    await fill_to_documents(tg, CUSTOMER)
    assert services.privacy.policy == RetentionPolicy()
    counts = await sweep(services, sessionmaker, later(days=3650))
    assert totals(counts) == (0, 0, 0, 0, 0)
    assert (await refreshed(session, request)).answers_enc is not None
    assert len(await rows(session, FormDraft)) == 1
    assert not list(await rows(session, ErasureRecord))
    [run] = await rows(session, RetentionRun)
    assert run.finished_at is not None


async def test_each_period_erases_only_what_is_old_enough_once(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
    upload_storage: FileStorage,
) -> None:
    await make_service()
    services.privacy.policy = POLICY
    finished = await submitted(tg, session, CUSTOMER)
    await cancel(tg, finished.id)
    still_open = await submitted(tg, session, CUSTOMER)
    await open_ticket(tg, files=1)
    ticket = await close_ticket(tg, session)
    await fill_to_documents(tg, CUSTOMER)
    await tg.send_document(CUSTOMER, PDF_BYTES, "draft.pdf", unique_id="draftdoc")
    [draft] = await rows(session, FormDraft)
    draft_keys = [a.storage_key for a in await rows(session, Attachment) if a.draft_id]
    assert draft_keys
    assert all(upload_storage.read(k) for k in draft_keys)

    # Too early for anything.
    assert totals(await sweep(services, sessionmaker, later(days=5))) == (0, 0, 0, 0, 0)
    # A dry run counts and changes nothing.
    preview = await sweep(services, sessionmaker, later(days=31), dry_run=True)
    assert (preview.drafts, preview.requests, preview.tickets) == (1, 1, 1)
    assert (await refreshed(session, finished)).answers_enc is not None
    assert len(await rows(session, RetentionRun)) == 1, "a dry run records no run"

    counts = await sweep(services, sessionmaker, later(days=31))
    assert (counts.drafts, counts.requests, counts.tickets) == (1, 1, 1)
    finished = await refreshed(session, finished)
    assert finished.answers_enc is None
    assert finished.erased_at is not None
    assert finished.status == "cancelled"
    assert (await refreshed(session, still_open)).answers_enc is not None, "open: kept"
    assert not list(await rows(session, FormDraft))
    assert all(upload_storage.read(k) is None for k in draft_keys)
    erased_ticket = await session.get(SupportTicket, ticket.id, populate_existing=True)
    assert erased_ticket is not None
    assert erased_ticket.erased_at is not None
    assert all(m.body_enc is None for m in await rows(session, SupportMessage))
    records = {(e.kind, e.target_id, e.reason) for e in await rows(session, ErasureRecord)}
    assert records == {
        ("draft", draft.id, "retention"),
        ("request", finished.id, "retention"),
        ("ticket", ticket.id, "retention"),
    }
    last = (await rows(session, RetentionRun))[-1]
    assert (last.drafts, last.requests, last.tickets) == (1, 1, 1)

    # Again: nothing left to erase.
    again = await sweep(services, sessionmaker, later(days=40))
    assert (again.drafts, again.requests, again.tickets) == (0, 0, 0)

    # What the person sees.
    await tg.press(CUSTOMER, ViewRequest(request_id=finished.id).pack())
    assert fa.DETAIL_ERASED in (tg.last_screen().text or "")
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.VIEW).pack())
    assert fa.TICKET_ERASED in (tg.last_screen().text or "")


async def test_an_erased_result_is_not_sent_and_staff_see_the_skeleton(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
    cipher: Cipher,
    upload_storage: FileStorage,
) -> None:
    await make_service()
    services.privacy.policy = POLICY
    # Accepted with the person's own phone; paid before work; delivered; closed.
    request = await submitted(tg, session, CUSTOMER)
    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    [offer] = await rows(session, Quote)
    await tg.press(CUSTOMER, OfferButton(quote_id=offer.id, act=OfferAct.ACCEPT_YES).pack())
    await tg.send_contact(CUSTOMER, PHONE, contact_user_id=CUSTOMER)
    assert await rows(session, ContactDetail)
    # While open, the offline copy reads the phone from the database.
    [row] = await services.privacy.open_cases(session, "server") or []
    assert (row.code, row.phone) == (request.tracking_code, PHONE)
    await record_agreement(tg, request.id, payment_first=True)
    await record_payment(tg, request.id)
    await deliver(tg, request.id)
    await tg.press(LAWYER_TG, s(StaffAct.CLOSE, request.id))
    await tg.press(LAWYER_TG, s(StaffAct.CLOSE_YES, request.id))
    assert (await refreshed(session, request)).status == "closed"
    keys = [a.storage_key for a in await rows(session, Attachment)]
    await tg.press(CUSTOMER, ViewRequest(request_id=request.id).pack())
    assert fa.BTN_GET_RESULT in labels(tg.last_screen().reply_markup)

    counts = await sweep(services, sessionmaker, later(days=31))
    assert counts.requests == 1
    assert all(upload_storage.read(k) is None for k in keys)
    assert await services.privacy.open_cases(session, "server") == []
    # Everything written about it is gone; the skeleton stays.
    assert not await rows(session, ContactDetail)
    assert [q.scope_enc for q in await rows(session, Quote)] == [None]
    assert [p.reference_enc for p in await rows(session, Payment)] == [None]
    assert [d.note_enc for d in await rows(session, Delivery)] == [None]
    status_events = await rows(session, RequestStatusEvent)
    assert status_events
    assert all(e.reason_enc is None for e in status_events)
    assert (await refreshed(session, request)).tracking_code == request.tracking_code

    await tg.press(CUSTOMER, ViewRequest(request_id=request.id).pack())
    detail = tg.last_screen()
    assert fa.DETAIL_ERASED in (detail.text or "")
    assert fa.BTN_GET_RESULT not in labels(detail.reply_markup)
    tg.clear()
    await tg.press(CUSTOMER, GetResult(request_id=request.id).pack())  # an old button
    assert tg.toasts() == [fa.RESULT_ERASED_TOAST]
    assert not [m for m in tg.requests if type(m).__name__ == "SendDocument"]

    tg.clear()
    await tg.press(LAWYER_TG, case_button(request.id, "e"))
    case = tg.last_screen()
    assert isinstance(case, EditMessageText)
    assert fa.CASE_ERASED in (case.text or "")
    assert request.tracking_code in (case.text or "")
    assert labels(case.reply_markup) == [fa.BTN_CASE_BACK, fa.BTN_STAFF_HOME]


async def test_orphan_files_and_unsent_result_files_are_removed(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
    cipher: Cipher,
    upload_storage: FileStorage,
) -> None:
    await make_service()
    # A result file prepared, then the office stopped the case: never sent.
    request = await accepted(tg, session, sessionmaker, cipher)
    await record_agreement(tg, request.id, payment_first=False)
    await tg.press(LAWYER_TG, s(StaffAct.DELIVER, request.id))
    await tg.send_text(LAWYER_TG, "یادداشت نتیجه")
    await tg.send_document(LAWYER_TG, PDF_BYTES, "r.pdf", unique_id="pending-result")
    await tg.press(LAWYER_TG, s(StaffAct.STOP, request.id))
    await tg.press(LAWYER_TG, s(StaffAct.STOP_REASON, request.id, "office_unable"))
    await tg.press(LAWYER_TG, s(StaffAct.STOP_YES, request.id, "office_unable"))
    [pending] = [a for a in await rows(session, Attachment) if a.status == "pending"]
    assert upload_storage.read(pending.storage_key) is not None
    # Files on disk with no row: an old one, an old unfinished write, and a fresh one.
    old_time = (later(days=-3)).timestamp()
    old = upload_storage.save(b"left behind")
    tmp_key = upload_storage.new_key()
    tmp_path = upload_storage._path(tmp_key).with_suffix(".tmp")
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.write_bytes(b"half written")
    for path in (upload_storage._path(old), tmp_path):
        os.utime(path, (old_time, old_time))
    fresh = upload_storage.save(b"being uploaded right now")
    sweep_time = later(days=2)  # late enough for the pending result file (a day old)
    os.utime(upload_storage._path(fresh), (sweep_time.timestamp(),) * 2)

    counts = await sweep(services, sessionmaker, sweep_time)
    assert counts.files == 3
    assert upload_storage.read(old) is None
    assert not tmp_path.exists()
    assert upload_storage.read(fresh) is not None, "a file younger than a day stays"
    assert upload_storage.read(pending.storage_key) is None
    pending_now = await session.get(Attachment, pending.id, populate_existing=True)
    assert pending_now is not None
    assert pending_now.status == "deleted"
    # Documents of the stopped request are kept until its period (unset here).
    kept = [a for a in await rows(session, Attachment) if a.status == "accepted"]
    assert kept
    assert all(upload_storage.read(a.storage_key) for a in kept)


async def test_an_unfinished_input_is_dropped_after_the_draft_period(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
) -> None:
    await make_service()
    services.privacy.policy = RetentionPolicy(draft_days=10)
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    assert len(await rows(session, PendingInput)) == 1
    assert (await sweep(services, sessionmaker, later(days=5))).inputs == 0
    assert (await sweep(services, sessionmaker, later(days=11))).inputs == 1
    assert not list(await rows(session, PendingInput))


async def test_uploads_are_private_random_and_encrypted(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    upload_storage: FileStorage,
) -> None:
    """AC-21 storage: 0700 folders, 0600 files, random names, no plaintext on disk."""
    await make_service()
    await submitted(tg, session)
    [attachment] = await rows(session, Attachment)
    path = upload_storage._path(attachment.storage_key)
    assert path.name == attachment.storage_key
    assert len(path.name) == 32
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    stored = path.read_bytes()
    assert PDF_BYTES not in stored
    assert b"%PDF" not in stored
    names = [p.name for p in upload_storage._base.rglob("*")]
    assert not [n for n in names if n.endswith(".pdf")], "no original names on disk"


async def test_an_expired_offer_stays_open(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
    cipher: Cipher,
) -> None:
    """quote_expired waits in the lawyer's queue for another offer (verifier slice 5, F1):
    retention keeps it and the offline copy lists it."""
    await make_service()
    services.privacy.policy = POLICY
    request = await submitted(tg, session, CUSTOMER)
    await quote(tg, request.id)
    await run_worker(tg, sessionmaker, cipher)
    await run_worker(tg, sessionmaker, cipher, later(days=7, hours=1))
    assert (await refreshed(session, request)).status == "quote_expired"

    open_now = await services.privacy.open_cases(session, "server") or []
    assert [r.code for r in open_now] == [request.tracking_code]
    counts = await sweep(services, sessionmaker, later(days=60))
    assert counts.requests == 0
    kept = await refreshed(session, request)
    assert (kept.status, kept.erased_at) == ("quote_expired", None)
    assert kept.answers_enc is not None


async def test_a_draft_ticket_being_written_is_kept(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
) -> None:
    """The draft ticket's own time changes only when the category is chosen; the text lives
    in the pending input (verifier slice 5, F9)."""
    services.privacy.policy = POLICY
    await tg.send_text(CUSTOMER, "/start")
    await start_ticket_draft(tg)
    [draft] = await rows(session, SupportTicket)
    assert draft.status == "draft"
    # Chosen long ago, still being typed.
    await session.execute(
        update(SupportTicket).where(SupportTicket.id == draft.id).values(updated_at=later(days=-30))
    )
    await session.commit()
    counts = await sweep(services, sessionmaker, later())
    assert counts.drafts == 0
    assert await session.get(SupportTicket, draft.id, populate_existing=True) is not None
    # Left alone past the period: removed with its unfinished text.
    counts = await sweep(services, sessionmaker, later(days=11))
    assert counts.drafts == 1
    assert await session.get(SupportTicket, draft.id, populate_existing=True) is None
