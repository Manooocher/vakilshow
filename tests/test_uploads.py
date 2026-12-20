"""Documents: checked by content and name, size-capped, encrypted on disk under random names."""

import asyncio
import hashlib
from pathlib import Path

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.methods import GetFile, SendMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import form_screens as fs
from app.crypto import Cipher
from app.services import uploads
from app.services.documents import file_context, name_context
from app.services.intake import Gone, Intake, draft_context
from app.storage import FileStorage
from app.texts import fa
from tests.conftest import PDF_BYTES, MakeService
from tests.form_helpers import (
    JPEG_BYTES,
    PNG_BYTES,
    attachments,
    buttons,
    drafts,
    fill_to_documents,
    press,
    screen,
)
from tests.harness import FakeTelegram


def stored_files(tmp_path: Path) -> list[Path]:
    """Files under the uploads folder of the upload_storage fixture."""
    return [p for p in (tmp_path / "uploads").rglob("*") if p.is_file()]


def error(reason: str) -> str:
    texts = {
        "too_big": fa.DOC_TOO_BIG,
        "bad_type": fa.DOC_BAD_TYPE,
        "limit": fa.DOC_LIMIT,
        "duplicate": fa.DOC_DUPLICATE,
        "download_failed": fa.DOC_DOWNLOAD_FAILED,
    }
    return texts[reason].format(max_mb="۱۵", max_files="۱۰")


@pytest.fixture
async def at_documents(tg: FakeTelegram, make_service: MakeService) -> FakeTelegram:
    await make_service()
    await fill_to_documents(tg, 111)
    tg.clear()
    return tg


@pytest.mark.parametrize(
    ("data", "name", "mime"),
    [
        (PDF_BYTES, "contract.PDF", "application/pdf"),
        (JPEG_BYTES, "page1.jpg", "image/jpeg"),
        (JPEG_BYTES, "page1.jpeg", "image/jpeg"),
        (PNG_BYTES, "scan.png", "image/png"),
    ],
)
async def test_allowed_documents_are_stored_encrypted(
    at_documents: FakeTelegram,
    session: AsyncSession,
    cipher: Cipher,
    upload_storage: FileStorage,
    data: bytes,
    name: str,
    mime: str,
) -> None:
    tg = at_documents
    await tg.send_document(111, data, name)
    reply = screen(tg)
    assert isinstance(reply, SendMessage)
    assert (reply.text or "").startswith(fa.DOC_RECEIVED.format(n="۱") + "\n\nمرحلهٔ ۵ از ۵")
    assert fa.DOC_LINE.format(n="۱", name=name) in (reply.text or "")
    [doc] = await attachments(session)
    assert doc.mime_type == mime
    assert doc.size_bytes == len(data)
    blob = upload_storage.read(doc.storage_key)
    assert blob is not None
    assert data[:64] not in blob, "no plain bytes on disk"
    assert hashlib.sha256(blob).hexdigest() == doc.sha256_ciphertext
    assert cipher.decrypt(blob, file_context(doc.storage_key)) == data
    assert doc.original_name_enc is not None
    assert name.encode() not in doc.original_name_enc
    assert cipher.decrypt_text(doc.original_name_enc, name_context(doc.storage_key)) == name


async def test_photo_is_accepted_without_a_name(
    at_documents: FakeTelegram, session: AsyncSession
) -> None:
    tg = at_documents
    await tg.send_photo(111, JPEG_BYTES, unique_id="ph1")
    assert fa.DOC_LINE.format(n="۱", name=fa.DOC_PHOTO) in (screen(tg).text or "")
    [doc] = await attachments(session)
    assert doc.original_name_enc is None
    assert doc.mime_type == "image/jpeg"
    assert tg.session.downloads == ["photo-ph1"], "the largest size is downloaded"


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (PDF_BYTES, "contract.docx"),  # extension not allowed
        (PDF_BYTES, None),  # no name
        (JPEG_BYTES, "contract.pdf"),  # content does not match the name
        (b"MZ\x90\x00" + b"\x00" * 100, "contract.pdf"),  # an executable named .pdf
        (b"%PDF-1.7 no end marker", "contract.pdf"),
        (PNG_BYTES, "photo.jpg"),
    ],
)
async def test_wrong_type_is_rejected_and_nothing_stored(
    at_documents: FakeTelegram,
    session: AsyncSession,
    tmp_path: Path,
    data: bytes,
    name: str | None,
) -> None:
    tg = at_documents
    await tg.send_document(111, data, name)
    assert screen(tg).text == error("bad_type")
    assert await attachments(session) == []
    assert stored_files(tmp_path) == []


async def test_voice_or_sticker_at_the_documents_step_is_rejected(
    at_documents: FakeTelegram,
) -> None:
    from aiogram.types import Voice

    tg = at_documents
    voice = Voice(file_id="v", file_unique_id="vu", duration=3)
    await tg.feed(message=tg.user_message(111, voice=voice))
    assert screen(tg).text == error("bad_type")
    assert tg.session.downloads == []


async def test_declared_size_over_the_cap_is_refused_before_download(
    at_documents: FakeTelegram, session: AsyncSession
) -> None:
    tg = at_documents
    await tg.send_document(111, PDF_BYTES, declared_size=uploads.MAX_DOCUMENT_BYTES + 1)
    assert screen(tg).text == error("too_big")
    assert tg.of_type(GetFile) == []
    assert tg.session.downloads == []
    assert await attachments(session) == []


async def test_bytes_larger_than_reported_are_refused(
    at_documents: FakeTelegram, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    tg = at_documents
    big = PDF_BYTES[:-6] + b"\x00" * 64 + b"%%EOF\n"
    monkeypatch.setattr(uploads, "MAX_DOCUMENT_BYTES", len(big) - 1)
    tg.session.reported_sizes["file-big"] = 10
    await tg.send_document(111, big, unique_id="big", declared_size=10)
    assert screen(tg).text == fs.document_error("too_big")
    assert await attachments(session) == []


async def test_same_file_twice_is_stored_once(
    at_documents: FakeTelegram, session: AsyncSession
) -> None:
    tg = at_documents
    await tg.send_document(111, PDF_BYTES, unique_id="same")
    await tg.send_document(111, PDF_BYTES, unique_id="same")
    assert screen(tg).text == error("duplicate")
    assert len(await attachments(session)) == 1


async def test_at_most_ten_documents_even_when_sent_together(
    at_documents: FakeTelegram, session: AsyncSession, tmp_path: Path
) -> None:
    tg = at_documents
    await asyncio.gather(
        *(tg.send_document(111, PDF_BYTES, f"p{i}.pdf", f"u{i}") for i in range(13))
    )
    docs = await attachments(session)
    assert len(docs) == uploads.MAX_DOCUMENTS
    assert sum(1 for t in tg.texts() if t == error("limit")) == 3
    assert len(stored_files(tmp_path)) == uploads.MAX_DOCUMENTS, "refused uploads leave no file"


@pytest.mark.parametrize(
    "failure",
    [
        TelegramNetworkError(method=GetFile(file_id="x"), message="timeout"),
        TelegramBadRequest(method=GetFile(file_id="x"), message="Bad Request: file is too big"),
    ],
)
async def test_download_failure_is_explained(
    at_documents: FakeTelegram, session: AsyncSession, failure: Exception
) -> None:
    tg = at_documents
    tg.session.failures[GetFile] = failure
    await tg.send_document(111, PDF_BYTES)
    reason = "too_big" if isinstance(failure, TelegramBadRequest) else "download_failed"
    assert screen(tg).text == error(reason)
    assert await attachments(session) == []
    await tg.send_document(111, PDF_BYTES)  # trying again works
    assert len(await attachments(session)) == 1


async def test_caption_is_not_stored_and_the_person_is_told(
    at_documents: FakeTelegram, session: AsyncSession, cipher: Cipher
) -> None:
    tg = at_documents
    await tg.send_document(111, PDF_BYTES, caption="شمارهٔ من ۰۹۱۲۱۲۳۴۵۶۷")
    assert (screen(tg).text or "").startswith(
        fa.DOC_RECEIVED.format(n="۱") + "\n" + fa.DOC_CAPTION_IGNORED
    )
    [draft] = await drafts(session)
    stored = cipher.decrypt_text(draft.answers_enc, draft_context(draft.user_id, draft.service_id))
    assert "۰۹۱۲" not in stored, "the caption is not added to the answers"
    [doc] = await attachments(session)
    assert doc.original_name_enc is not None
    assert "۰۹۱۲" not in cipher.decrypt_text(doc.original_name_enc, name_context(doc.storage_key))


async def test_remove_document_deletes_row_and_file(
    at_documents: FakeTelegram, session: AsyncSession, upload_storage: FileStorage
) -> None:
    tg = at_documents
    await tg.send_document(111, PDF_BYTES, "a.pdf", "a")
    await tg.send_document(111, JPEG_BYTES, "b.jpg", "b")
    first, second = await attachments(session)
    await press(tg, 111, fa.BTN_REMOVE_DOC.format(n="۱"))
    assert tg.toasts()[-1] is None
    text = screen(tg).text or ""
    assert fa.DOC_LINE.format(n="۱", name="b.jpg") in text
    assert "a.pdf" not in text
    assert [d.id for d in await attachments(session)] == [second.id]
    assert upload_storage.read(first.storage_key) is None


async def test_continue_needs_a_document(at_documents: FakeTelegram) -> None:
    tg = at_documents
    await tg.send_text(111, "/menu")
    from app.bot.callbacks import Nav, Screen

    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    await press(tg, 111, fa.BTN_RESUME)
    assert fa.BTN_CONTINUE not in buttons(screen(tg).reply_markup)


async def test_text_at_the_documents_step_is_not_stored(
    at_documents: FakeTelegram,
) -> None:
    tg = at_documents
    await tg.send_text(111, "قرارداد را فردا می‌فرستم")
    assert screen(tg).text == fa.EXPECTS_FILE


async def test_file_before_the_documents_step_is_not_downloaded(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    from tests.form_helpers import open_form

    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    await tg.send_document(111, PDF_BYTES)
    assert screen(tg).text == fa.EXPECTS_TEXT
    await press(tg, 111, fa.BTN_BACK)
    await tg.send_photo(111, JPEG_BYTES)
    assert (screen(tg).text or "").startswith(fa.USE_BUTTONS)
    assert tg.session.downloads == []
    assert await attachments(session) == []


async def test_file_outside_the_form_is_not_downloaded(tg: FakeTelegram) -> None:
    await tg.send_document(111, PDF_BYTES)
    assert screen(tg).text == fa.NON_TEXT_MESSAGE
    assert tg.session.downloads == []


async def test_failure_after_the_row_is_committed_keeps_the_file(
    at_documents: FakeTelegram,
    session: AsyncSession,
    intake: Intake,
    cipher: Cipher,
    upload_storage: FileStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A row and its file go together: a crash after the commit must not delete the file."""
    [draft] = await drafts(session)

    async def broken_show(*args: object) -> object:
        raise ConnectionError("lost after commit")

    monkeypatch.setattr(intake, "show", broken_show)
    with pytest.raises(ConnectionError):
        await intake.add_document(
            session,
            draft.user_id,
            draft.id,
            data=PDF_BYTES,
            claimed_type=uploads.PDF,
            original_name="a.pdf",
            file_unique_id="u-crash",
        )
    [doc] = await attachments(session)
    blob = upload_storage.read(doc.storage_key)
    assert blob is not None
    assert cipher.decrypt(blob, file_context(doc.storage_key)) == PDF_BYTES


async def test_failure_before_the_commit_leaves_neither_row_nor_file(
    at_documents: FakeTelegram,
    session: AsyncSession,
    intake: Intake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    [draft] = await drafts(session)

    async def broken_add(*args: object) -> object:
        raise ConnectionError("lost before commit")

    monkeypatch.setattr("app.repositories.drafts.add_attachment", broken_add)
    with pytest.raises(ConnectionError):
        await intake.add_document(
            session,
            draft.user_id,
            draft.id,
            data=PDF_BYTES,
            claimed_type=uploads.PDF,
            original_name="a.pdf",
            file_unique_id="u-crash",
        )
    assert await attachments(session) == []
    assert stored_files(tmp_path) == []


async def test_download_finishing_after_leaving_the_form_is_not_attached(
    at_documents: FakeTelegram, session: AsyncSession, intake: Intake, tmp_path: Path
) -> None:
    tg = at_documents
    [draft] = await drafts(session)
    await tg.send_text(111, "/menu")  # the person leaves while the file is downloading
    outcome = await intake.add_document(
        session,
        draft.user_id,
        draft.id,
        data=PDF_BYTES,
        claimed_type=uploads.PDF,
        original_name="late.pdf",
        file_unique_id="late",
    )
    assert isinstance(outcome, Gone)
    assert await attachments(session) == []
    assert stored_files(tmp_path) == []
    [draft] = await drafts(session)
    assert draft.is_focused is False
