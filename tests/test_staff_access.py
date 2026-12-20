"""AC-04 (P0): unauthorised staff, forged buttons and access outside one's cases are refused.

Each test sends what an attacker can send: a command, or callback data built by hand with
someone else's ids. Nothing of the case may appear, and nothing may change.
"""

import io

from aiogram.methods import SendDocument
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.callbacks import (
    InputAct,
    InputButton,
    OfferAct,
    OfferButton,
    OpenAnswer,
    StaffAct,
)
from app.models import (
    Attachment,
    DocumentAccessLog,
    InformationRequest,
    ProviderLicence,
    Quote,
    ServiceRequest,
)
from app.services.container import AppServices
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    OTHER_CUSTOMER,
    case_button,
    count,
    labels,
    lawyer,
    owner,
    refreshed,
    s,
    staff,
    submitted,
)
from tests.conftest import LAWYER_TG, OWNER_TG, MakeService
from tests.form_helpers import attachments
from tests.harness import FakeTelegram

STRANGER = 333
OPERATOR_TG = 900_010
EDITOR_TG = 900_011
OTHER_LAWYER_TG = 900_012


def nothing_of_the_case(tg: FakeTelegram, request: ServiceRequest) -> None:
    for text in tg.texts():
        assert request.tracking_code not in text
    assert not tg.of_type(SendDocument)


async def test_staff_command_from_a_customer_looks_like_unknown_text(
    tg: FakeTelegram, make_service: MakeService, log_stream: io.StringIO
) -> None:
    await make_service()
    await tg.send_text(STRANGER, "/staff")
    assert tg.texts() == [fa.UNKNOWN_TEXT]
    assert '"event": "staff.access_denied"' in log_stream.getvalue()


async def test_forged_staff_buttons_from_a_customer_are_treated_as_expired(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    docs = await attachments(session)
    tg.clear()
    forged = [
        s(StaffAct.HOME),
        s(StaffAct.QUEUE, val="new"),
        case_button(request.id),
        s(StaffAct.DOC, docs[0].id),
        s(StaffAct.ASK, request.id),
        s(StaffAct.QUOTE, request.id),
        s(StaffAct.REJECT_YES, request.id, "conflict"),
        s(StaffAct.TEAM),
        s(StaffAct.INVITE, val="a"),
        s(StaffAct.ACTIVATE, 1),
    ]
    for data in forged:
        await tg.press(CUSTOMER, data)
    assert set(tg.toasts()) == {fa.EXPIRED_BUTTON_TOAST}
    nothing_of_the_case(tg, request)
    assert (await refreshed(session, request)).status == "pending_review"
    assert await count(session, DocumentAccessLog) == 0, "a non-staff press is not a staff view"


async def test_deactivated_staff_lose_the_panel_at_once(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    member = await lawyer(session)
    boss = await owner(session)
    from app.services import heartbeat
    from app.services import staff as staff_service

    assert await staff_service.deactivate(session, boss, member.id, heartbeat.now_utc())
    tg.clear()
    await tg.send_text(LAWYER_TG, "/staff")
    await tg.press(LAWYER_TG, case_button(request.id))
    assert tg.texts()[0] == fa.UNKNOWN_TEXT
    assert fa.EXPIRED_BUTTON_TOAST in tg.toasts()
    nothing_of_the_case(tg, request)


async def test_operator_and_editor_see_no_cases(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    docs = await attachments(session)
    for telegram_id, role in ((OPERATOR_TG, "OPERATOR"), (EDITOR_TG, "CONTENT_EDITOR")):
        await staff(session, telegram_id, role)
        tg.clear()
        await tg.send_text(telegram_id, "/staff")
        assert tg.texts()[0].startswith("پنل کارکنان")
        if role == "OPERATOR":  # from slice 4 the operator works on support tickets
            assert "تیکت‌های منتظر پاسخ: ۰" in tg.texts()[0]
        else:
            assert "در این نسخه پرونده‌ای به این نقش سپرده نمی‌شود" in tg.texts()[0]
        await tg.press(telegram_id, case_button(request.id))
        await tg.press(telegram_id, s(StaffAct.DOC, docs[0].id))
        await tg.press(telegram_id, s(StaffAct.QUEUE, val="new"))
        await tg.press(telegram_id, s(StaffAct.ASK, request.id))
        await tg.press(telegram_id, s(StaffAct.TEAM))
        assert tg.toasts() == [
            fa.STAFF_NOT_FOUND_TOAST,
            fa.STAFF_NOT_FOUND_TOAST,
            fa.STAFF_ROLE_TOAST,
            fa.STAFF_NOT_FOUND_TOAST,
            fa.STAFF_ROLE_TOAST,
        ]
        nothing_of_the_case(tg, request)
    denied = (await session.scalars(select(DocumentAccessLog))).all()
    assert [d.result for d in denied] == ["denied", "denied"]


async def test_lawyer_of_one_service_cannot_open_another_services_case_by_id(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """User A requests user B's record by id (CLAUDE.md, data protection)."""
    await make_service(code="first", lawyer_tg=OTHER_LAWYER_TG)
    first = await submitted(tg, session, CUSTOMER)
    first_docs = await attachments(session)
    # The second service (LAWYER_TG) is the one the form now offers: deactivate the first.
    from sqlalchemy import update

    from app.models import LegalService

    await session.execute(update(LegalService).values(is_active=False))
    await session.commit()
    await make_service(code="second", lawyer_tg=LAWYER_TG)
    second = await submitted(tg, session, OTHER_CUSTOMER)
    assert first.service_id != second.service_id
    tg.clear()

    await tg.press(LAWYER_TG, case_button(first.id))
    await tg.press(LAWYER_TG, s(StaffAct.DOC, first_docs[0].id))
    await tg.press(LAWYER_TG, s(StaffAct.ASK, first.id))
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, first.id))
    await tg.press(LAWYER_TG, s(StaffAct.REJECT_YES, first.id, "conflict"))
    assert set(tg.toasts()) == {fa.STAFF_NOT_FOUND_TOAST}
    nothing_of_the_case(tg, first)
    assert (await refreshed(session, first)).status == "pending_review"

    tg.clear()
    await tg.send_text(LAWYER_TG, "/staff")
    await tg.press(LAWYER_TG, s(StaffAct.QUEUE, val="new"))
    shown = " ".join(labels(tg.last_screen().reply_markup))
    assert first.tracking_code not in shown
    assert second.tracking_code in shown


async def test_search_does_not_find_a_case_outside_ones_services(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service(code="first", lawyer_tg=OTHER_LAWYER_TG)
    first = await submitted(tg, session)
    await make_service(code="second", lawyer_tg=LAWYER_TG, active=False)
    tg.clear()
    await tg.press(LAWYER_TG, s(StaffAct.SEARCH))
    await tg.send_text(LAWYER_TG, first.tracking_code)
    assert tg.last_screen().text == fa.SEARCH_NOT_FOUND
    nothing_of_the_case(tg, first)


async def test_owner_cannot_quote_or_reject_even_with_forged_buttons(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    request = await submitted(tg, session)
    await owner(session)
    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.QUOTE, request.id))
    await tg.press(OWNER_TG, s(StaffAct.REJECT, request.id))
    await tg.press(OWNER_TG, s(StaffAct.REJECT_REASON, request.id, "conflict"))
    await tg.press(OWNER_TG, s(StaffAct.REJECT_YES, request.id, "conflict"))
    assert set(tg.toasts()) == {fa.STAFF_ROLE_TOAST}
    assert (await refreshed(session, request)).status == "pending_review"
    assert await count(session, Quote) == 0


async def test_lawyer_cannot_use_owner_buttons(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    await make_service()
    licence = (await session.scalars(select(ProviderLicence))).one()
    tg.clear()
    for data in (
        s(StaffAct.TEAM),
        s(StaffAct.INVITE, val="a"),
        s(StaffAct.DEACTIVATE_YES, 1),
        s(StaffAct.LAWYERS),
        s(StaffAct.VERIFY_YES, licence.id),
        s(StaffAct.REVOKE_YES, licence.id),
        s(StaffAct.ACTIVATE, 1),
        s(StaffAct.DEACTIVATE_SERVICE, 1),
    ):
        await tg.press(LAWYER_TG, data)
    assert set(tg.toasts()) == {fa.STAFF_ROLE_TOAST}
    refreshed_licence = await session.get(ProviderLicence, licence.id, populate_existing=True)
    assert refreshed_licence is not None
    assert refreshed_licence.status == "verified"


async def test_customer_cannot_open_someone_elses_question_or_offer(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    await make_service()
    request = await submitted(tg, session, CUSTOMER)
    member = await lawyer(session)
    from app.services import heartbeat

    await services.cases.ask(session, member, request.id, "لطفاً سند مالکیت را بفرستید.")
    info = (await session.scalars(select(InformationRequest))).one()
    tg.clear()
    await tg.press(OTHER_CUSTOMER, OpenAnswer(info_id=info.id).pack())
    await tg.press(OTHER_CUSTOMER, OpenAnswer(info_id=info.id + 1000).pack())
    assert tg.toasts() == [fa.REQUEST_NOT_FOUND_TOAST, fa.REQUEST_NOT_FOUND_TOAST]
    nothing_of_the_case(tg, request)
    assert "سند مالکیت" not in "\n".join(tg.texts())

    # Back to pending_review, then an offer
    customer_id = request.user_id
    await services.customer_cases.open_answer(session, customer_id, info.id)
    state = await services.inputs.current(session, customer_id)
    assert state is not None
    await services.customer_cases.answer_text(session, customer_id, "سند پیوست است.")
    await services.customer_cases.send_answer(session, customer_id, state.id, heartbeat.now_utc())
    await services.cases.quote(
        session,
        member,
        request.id,
        amount=5_000_000,
        scope="بررسی کامل قرارداد و یک جلسهٔ مشاوره.",
        days=7,
        now=heartbeat.now_utc(),
    )
    quote = (await session.scalars(select(Quote))).one()
    tg.clear()
    for act in OfferAct:
        await tg.press(OTHER_CUSTOMER, OfferButton(quote_id=quote.id, act=act).pack())
    assert set(tg.toasts()) == {fa.REQUEST_NOT_FOUND_TOAST}
    nothing_of_the_case(tg, request)
    assert (await refreshed(session, request)).status == "awaiting_customer_acceptance"
    # Someone else's input id in an «in:» button does nothing either.
    await tg.press(OTHER_CUSTOMER, InputButton(input_id=state.id, act=InputAct.SEND).pack())
    assert (await refreshed(session, request)).status == "awaiting_customer_acceptance"


async def test_document_of_a_draft_is_never_shown_to_staff(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """A document still in someone's unsent draft is not part of any case."""
    await make_service()
    from tests.form_helpers import fill_to_review

    await fill_to_review(tg, CUSTOMER)
    draft_doc = (await session.scalars(select(Attachment))).one()
    await owner(session)
    tg.clear()
    await tg.press(OWNER_TG, s(StaffAct.DOC, draft_doc.id))
    assert tg.toasts() == [fa.STAFF_NOT_FOUND_TOAST]
    assert not tg.of_type(SendDocument)


async def test_a_removed_lawyer_rejoining_as_plain_admin_sees_none_of_the_old_cases(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """Verifier F1: deactivation must cut the lawyer from the provider, so a later ADMIN
    invite (with no provider) does not bring the old cases back."""
    from app.models import Provider
    from app.services import heartbeat
    from app.services import staff as staff_service

    await make_service()
    request = await submitted(tg, session)
    [doc] = await attachments(session)
    boss = await owner(session)
    member = await lawyer(session)
    now = heartbeat.now_utc()
    assert await staff_service.deactivate(session, boss, member.id, now)
    provider = (await session.scalars(select(Provider))).one()
    await session.refresh(provider)
    assert provider.staff_member_id is None

    invite = await staff_service.create_invite(session, boss, "ADMIN", now)
    assert invite is not None
    await tg.send_text(LAWYER_TG, f"/start inv_{invite.token}")
    rejoined = await lawyer(session)
    await session.refresh(rejoined)
    assert rejoined.is_active
    assert await staff_service.case_scope(session, rejoined) == set()
    tg.clear()
    await tg.press(LAWYER_TG, case_button(request.id))
    await tg.press(LAWYER_TG, s(StaffAct.DOC, doc.id))
    await tg.press(LAWYER_TG, s(StaffAct.QUOTE, request.id))
    assert set(tg.toasts()) == {fa.STAFF_NOT_FOUND_TOAST}
    nothing_of_the_case(tg, request)


async def test_a_removed_lawyer_can_be_linked_again_with_a_lawyer_invite(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession
) -> None:
    """The same account re-invited for the provider becomes its lawyer again (no crash)."""
    from app.models import Provider
    from app.services import heartbeat
    from app.services import staff as staff_service

    await make_service()
    request = await submitted(tg, session)
    boss = await owner(session)
    member = await lawyer(session)
    now = heartbeat.now_utc()
    assert await staff_service.deactivate(session, boss, member.id, now)
    provider = (await session.scalars(select(Provider))).one()
    invite = await staff_service.create_invite(session, boss, "ADMIN", now, provider.id)
    assert invite is not None
    tg.clear()
    await tg.send_text(LAWYER_TG, f"/start inv_{invite.token}")
    assert tg.texts() == [fa.INVITE_ACCEPTED.format(role=fa.ROLE_LABEL_ADMIN)]
    await session.refresh(provider)
    assert provider.staff_member_id == member.id
    await tg.press(LAWYER_TG, case_button(request.id))
    assert request.tracking_code in tg.texts()[-1]


async def test_customer_cannot_press_the_buttons_of_someone_elses_live_input(
    tg: FakeTelegram, make_service: MakeService, session: AsyncSession, services: AppServices
) -> None:
    """Verifier F10: B forges «in:» buttons with the id of A's open answer input."""
    from app.models import PendingInput

    await make_service()
    request = await submitted(tg, session, CUSTOMER)
    member = await lawyer(session)
    await services.cases.ask(session, member, request.id, "لطفاً سند مالکیت را بفرستید.")
    info = (await session.scalars(select(InformationRequest))).one()
    await tg.press(CUSTOMER, OpenAnswer(info_id=info.id).pack())
    await tg.send_text(CUSTOMER, "سند پیوست است و وکالت‌نامه هم هست.")
    [state] = (await session.scalars(select(PendingInput))).all()
    tg.clear()
    for act in InputAct:
        await tg.press(OTHER_CUSTOMER, InputButton(input_id=state.id, act=act, val="7").pack())
    assert fa.ANSWER_SENT.split("\n")[0] not in "\n".join(tg.texts())
    assert "سند پیوست است" not in "\n".join(tg.texts())
    assert (await refreshed(session, request)).status == "needs_information"
    [still] = (await session.scalars(select(PendingInput))).all()
    assert still.id == state.id, "A's input is untouched"
    # A can still send it.
    tg.clear()
    await tg.press(CUSTOMER, InputButton(input_id=state.id, act=InputAct.SEND).pack())
    assert (await refreshed(session, request)).status == "pending_review"


async def test_a_lawyer_removed_mid_press_cannot_finish_a_change(
    tg: FakeTelegram,
    make_service: MakeService,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    services: AppServices,
) -> None:
    """Verifier F12: the handler loaded the member before the OWNER removed them."""
    from app.services import cases as cases_service
    from app.services import heartbeat
    from app.services import staff as staff_service

    await make_service()
    request = await submitted(tg, session)
    loaded = await lawyer(session)  # as the handler had it
    async with sessionmaker() as other:
        boss = await owner(other)
        assert await staff_service.deactivate(other, boss, loaded.id, heartbeat.now_utc())
    outcome = await services.cases.reject(session, loaded, request.id, "capacity")
    assert isinstance(outcome, cases_service.NotFound)
    assert (await refreshed(session, request)).status == "pending_review"
