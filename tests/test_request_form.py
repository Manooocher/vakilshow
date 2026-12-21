"""AC-09: a request for an allowed service is recorded with a unique tracking code.

Also the form rules of docs/ux/flows.md (slice 2): progress, back and cancel on every step,
drafts that survive a restart, input taken only while the form is open, the deadline stop.
"""

import asyncio
import json
import re
from pathlib import Path

import pytest
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import EditMessageText, SendMessage
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import Form, FormAction, Nav, Screen
from app.bot.form_screens import MESSAGE_LIMIT, utf16_length
from app.crypto import Cipher
from app.models import ConsentRecord, FormDraft, ProviderLicence, RequestStatusEvent
from app.services import intake as intake_module
from app.services.container import AppServices
from app.services.intake import Step, draft_context, request_context
from app.storage import FileStorage
from app.texts import fa
from tests.conftest import PDF_BYTES, MakeService, make_tg
from tests.form_helpers import (
    DESCRIPTION,
    attachments,
    buttons,
    drafts,
    fill_to_documents,
    fill_to_review,
    open_form,
    press,
    requests,
    screen,
    submit,
)
from tests.harness import FakeTelegram

CODE_LINE = re.compile(r"<code>([2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4})</code>")


def closed_text() -> str:
    return fa.REQUEST_CLOSED.format(contact=fa.OFFICE_CONTACT)


async def test_no_service_means_closed(tg: FakeTelegram) -> None:
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert screen(tg).text == closed_text()


@pytest.mark.parametrize(
    ("active", "licence", "valid_days"),
    [
        (False, "verified", 30),  # service switched off
        (True, None, 30),  # lawyer without a licence
        (True, "pending", 30),  # licence not verified
        (True, "revoked", 30),
        (True, "verified", -1),  # licence expired yesterday
    ],
)
async def test_service_is_open_only_with_a_verified_valid_licence(
    tg: FakeTelegram, make_service: MakeService, active: bool, licence: str | None, valid_days: int
) -> None:
    await make_service(active=active, licence=licence, valid_days=valid_days)
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    assert screen(tg).text == closed_text()


async def test_intro_shows_the_service_from_the_catalogue_escaped(
    tg: FakeTelegram, make_service: MakeService
) -> None:
    await make_service(title="بررسی <b>قرارداد</b>")
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    text = screen(tg).text or ""
    assert text.startswith("بررسی &lt;b&gt;قرارداد&lt;/b&gt;")
    assert "نظر حقوقی نمی‌دهد" in text
    assert "به این معنا نیست که دفتر پرونده را پذیرفته است" in text
    assert set(buttons(screen(tg).reply_markup)) == {fa.BTN_START_FORM, fa.BTN_BACK}


async def test_full_flow_records_one_request_with_a_tracking_code(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, cipher: Cipher
) -> None:
    service = await make_service()
    await open_form(tg, 111)
    assert screen(tg).text == fa.STEP_ROLE
    assert isinstance(screen(tg), EditMessageText), "navigation edits the message"
    await press(tg, 111, fa.ROLE_TENANT)
    assert screen(tg).text == fa.STEP_CONTRACT
    await press(tg, 111, fa.CONTRACT_LEASE)
    assert screen(tg).text == fa.STEP_DEADLINE
    await press(tg, 111, fa.DEADLINE_NO)
    assert (screen(tg).text or "").startswith(fa.STEP_DESCRIPTION)

    await tg.send_text(111, DESCRIPTION)
    reply = screen(tg)
    assert isinstance(reply, SendMessage), "a reply to a typed message is a new message"
    assert (reply.text or "").startswith(fa.DESCRIPTION_SAVED + "\n\nمرحلهٔ ۵ از ۵")

    await tg.send_document(111, PDF_BYTES, "قرارداد.pdf")
    await press(tg, 111, fa.BTN_CONTINUE)
    review = screen(tg).text or ""
    assert review.startswith("مرور و ثبت")
    assert fa.ROLE_TENANT in review
    assert fa.CONTRACT_LEASE in review
    assert DESCRIPTION in review
    assert "مدارک: ۱ فایل" in review
    assert fa.INTAKE_TERMS in review

    submit_button = buttons(screen(tg).reply_markup)[fa.BTN_SUBMIT]
    tg.clear()
    await tg.press(111, submit_button)
    edited = tg.of_type(EditMessageText)
    assert [e.text for e in edited] == [fa.SUBMITTED_NOTE]
    assert edited[0].reply_markup is None, "the submit button disappears"
    sent = tg.of_type(SendMessage)
    assert len(sent) == 1, "the tracking code arrives as a new message"
    match = CODE_LINE.search(sent[0].text or "")
    assert match, sent[0].text
    assert f"\n{match.group(0)}\n" in (sent[0].text or ""), "the code stands alone on its line"
    assert fa.STATUS_PENDING_REVIEW in (sent[0].text or "")
    assert set(buttons(sent[0].reply_markup)) == {fa.BTN_MY_REQUESTS, fa.BTN_MAIN_MENU}

    [request] = await requests(session)
    assert request.tracking_code == match.group(1)
    assert request.status == "pending_review"
    assert request.service_id == service.id
    assert request.deadline_declared is False
    assert await drafts(session) == []
    [doc] = await attachments(session)
    assert doc.request_id == request.id
    assert doc.draft_id is None

    assert request.answers_enc is not None
    answers = json.loads(
        cipher.decrypt(request.answers_enc, request_context(request.tracking_code))
    )
    assert answers == {
        "role": "tenant",
        "contract": "lease",
        "deadline": "no",
        "description": DESCRIPTION,
        "service_code": service.code,
    }
    assert DESCRIPTION.encode() not in request.answers_enc

    events = (await session.scalars(select(RequestStatusEvent))).all()
    assert [(e.from_status, e.to_status, e.actor_type) for e in events] == [
        (None, "pending_review", "customer")
    ]
    consents = (await session.scalars(select(ConsentRecord))).all()
    assert [(c.consent_type, c.version) for c in consents] == [("intake_terms", 1)]


def test_tracking_codes_use_unambiguous_characters() -> None:
    codes = {intake_module.new_tracking_code() for _ in range(5000)}
    assert len(codes) == 5000
    for code in codes:
        assert re.fullmatch(r"[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}", code), code
        assert not set(code) & set("01OI")


async def test_two_people_get_different_codes(
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    services: AppServices,
    make_service: MakeService,
    session: AsyncSession,
) -> None:
    await make_service()
    await submit(make_tg(sessionmaker, file_storage, services), 111)
    await submit(make_tg(sessionmaker, file_storage, services), 222)
    codes = [r.tracking_code for r in await requests(session)]
    assert len(codes) == 2
    assert len(set(codes)) == 2


async def test_a_code_already_taken_is_not_reused(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await make_service()
    await submit(tg, 111)
    [first] = await requests(session)
    queue = iter([first.tracking_code, "ABCD-EFGH"])
    monkeypatch.setattr(intake_module, "new_tracking_code", lambda: next(queue))
    await submit(tg, 222)
    assert sorted(r.tracking_code for r in await requests(session)) == sorted(
        [first.tracking_code, "ABCD-EFGH"]
    )


async def test_pressing_submit_twice_records_one_request(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await fill_to_review(tg, 111)
    submit_button = buttons(screen(tg).reply_markup)[fa.BTN_SUBMIT]
    await tg.press(111, submit_button)
    tg.clear()
    await tg.press(111, submit_button)
    assert len(await requests(session)) == 1
    assert tg.toasts() == [fa.ALREADY_SUBMITTED_TOAST]
    assert tg.of_type(SendMessage) == [], "the code message is not sent twice"
    assert CODE_LINE.search(screen(tg).text or ""), "the repeated tap shows the same request"


async def test_concurrent_submit_records_one_request(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await fill_to_review(tg, 111)
    submit_button = buttons(screen(tg).reply_markup)[fa.BTN_SUBMIT]
    tg.clear()
    await asyncio.gather(*(tg.press(111, submit_button) for _ in range(4)))
    assert len(await requests(session)) == 1
    assert len((await session.scalars(select(RequestStatusEvent))).all()) == 1
    code_messages = [m for m in tg.of_type(SendMessage) if CODE_LINE.search(m.text or "")]
    assert len(code_messages) == 1, "the tracking code is sent once"
    assert fa.UNEXPECTED_ERROR not in tg.texts()
    assert sorted(t or "" for t in tg.toasts()) == sorted([""] + [fa.ALREADY_SUBMITTED_TOAST] * 3)


async def test_every_step_shows_progress_back_menu_and_cancel(
    tg: FakeTelegram, make_service: MakeService
) -> None:
    await make_service()
    await open_form(tg, 111)
    seen = []
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        seen.append(screen(tg))
        await press(tg, 111, label)
    seen.append(screen(tg))  # description
    await tg.send_text(111, DESCRIPTION)
    seen.append(screen(tg))  # documents
    await tg.send_document(111, PDF_BYTES)
    await press(tg, 111, fa.BTN_CONTINUE)
    seen.append(screen(tg))  # review
    for n, shown in enumerate(seen[:5], start=1):
        assert f"مرحلهٔ {'۱۲۳۴۵'[n - 1]} از ۵" in (shown.text or "")
    for shown in seen:
        labels = set(buttons(shown.reply_markup))
        assert {fa.BTN_BACK, fa.BTN_MAIN_MENU, fa.BTN_CANCEL_REQUEST} <= labels


async def test_back_keeps_answers(tg: FakeTelegram, make_service: MakeService) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.ROLE_SELLER)
    await press(tg, 111, fa.CONTRACT_PRESALE)
    await press(tg, 111, fa.BTN_BACK)
    assert screen(tg).text == fa.STEP_CONTRACT + "\n\n" + fa.CURRENT_CHOICE.format(
        choice=fa.CONTRACT_PRESALE
    )
    await press(tg, 111, fa.BTN_BACK)
    assert screen(tg).text == fa.STEP_ROLE + "\n\n" + fa.CURRENT_CHOICE.format(
        choice=fa.ROLE_SELLER
    )
    await press(tg, 111, fa.BTN_BACK)
    assert set(buttons(screen(tg).reply_markup)) == {fa.BTN_START_FORM, fa.BTN_BACK}
    await press(tg, 111, fa.BTN_START_FORM)
    assert fa.CURRENT_CHOICE.format(choice=fa.ROLE_SELLER) in (screen(tg).text or "")


async def test_going_back_to_the_description_offers_to_keep_it(
    tg: FakeTelegram, make_service: MakeService
) -> None:
    await make_service()
    await fill_to_documents(tg, 111)
    await press(tg, 111, fa.BTN_BACK)
    text = screen(tg).text or ""
    assert fa.CURRENT_DESCRIPTION.format(text=DESCRIPTION) in text
    await press(tg, 111, fa.BTN_CONTINUE)
    assert (screen(tg).text or "").startswith("مرحلهٔ ۵ از ۵")


async def test_button_of_another_step_shows_the_current_step(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    old_step_one = buttons(screen(tg).reply_markup)[fa.ROLE_BUYER]
    await press(tg, 111, fa.ROLE_BUYER)
    await press(tg, 111, fa.CONTRACT_SALE)
    tg.clear()
    await tg.press(111, old_step_one)
    assert tg.toasts() == [fa.FORM_STALE_TOAST]
    assert screen(tg).text == fa.STEP_DEADLINE
    [draft] = await drafts(session)
    assert draft.step == Step.DEADLINE


@pytest.mark.parametrize("value", ["admin", "yes", ""])
async def test_forged_choice_is_ignored(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, value: str
) -> None:
    await make_service()
    await open_form(tg, 111)
    [draft] = await drafts(session)
    tg.clear()
    await tg.press(
        111, Form(draft_id=draft.id, step=1, action=FormAction.CHOOSE, value=value).pack()
    )
    assert tg.toasts() == [fa.FORM_STALE_TOAST]
    [draft] = await drafts(session)
    assert draft.step == Step.ROLE


async def test_legal_deadline_stops_the_request(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.ROLE_BUYER)
    await press(tg, 111, fa.CONTRACT_SALE)
    await press(tg, 111, fa.DEADLINE_YES)
    assert screen(tg).text == fa.DEADLINE_BLOCKED.format(contact=fa.OFFICE_CONTACT)
    [draft] = await drafts(session)
    assert draft.step == Step.DEADLINE
    await press(tg, 111, fa.BTN_BACK)
    assert (screen(tg).text or "").startswith(fa.STEP_DEADLINE)
    assert fa.CURRENT_CHOICE.format(choice=fa.DEADLINE_YES) in (screen(tg).text or "")
    await press(tg, 111, fa.DEADLINE_NO)
    assert (screen(tg).text or "").startswith(fa.STEP_DESCRIPTION)


async def test_submit_with_a_deadline_or_missing_answer_is_refused(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, cipher: Cipher
) -> None:
    """Even a forged state (deadline = yes at the review step) records nothing."""
    await make_service()
    await fill_to_review(tg, 111)
    [draft] = await drafts(session)
    context = draft_context(draft.user_id, draft.service_id)
    answers = json.loads(cipher.decrypt(draft.answers_enc, context)) | {"deadline": "yes"}
    await session.execute(
        update(FormDraft)
        .where(FormDraft.id == draft.id)
        .values(answers_enc=cipher.encrypt(json.dumps(answers).encode(), context))
    )
    await session.commit()
    submit_button = buttons(screen(tg).reply_markup)[fa.BTN_SUBMIT]
    tg.clear()
    await tg.press(111, submit_button)
    assert tg.toasts() == [fa.FORM_INCOMPLETE_TOAST]
    assert (screen(tg).text or "").startswith(fa.STEP_DEADLINE)
    assert await requests(session) == []


async def test_submit_after_the_service_closed_keeps_the_draft(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await fill_to_review(tg, 111)
    await session.execute(update(ProviderLicence).values(status="revoked"))
    await session.commit()
    await press(tg, 111, fa.BTN_SUBMIT)
    assert screen(tg).text == fa.SERVICE_CLOSED_ON_SUBMIT.format(contact=fa.OFFICE_CONTACT)
    assert await requests(session) == []
    assert len(await drafts(session)) == 1


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("کوتاه", fa.DESCRIPTION_TOO_SHORT.format(min="۲۰")),
        ("الف" * 2001, fa.DESCRIPTION_TOO_LONG.format(max="۲۰۰۰")),
    ],
)
async def test_description_length_is_checked(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    cipher: Cipher,
    text: str,
    error: str,
) -> None:
    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    await tg.send_text(111, text)
    assert screen(tg).text == error
    assert {fa.BTN_BACK, fa.BTN_CANCEL_REQUEST} <= set(buttons(screen(tg).reply_markup))
    [draft] = await drafts(session)
    assert draft.step == Step.DESCRIPTION
    stored = json.loads(
        cipher.decrypt(draft.answers_enc, draft_context(draft.user_id, draft.service_id))
    )
    assert "description" not in stored


async def test_text_at_a_choice_step_asks_for_a_button(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await tg.send_text(111, "خریدار هستم")
    assert screen(tg).text == fa.USE_BUTTONS + "\n\n" + fa.STEP_ROLE
    assert fa.ROLE_BUYER in buttons(screen(tg).reply_markup)
    [draft] = await drafts(session)
    assert draft.step == Step.ROLE


async def test_text_after_leaving_the_form_is_not_an_answer(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, cipher: Cipher
) -> None:
    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    await press(tg, 111, fa.BTN_MAIN_MENU)
    assert screen(tg).text == fa.MAIN_MENU_DRAFT_KEPT
    await tg.send_text(111, DESCRIPTION)
    assert screen(tg).text == fa.UNKNOWN_TEXT
    [draft] = await drafts(session)
    stored = json.loads(
        cipher.decrypt(draft.answers_enc, draft_context(draft.user_id, draft.service_id))
    )
    assert "description" not in stored
    assert draft.is_focused is False


async def test_any_other_button_closes_the_form(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await tg.press(111, Nav(screen=Screen.PRIVACY).pack())
    [draft] = await drafts(session)
    assert draft.is_focused is False
    await tg.press(111, Nav(screen=Screen.HOME).pack())
    assert screen(tg).text == fa.MAIN_MENU, "nothing was open any more"


async def test_cancel_command_pauses_the_form_and_keeps_answers(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.ROLE_BUYER)
    tg.clear()
    await tg.send_text(111, "/cancel")
    assert screen(tg).text == fa.FORM_PAUSED
    assert len(await drafts(session)) == 1
    await tg.send_text(111, "/cancel")
    assert screen(tg).text == fa.NOTHING_TO_CANCEL


async def test_menu_command_says_the_draft_was_kept(
    tg: FakeTelegram, make_service: MakeService
) -> None:
    await make_service()
    await open_form(tg, 111)
    await tg.send_text(111, "/menu")
    assert screen(tg).text == fa.MAIN_MENU_DRAFT_KEPT


async def test_unknown_command_is_not_saved_as_the_description(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, cipher: Cipher
) -> None:
    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    await tg.send_text(111, "/help me with the contract please")
    assert screen(tg).text == fa.UNKNOWN_TEXT
    [draft] = await drafts(session)
    stored = json.loads(
        cipher.decrypt(draft.answers_enc, draft_context(draft.user_id, draft.service_id))
    )
    assert "description" not in stored


async def test_draft_survives_a_restart(
    sessionmaker: async_sessionmaker[AsyncSession],
    file_storage: FileStorage,
    services: AppServices,
    make_service: MakeService,
) -> None:
    await make_service()
    before = make_tg(sessionmaker, file_storage, services)
    await open_form(before, 111)
    await press(before, 111, fa.ROLE_BUYER)
    await press(before, 111, fa.CONTRACT_SALE)

    after = make_tg(sessionmaker, file_storage, services)  # a new process, same database
    await after.press(111, Nav(screen=Screen.REQUEST).pack())
    text = screen(after).text or ""
    assert text.startswith("درخواست نیمه‌تمام")
    assert "مرحلهٔ فعلی: ۳ از ۵" in text
    assert re.search(r"آخرین تغییر: [۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2}، ساعت [۰-۹]{2}:[۰-۹]{2}", text)
    await press(after, 111, fa.BTN_RESUME)
    assert screen(after).text == fa.STEP_DEADLINE


async def test_cancel_with_answers_asks_first_and_then_deletes_everything(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    upload_storage: FileStorage,
) -> None:
    await make_service()
    await fill_to_documents(tg, 111)
    await tg.send_document(111, PDF_BYTES)
    [doc] = await attachments(session)
    assert upload_storage.read(doc.storage_key) is not None
    await press(tg, 111, fa.BTN_CANCEL_REQUEST)
    assert screen(tg).text == fa.DISCARD_CONFIRM
    await press(tg, 111, fa.BTN_KEEP)
    assert (screen(tg).text or "").startswith("مرحلهٔ ۵ از ۵")
    await press(tg, 111, fa.BTN_CANCEL_REQUEST)
    await press(tg, 111, fa.BTN_CONFIRM_DISCARD)
    assert screen(tg).text == fa.DRAFT_DISCARDED
    assert await drafts(session) == []
    assert await attachments(session) == []
    assert upload_storage.read(doc.storage_key) is None, "the encrypted file is deleted too"


async def test_cancel_without_answers_needs_no_confirmation(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.BTN_CANCEL_REQUEST)
    assert screen(tg).text == fa.DRAFT_DISCARDED
    assert await drafts(session) == []


async def test_restart_from_the_saved_draft(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.ROLE_BUYER)
    [old] = await drafts(session)
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    await press(tg, 111, fa.BTN_RESTART)
    assert screen(tg).text == fa.DISCARD_CONFIRM
    await press(tg, 111, fa.BTN_KEEP)
    assert (screen(tg).text or "").startswith("درخواست نیمه‌تمام")
    await press(tg, 111, fa.BTN_RESTART)
    await press(tg, 111, fa.BTN_CONFIRM_DISCARD)
    assert screen(tg).text == fa.STEP_ROLE
    [new] = await drafts(session)
    assert new.id != old.id
    assert new.step == Step.ROLE


async def test_buttons_of_a_submitted_draft_are_old(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await fill_to_review(tg, 111)
    back = buttons(screen(tg).reply_markup)[fa.BTN_BACK]
    await press(tg, 111, fa.BTN_SUBMIT)
    tg.clear()
    await tg.press(111, back)
    assert tg.toasts() == [fa.EXPIRED_BUTTON_TOAST]
    assert screen(tg).text == fa.MAIN_MENU


@pytest.mark.parametrize("bad", ["r:0:1:ch:buyer", "r:1:7:ch:buyer", "r:1:1:zz:", "rs:-5"])
async def test_malformed_form_buttons_take_the_old_button_path(
    tg: FakeTelegram, make_service: MakeService, bad: str
) -> None:
    await make_service()
    await tg.press(111, bad)
    assert tg.toasts() == [fa.EXPIRED_BUTTON_TOAST]
    assert screen(tg).text == fa.MAIN_MENU


def test_stored_paths_have_no_names(tmp_path: Path) -> None:
    storage = FileStorage(tmp_path)
    key = storage.new_key()
    storage.write(key, b"x")
    [stored] = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert stored.name == key
    assert re.fullmatch(r"[0-9a-f]{32}", key)


async def test_code_message_failure_shows_the_code_instead_of_an_error(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """The request is committed before Telegram is asked to send the code."""
    await make_service()
    await fill_to_review(tg, 111)
    submit_button = buttons(screen(tg).reply_markup)[fa.BTN_SUBMIT]
    tg.clear()
    tg.session.failures[SendMessage] = TelegramNetworkError(
        method=SendMessage(chat_id=111, text="x"), message="timeout"
    )
    await tg.press(111, submit_button)
    [request] = await requests(session)
    assert fa.UNEXPECTED_ERROR not in tg.texts()
    shown = screen(tg)
    assert isinstance(shown, EditMessageText)
    assert f"<code>{request.tracking_code}</code>" in (shown.text or "")


async def test_code_message_comes_before_the_review_is_closed(
    tg: FakeTelegram, make_service: MakeService
) -> None:
    await make_service()
    await fill_to_review(tg, 111)
    submit_button = buttons(screen(tg).reply_markup)[fa.BTN_SUBMIT]
    tg.clear()
    await tg.press(111, submit_button)
    kinds = [type(r) for r in tg.requests if isinstance(r, SendMessage | EditMessageText)]
    assert kinds == [SendMessage, EditMessageText]


async def test_two_texts_at_once_at_the_description_step(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, cipher: Cipher
) -> None:
    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    tg.clear()
    await asyncio.gather(tg.send_text(111, DESCRIPTION), tg.send_text(111, DESCRIPTION + " دوم"))
    texts = tg.texts()
    assert fa.UNKNOWN_TEXT not in texts
    assert sum(t.startswith(fa.DESCRIPTION_SAVED) for t in texts) == 1
    assert fa.EXPECTS_FILE in texts
    [draft] = await drafts(session)
    assert draft.step == Step.DOCUMENTS
    assert draft.is_focused


async def test_second_tap_on_restart_leaves_no_form_open_behind_the_menu(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.ROLE_BUYER)
    await tg.press(111, Nav(screen=Screen.REQUEST).pack())
    await press(tg, 111, fa.BTN_RESTART)
    confirm = buttons(screen(tg).reply_markup)[fa.BTN_CONFIRM_DISCARD]
    await tg.press(111, confirm)
    tg.clear()
    await tg.press(111, confirm)
    assert tg.toasts() == [fa.EXPIRED_BUTTON_TOAST]
    assert screen(tg).text == fa.MAIN_MENU
    [draft] = await drafts(session)
    assert draft.is_focused is False, "text typed now is not taken as an answer"


async def test_confirm_screen_has_the_main_menu(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await open_form(tg, 111)
    await press(tg, 111, fa.ROLE_BUYER)
    await press(tg, 111, fa.BTN_CANCEL_REQUEST)
    assert fa.BTN_MAIN_MENU in buttons(screen(tg).reply_markup)
    await press(tg, 111, fa.BTN_MAIN_MENU)
    assert screen(tg).text == fa.MAIN_MENU_DRAFT_KEPT
    [draft] = await drafts(session)
    assert draft.is_focused is False


async def test_a_draft_of_a_closed_service_cannot_be_reopened(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    await fill_to_documents(tg, 111)
    await tg.send_text(111, "/menu")
    await session.execute(update(ProviderLicence).values(status="revoked"))
    await session.commit()
    await tg.press(111, Nav(screen=Screen.MY_REQUESTS).pack())
    await press(tg, 111, fa.BTN_DRAFT_ENTRY)
    assert screen(tg).text == closed_text()
    await tg.send_document(111, PDF_BYTES)
    assert screen(tg).text == fa.NON_TEXT_MESSAGE
    assert tg.session.downloads == []
    assert len(await drafts(session)) == 1, "the draft is kept"


@pytest.mark.parametrize("step", [Step.DESCRIPTION, Step.DOCUMENTS])
async def test_forged_continue_without_the_answer_is_refused(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, step: Step
) -> None:
    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    if step == Step.DOCUMENTS:
        await tg.send_text(111, DESCRIPTION)
    [draft] = await drafts(session)
    tg.clear()
    await tg.press(111, Form(draft_id=draft.id, step=step, action=FormAction.NEXT).pack())
    expected = fa.DOCS_REQUIRED_TOAST if step == Step.DOCUMENTS else fa.FORM_STALE_TOAST
    assert tg.toasts() == [expected]
    [draft] = await drafts(session)
    assert draft.step == step


async def test_review_of_the_longest_description_fits_in_one_message(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, cipher: Cipher
) -> None:
    """Emoji count twice in Telegram's 4096 limit; the review shortens only what it shows."""
    longest = "😀" * 2000
    await make_service()
    await open_form(tg, 111)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(tg, 111, label)
    await tg.send_text(111, longest)
    await tg.send_document(111, PDF_BYTES)
    await press(tg, 111, fa.BTN_CONTINUE)
    review = screen(tg).text or ""
    assert utf16_length(review) <= MESSAGE_LIMIT
    assert "…" in review
    assert fa.INTAKE_TERMS in review
    await press(tg, 111, fa.BTN_SUBMIT)
    [request] = await requests(session)
    assert request.answers_enc is not None
    answers = json.loads(
        cipher.decrypt(request.answers_enc, request_context(request.tracking_code))
    )
    assert answers["description"] == longest
