"""Regression tests for the slice 6 security review of our own code (docs/security/
threat-review.md, «بازبینی امنیتی برش ۶»). Each test failed before its fix."""

import stat
import zlib
from datetime import timedelta
from pathlib import Path

import pytest
from aiogram.methods import EditMessageText
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import cli
from app.bot.callbacks import Nav, Screen, StaffAct, TicketAct, TicketButton
from app.crypto import Cipher
from app.models import (
    AuditLog,
    BackupRun,
    Notification,
    PendingMessageDeletion,
    Provider,
    StaffMember,
    SupportTicket,
)
from app.repositories import heartbeat as hb_repo
from app.services import heartbeat, reminders, uploads
from app.services import staff as staff_service
from app.services.backups import Backups
from app.services.documents import check
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    labels,
    last_inline,
    lawyer,
    owner,
    run_worker,
    s,
    sent_to,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, OWNER_TG, ROOT, MakeService
from tests.form_helpers import JPEG_BYTES, PNG_BYTES, attachments, fill_to_documents, screen
from tests.harness import FakeTelegram

BACKUPS = Backups(configured=True, keep_days=None, alert_hours=26)
NEW_OWNER_TG = 900_099

MESSAGE = "پیام محرمانهٔ مراجع دربارهٔ قرارداد."


async def referred_ticket(
    tg: FakeTelegram, session: AsyncSession, make_service: MakeService
) -> tuple[SupportTicket, StaffMember, StaffMember, str]:
    """A ticket about a request, referred by the OWNER to the request's lawyer."""
    await make_service()
    the_lawyer = await lawyer(session)
    boss = await owner(session)
    request = await submitted(tg, session)
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_REQUEST)
    choices = labels(last_inline(tg).reply_markup)
    await tap(tg, CUSTOMER, next(c for c in choices if request.tracking_code in c))
    await tg.send_text(CUSTOMER, MESSAGE)
    await tap(tg, CUSTOMER, fa.BTN_CONTINUE)
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    ticket = (
        await session.scalars(select(SupportTicket).where(SupportTicket.status == "open"))
    ).one()
    await tg.press(OWNER_TG, s(StaffAct.TICKET_REFER_YES, ticket.id))
    await session.refresh(ticket)
    assert ticket.assigned_staff_id == the_lawyer.id
    return ticket, the_lawyer, boss, request.tracking_code


def leaked(tg: FakeTelegram, code: str) -> bool:
    return any(MESSAGE in t or code in t for t in tg.texts())


# F1: a referral outlived the lawyer's access.


async def test_f1_a_reinvited_member_does_not_get_old_tickets_back(
    tg: FakeTelegram,
    session: AsyncSession,
    make_service: MakeService,
) -> None:
    ticket, the_lawyer, boss, code = await referred_ticket(tg, session, make_service)
    now = heartbeat.now_utc()
    assert await staff_service.deactivate(session, boss, the_lawyer.id, now)
    await session.refresh(ticket)
    assert ticket.assigned_staff_id is None
    audit = (
        await session.scalars(select(AuditLog).where(AuditLog.action == "staff.deactivated"))
    ).one()
    assert audit.details["tickets_released"] == 1

    invite = await staff_service.create_invite(session, boss, "ADMIN", now)
    assert invite is not None
    await tg.send_text(LAWYER_TG, f"/start inv_{invite.token}")
    tg.clear()
    for act in (StaffAct.TICKET, StaffAct.TICKET_REPLY):
        await tg.press(LAWYER_TG, s(act, ticket.id, "n"))
    assert set(tg.toasts()) == {fa.TICKET_NOT_FOUND_STAFF_TOAST}
    for queue in ("mine", "closed", "open"):
        await tg.press(LAWYER_TG, s(StaffAct.SUPPORT, 0, queue))
    assert not leaked(tg, code)
    assert ticket.ticket_code not in " ".join(tg.texts())


async def test_f1_a_lawyer_unlinked_from_the_service_loses_the_ticket(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    make_service: MakeService,
) -> None:
    ticket, the_lawyer, _, code = await referred_ticket(tg, session, make_service)
    await run_worker(tg, sessionmaker, cipher)
    # The member is no longer the service's lawyer but stays active (for example the
    # provider's account is linked to someone else).
    provider = (await session.scalars(select(Provider))).one()
    provider.staff_member_id = None
    await session.commit()
    assert await staff_service.case_scope(session, the_lawyer) == set()

    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.TICKET, ticket.id, "n"))
    await tg.press(LAWYER_TG, s(StaffAct.SUPPORT, 0, "mine"))
    assert fa.TICKET_NOT_FOUND_STAFF_TOAST in tg.toasts()
    assert not leaked(tg, code)
    assert ticket.ticket_code not in " ".join(tg.texts())

    # A new message from the customer is announced to the OWNER, not to the old lawyer.
    tg.clear()
    await tg.press(CUSTOMER, TicketButton(ticket_id=ticket.id, act=TicketAct.VIEW).pack())
    await tap(tg, CUSTOMER, fa.BTN_TICKET_ADD)
    await tg.send_text(CUSTOMER, "پیام تازه.")
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    await run_worker(tg, sessionmaker, cipher)
    assert sent_to(tg, LAWYER_TG) == []
    assert any(
        code in (m.text or "") or ticket.ticket_code in (m.text or "")
        for m in sent_to(tg, OWNER_TG)
    )
    assert the_lawyer.is_active


# F2: a staff screen opened from a plain notice was edited into that notice, so it was
# neither protected nor deleted after 24 hours.


async def test_f2_a_screen_opened_from_a_notice_is_a_new_protected_message(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await owner(session)
    session.add(BackupRun(status="failed", reason="dump", finished_at=heartbeat.now_utc()))
    await session.commit()
    await BACKUPS.alerts(session, heartbeat.now_utc())
    await run_worker(tg, sessionmaker, cipher)
    [notice] = sent_to(tg, OWNER_TG)
    assert notice.protect_content is not True  # notices stay readable later

    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.HOME), protected=False)
    assert tg.of_type(EditMessageText) == []
    [screen] = sent_to(tg, OWNER_TG)
    assert screen.protect_content is True
    deletions = (await session.scalars(select(PendingMessageDeletion))).all()
    assert [d.chat_id for d in deletions] == [OWNER_TG]

    # On the protected screen itself, navigation edits as before.
    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.HOME))
    assert len(tg.of_type(EditMessageText)) == 1
    assert sent_to(tg, OWNER_TG) == []


# F3: notices for the OWNER kept their first recipient after the OWNER changed.


async def test_f3_owner_notices_go_to_the_current_owner(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    await owner(session)
    session.add(BackupRun(status="failed", reason="space", finished_at=heartbeat.now_utc()))
    await session.commit()
    await BACKUPS.alerts(session, heartbeat.now_utc())
    await staff_service.sync_owner(session, NEW_OWNER_TG)  # OWNER_TELEGRAM_ID changed
    await run_worker(tg, sessionmaker, cipher)
    assert sent_to(tg, OWNER_TG) == []
    [message] = sent_to(tg, NEW_OWNER_TG)
    assert fa.BACKUP_REASON_SPACE in (message.text or "")


@pytest.mark.parametrize("template", ["licence_expiring", "bot_was_down"])
async def test_f3_the_original_owner_notices_go_to_the_current_owner(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    template: str,
) -> None:
    """The templates F3 was found on (verifier slice 6, V11: the first F3 test used only a
    template written with the fix), queued by their real producers before the change."""
    await make_service(valid_days=25)
    now = heartbeat.now_utc()
    if template == "licence_expiring":
        await reminders.licence_reminders(session, now)
    else:
        await hb_repo.start(session, "bot", now - timedelta(hours=2))
        await hb_repo.beat(session, "bot", now - timedelta(hours=2), telegram_ok=True)
        await session.commit()
        await heartbeat.on_startup(sessionmaker, now)
    queued = await session.scalars(
        select(Notification).where(Notification.template_key == template)
    )
    assert len(queued.all()) == 1
    await staff_service.sync_owner(session, NEW_OWNER_TG)  # OWNER_TELEGRAM_ID changed
    await run_worker(tg, sessionmaker, cipher)
    assert sent_to(tg, OWNER_TG) == []
    assert len(sent_to(tg, NEW_OWNER_TG)) == 1


async def test_f3_without_an_owner_the_notice_is_dropped(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
) -> None:
    boss = await owner(session)
    session.add(BackupRun(status="failed", reason="dump", finished_at=heartbeat.now_utc()))
    await session.commit()
    await BACKUPS.alerts(session, heartbeat.now_utc())
    boss.is_active = False
    await session.commit()
    await run_worker(tg, sessionmaker, cipher)
    assert sent_to(tg, OWNER_TG) == []
    [row] = (
        await session.scalars(
            select(Notification).where(Notification.template_key == "backup_failed")
        )
    ).all()
    assert row.status == "failed"


# F4: the content check looked only at the first bytes, and accepted PDFs with scripts.

POLYGLOT_JPEG = b"\xff\xd8\xff<html><script>alert(1)</script></html>" + b"\x00" * 64
PNG_THEN_ZIP = b"\x89PNG\r\n\x1a\nPK\x03\x04" + b"\x00" * 200
ACTIVE_PDFS = [
    b"%PDF-1.7\n1 0 obj << /OpenAction << /S /JavaScript /JS (app.alert(1)) >> >> endobj\n%%EOF\n",
    b"%PDF-1.7\n1 0 obj << /OpenAction << /S /Launch /F (cmd.exe) >> >> endobj\n%%EOF\n",
    b"%PDF-1.7\n1 0 obj << /S /J#61vaScript /JS (x) >> endobj\n%%EOF\n",  # hex-escaped name
    b"%PDF-1.7\n1 0 obj << /Names << /EmbeddedFiles 2 0 R >> >> endobj\n%%EOF\n",
    b"%PDF-1.7\n1 0 obj << /Type /ObjStm /Filter /FlateDecode >>\nstream\n"
    + zlib.compress(b"<< /S /JavaScript /JS (app.alert(1)) >>")
    + b"\nendstream\nendobj\n%%EOF\n",  # hidden in a compressed object stream
]


@pytest.mark.parametrize("data", [POLYGLOT_JPEG, PNG_THEN_ZIP])
def test_f4_a_file_that_only_starts_like_an_image_is_refused(data: bytes) -> None:
    assert check(data, None) == ("", "bad_type")


@pytest.mark.parametrize("data", ACTIVE_PDFS)
def test_f4_a_pdf_with_active_content_is_refused(data: bytes) -> None:
    assert check(data, uploads.PDF) == ("", "active_pdf")


def test_f4_real_documents_are_still_accepted() -> None:
    for name in ("sample-1.pdf", "sample-2.pdf"):
        assert check((ROOT / "samples" / name).read_bytes(), uploads.PDF) == (uploads.PDF, "")
    assert check(JPEG_BYTES, None) == (uploads.JPEG, "")
    assert check(PNG_BYTES, None) == (uploads.PNG, "")
    # Some cameras append data after the end of the image.
    assert check(JPEG_BYTES + b"SEFT trailer", None) == (uploads.JPEG, "")


def test_f4_a_compressed_bomb_is_not_unpacked_without_limit() -> None:
    bomb = zlib.compress(b"\x00" * (uploads.MAX_INFLATED + 1024), 9)
    pdf = b"%PDF-1.7\n1 0 obj << /Filter /FlateDecode >>\nstream\n" + bomb
    pdf += b"\nendstream\nendobj\n%%EOF\n"
    assert len(pdf) < uploads.MAX_DOCUMENT_BYTES
    assert uploads.pdf_is_active(pdf)


async def test_f4_the_form_tells_the_person_and_stores_nothing(
    tg: FakeTelegram, session: AsyncSession, make_service: MakeService, tmp_path: Path
) -> None:
    await make_service()
    await fill_to_documents(tg, CUSTOMER)
    tg.clear()
    await tg.send_document(CUSTOMER, ACTIVE_PDFS[0], "contract.pdf")
    assert screen(tg).text == fa.DOC_ACTIVE_PDF
    assert await attachments(session) == []
    assert [p for p in (tmp_path / "uploads").rglob("*") if p.is_file()] == []


# F5: the offline copy could be written into an existing readable file or through a link.


def test_f5_an_existing_readable_file_is_replaced_with_a_private_one(tmp_path: Path) -> None:
    target = tmp_path / "open-cases.html"
    target.write_bytes(b"old")
    target.chmod(0o644)
    cli._write_private(target, b"page")
    assert target.read_bytes() == b"page"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_f5_a_symlink_is_replaced_not_followed(tmp_path: Path) -> None:
    elsewhere = tmp_path / "shared.html"
    elsewhere.write_bytes(b"theirs")
    elsewhere.chmod(0o666)
    target = tmp_path / "open-cases.html"
    target.symlink_to(elsewhere)
    cli._write_private(target, b"page")
    assert elsewhere.read_bytes() == b"theirs"
    assert not target.is_symlink()
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".offline-")] == []
