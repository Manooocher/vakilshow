"""AC-13: each person's requests and documents are kept apart; cross-access is refused.

User A (111) and user B (222). B sends buttons carrying A's ids, as a forged or guessed
callback would, and must learn nothing and change nothing.
"""

import io
import json
import logging
from collections.abc import Iterator

import pytest
from aiogram.methods import EditMessageText, SendMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import Form, FormAction, Nav, Screen, ViewRequest
from app.crypto import Cipher
from app.logging import JsonFormatter
from app.services import my_requests
from app.services.intake import Intake, Step, draft_context
from app.texts import fa
from tests.conftest import PDF_BYTES, MakeService
from tests.form_helpers import (
    DESCRIPTION,
    attachments,
    buttons,
    drafts,
    fill_to_documents,
    press,
    requests,
    screen,
    submit,
)
from tests.harness import FakeTelegram

A, B = 111, 222


def all_text(tg: FakeTelegram) -> str:
    """Everything the bot showed: messages, edits, toasts and button labels."""
    parts: list[str] = [t for t in tg.texts()]
    parts += [t or "" for t in tg.toasts()]
    for r in tg.requests:
        if isinstance(r, SendMessage | EditMessageText) and r.reply_markup is not None:
            parts += list(buttons(r.reply_markup))
    return "\n".join(parts)


async def test_my_requests_lists_only_own_requests(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await submit(tg, A)
    await submit(tg, B)
    code_a, code_b = (r.tracking_code for r in await requests(session))
    tg.clear()
    await tg.press(B, Nav(screen=Screen.MY_REQUESTS).pack())
    assert screen(tg).text == fa.MY_REQUESTS
    labels = set(buttons(screen(tg).reply_markup))
    assert labels == {
        fa.MY_REQUEST_BUTTON.format(status=fa.STATUS_PENDING_REVIEW, code=code_b),
        fa.BTN_BACK,
    }
    assert code_a not in all_text(tg)


async def test_detail_of_own_request(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await submit(tg, A)
    [request] = await requests(session)
    await tg.press(A, Nav(screen=Screen.MY_REQUESTS).pack())
    await press(
        tg,
        A,
        fa.MY_REQUEST_BUTTON.format(status=fa.STATUS_PENDING_REVIEW, code=request.tracking_code),
    )
    text = screen(tg).text or ""
    assert f"\n<code>{request.tracking_code}</code>\n" in text
    assert "وضعیت: " + fa.STATUS_PENDING_REVIEW in text
    assert "مدارک: ۱ فایل" in text
    # Before an offer is accepted, the customer may cancel (slice 4, م۱۶).
    assert set(buttons(screen(tg).reply_markup)) == {
        fa.BTN_CANCEL_SUBMITTED,
        fa.BTN_BACK,
        fa.BTN_MAIN_MENU,
    }


async def test_empty_list_and_unfinished_draft(tg: FakeTelegram, make_service: MakeService) -> None:
    await make_service()
    await tg.press(A, Nav(screen=Screen.MY_REQUESTS).pack())
    assert screen(tg).text == fa.MY_REQUESTS_EMPTY
    assert set(buttons(screen(tg).reply_markup)) == {fa.BTN_BACK}
    await fill_to_documents(tg, A)
    await tg.press(A, Nav(screen=Screen.MY_REQUESTS).pack())
    await press(tg, A, fa.BTN_DRAFT_ENTRY)
    assert (screen(tg).text or "").startswith("مرحلهٔ ۵ از ۵")


async def test_b_cannot_open_a_request_of_a_by_id(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await submit(tg, A)
    [request] = await requests(session)
    tg.clear()
    await tg.press(B, ViewRequest(request_id=request.id).pack())
    assert tg.toasts() == [fa.REQUEST_NOT_FOUND_TOAST]
    assert screen(tg).text == fa.MY_REQUESTS_EMPTY
    assert request.tracking_code not in all_text(tg)


async def test_missing_and_foreign_ids_get_the_same_answer(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await submit(tg, A)
    [request] = await requests(session)
    tg.clear()
    await tg.press(B, ViewRequest(request_id=request.id).pack())
    foreign = (tg.toasts(), screen(tg).text)
    tg.clear()
    await tg.press(B, ViewRequest(request_id=request.id + 1000).pack())
    assert (tg.toasts(), screen(tg).text) == foreign


async def test_service_layer_refuses_foreign_reads(
    make_service: MakeService, tg: FakeTelegram, session: AsyncSession
) -> None:
    """The check is in the service, not only in what the handler happens to show."""
    await make_service()
    await submit(tg, A)
    [request] = await requests(session)
    user_b = request.user_id + 1000
    assert await my_requests.detail(session, user_b, request.id) is None
    assert await my_requests.list_for(session, user_b) == []
    assert await my_requests.detail(session, request.user_id, request.id) is not None


@pytest.mark.parametrize(
    ("action", "value"),
    [
        (FormAction.CHOOSE, "seller"),
        (FormAction.SHOW, ""),
        (FormAction.RESUME, ""),
        (FormAction.BACK, ""),
        (FormAction.NEXT, ""),
        (FormAction.CANCEL, ""),
        (FormAction.CANCEL_YES, ""),
        (FormAction.RESTART_YES, ""),
        (FormAction.SUBMIT, ""),
        (FormAction.MENU, ""),
    ],
)
async def test_b_cannot_act_on_the_draft_of_a(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    cipher: Cipher,
    action: FormAction,
    value: str,
) -> None:
    await make_service()
    await fill_to_documents(tg, A)
    await tg.send_document(A, PDF_BYTES)
    [draft] = await drafts(session)
    before = (draft.step, draft.answers_enc, draft.is_focused)
    tg.clear()
    await tg.press(B, Form(draft_id=draft.id, step=draft.step, action=action, value=value).pack())
    shown = all_text(tg)
    assert DESCRIPTION not in shown
    assert "contract.pdf" not in shown
    [after] = await drafts(session)
    assert (after.step, after.answers_enc, after.is_focused) == before
    assert len(await attachments(session)) == 1
    assert await requests(session) == []
    stored = json.loads(
        cipher.decrypt(after.answers_enc, draft_context(after.user_id, after.service_id))
    )
    assert stored["role"] == "buyer"


async def test_b_cannot_remove_a_document_of_a(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """B uses B's own draft at the documents step and puts A's document id in the button."""
    await make_service()
    await fill_to_documents(tg, A)
    await tg.send_document(A, PDF_BYTES, unique_id="a-doc")
    await fill_to_documents(tg, B)
    [doc_a] = await attachments(session)
    draft_b = next(d for d in await drafts(session) if d.id != doc_a.draft_id)
    tg.clear()
    await tg.press(
        B,
        Form(
            draft_id=draft_b.id, step=Step.DOCUMENTS, action=FormAction.REMOVE, value=str(doc_a.id)
        ).pack(),
    )
    assert tg.toasts() == [fa.FORM_STALE_TOAST]
    assert [d.id for d in await attachments(session)] == [doc_a.id]


async def test_b_cannot_see_the_documents_of_a_in_its_own_form(
    tg: FakeTelegram, make_service: MakeService
) -> None:
    await make_service()
    await fill_to_documents(tg, A)
    await tg.send_document(A, PDF_BYTES, "a-secret.pdf", unique_id="a-doc")
    await fill_to_documents(tg, B)
    assert "a-secret.pdf" not in (screen(tg).text or "")
    assert fa.DOCS_NONE in (screen(tg).text or "")


async def test_the_same_file_from_two_people_is_two_documents(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """Telegram gives a forwarded file the same unique id; it must not link two people."""
    await make_service()
    await fill_to_documents(tg, A)
    await tg.send_document(A, PDF_BYTES, unique_id="shared")
    await fill_to_documents(tg, B)
    await tg.send_document(B, PDF_BYTES, unique_id="shared")
    docs = await attachments(session)
    assert len(docs) == 2
    assert docs[0].owner_user_id != docs[1].owner_user_id
    assert docs[0].storage_key != docs[1].storage_key


@pytest.fixture
def captured() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    yield stream
    root.removeHandler(handler)
    root.setLevel(old_level)


async def test_refusals_are_logged_with_ids_only_and_no_content(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, captured: io.StringIO
) -> None:
    await make_service()
    await fill_to_documents(tg, A)
    await tg.send_document(A, PDF_BYTES, "نام-محرمانه.pdf", unique_id="a-doc")
    await press(tg, A, fa.BTN_CONTINUE)
    await press(tg, A, fa.BTN_SUBMIT)
    [request] = await requests(session)
    await tg.press(B, ViewRequest(request_id=request.id).pack())
    events = [json.loads(line) for line in captured.getvalue().splitlines()]
    names = {e.get("event") for e in events}
    assert {"attachment.accepted", "request.submitted", "request.access_denied"} <= names
    out = captured.getvalue()
    assert DESCRIPTION not in out
    assert fa.ROLE_BUYER not in out, "the chosen role label"
    assert "نام-محرمانه" not in out
    assert request.tracking_code not in out


async def test_intake_service_never_returns_a_foreign_draft(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, intake: Intake
) -> None:
    await make_service()
    await fill_to_documents(tg, A)
    [draft] = await drafts(session)
    other = draft.user_id + 1000
    assert await intake.focused(session, other) is None
    assert await intake.latest_draft(session, other) is None
    assert type(await intake.show(session, other, draft.id)).__name__ == "Gone"
    assert type(await intake.discard(session, other, draft.id)).__name__ == "Gone"
    assert len(await drafts(session)) == 1


async def test_b_cannot_get_the_code_of_a_with_the_submitted_draft_id(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """After A submits, the draft id leads to A's request only for A (owned_by_event_key)."""
    await make_service()
    await fill_to_documents(tg, A)
    await tg.send_document(A, PDF_BYTES)
    [draft] = await drafts(session)
    await press(tg, A, fa.BTN_CONTINUE)
    await press(tg, A, fa.BTN_SUBMIT)
    [request] = await requests(session)
    tg.clear()
    await tg.press(
        B, Form(draft_id=draft.id, step=Step.REVIEW, action=FormAction.SUBMIT, value="").pack()
    )
    assert tg.toasts() == [fa.EXPIRED_BUTTON_TOAST]
    assert request.tracking_code not in all_text(tg)
    assert len(await requests(session)) == 1
