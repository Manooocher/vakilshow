"""Every public service function, walked with every role (owner's request after slice 6).

CLAUDE.md: the service layer checks ownership or role on every read and write, without
relying on the handler. This test finds every public function in app/services and requires
each to be in exactly one table:

- STAFF: takes a staff member. Called by every staff role, a deactivated OWNER included.
  The roles not allowed must get the function's refusal; every allowed role must not (the
  control that the call itself is right and the refusal is not an accident).
- PERSON: takes a person's id and the id of a record. Called by the record's owner and by
  every other person, staff included: only the owner may get past the check.
- OWN: takes only the caller's id and acts on the caller's own state. After the customer
  has set up that state, every other person calls it and nothing of the customer's may
  come back; the customer's own call shows that the check can see it.
- EXEMPT: no caller, or a caller-shaped argument for another reason, written down.

A new public function fails test_every_public_function_is_classified until it is placed.
"""

import importlib
import inspect
import pkgutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.services
from app.bot.callbacks import Nav, OfferAct, OfferButton, Screen
from app.crypto import Cipher
from app.models import (
    Attachment,
    DocumentAccessLog,
    InformationRequest,
    LegalService,
    ProviderLicence,
    Quote,
    ServiceRequest,
    StaffMember,
    SupportTicket,
    User,
)
from app.repositories import users as users_repo
from app.services import (
    cases,
    customer_cases,
    heartbeat,
    intake,
    lawyers,
    my_requests,
    privacy,
    staff,
    support,
)
from app.services.container import AppServices
from app.texts import fa
from tests.case_helpers import (
    CUSTOMER,
    OTHER_CUSTOMER,
    labels,
    last_inline,
    rows,
    run_worker,
    submitted,
    tap,
)
from tests.conftest import LAWYER_TG, OWNER_TG, PDF_BYTES, MakeService, get_staff
from tests.form_helpers import drafts, fill_to_documents, fill_to_review, open_form, press
from tests.harness import FakeTelegram
from tests.test_fulfilment import deliver, record_agreement, record_payment
from tests.test_information_request import ask
from tests.test_quotes import quote

# Callers. Every staff role, and a deactivated OWNER (the strongest role, switched off).
STAFF_CALLERS = ("owner", "lawyer", "admin", "operator", "editor", "former_owner")
OTHER_STAFF = {
    "admin": (900_010, "ADMIN"),  # an ADMIN who is no lawyer
    "operator": (900_011, "OPERATOR"),
    "editor": (900_012, "CONTENT_EDITOR"),
    "former_owner": (900_013, "OWNER"),
}
PERSONS = ("customer", "stranger", *STAFF_CALLERS)


@dataclass
class World:
    session: AsyncSession
    services: AppServices
    tg: FakeTelegram
    sessionmaker: async_sessionmaker[AsyncSession]
    cipher: Cipher
    service: LegalService
    members: dict[str, StaffMember]
    users: dict[str, int]
    request: ServiceRequest | None = None
    attachment_id: int = 0
    info_id: int = 0
    quote_id: int = 0
    ticket: SupportTicket | None = None
    ticket_attachment_id: int = 0
    input_id: int = 0
    draft_id: int = 0
    draft_attachment_id: int = 0
    licence_id: int = 0
    notes: dict[str, Any] = field(default_factory=dict)

    @property
    def rid(self) -> int:
        assert self.request is not None
        return self.request.id

    @property
    def tid(self) -> int:
        assert self.ticket is not None
        return self.ticket.id


def now() -> Any:
    return heartbeat.now_utc()


# States, each built the way people build it: through the bot where a person acts.
async def _base(w: World) -> None:
    w.licence_id = (await rows(w.session, ProviderLicence))[-1].id


async def _submitted(w: World) -> None:
    w.request = await submitted(w.tg, w.session)
    w.attachment_id = (
        await w.session.scalars(select(Attachment.id).where(Attachment.request_id == w.rid))
    ).first() or 0
    assert w.attachment_id


async def _question(w: World) -> None:
    await _submitted(w)
    await ask(w.tg, w.rid)
    w.info_id = (await rows(w.session, InformationRequest))[-1].id


async def _answer_input(w: World) -> None:
    await _question(w)
    customer = w.users["customer"]
    opened = await w.services.customer_cases.open_answer(w.session, customer, w.info_id)
    assert isinstance(opened, customer_cases.AnswerView)
    state = await w.services.inputs.current(w.session, customer)
    assert state is not None
    w.input_id = state.id


async def _offer(w: World) -> None:
    await _submitted(w)
    await quote(w.tg, w.rid)
    await run_worker(w.tg, w.sessionmaker, w.cipher)
    w.quote_id = (await rows(w.session, Quote))[-1].id


async def _phone(w: World) -> None:
    await _offer(w)
    await w.tg.press(CUSTOMER, OfferButton(quote_id=w.quote_id, act=OfferAct.ACCEPT_YES).pack())


async def _agreement(w: World) -> None:
    await _phone(w)
    await w.tg.send_text(CUSTOMER, fa.BTN_NO_PHONE)


async def _payment(w: World) -> None:
    await _agreement(w)
    await record_agreement(w.tg, w.rid, payment_first=True)


async def _in_progress(w: World) -> None:
    await _payment(w)
    await record_payment(w.tg, w.rid)


async def _delivered(w: World) -> None:
    await _in_progress(w)
    await deliver(w.tg, w.rid)


async def _ticket(w: World) -> None:
    """A ticket about the customer's request, with a file, referred to the lawyer."""
    await _submitted(w)
    assert w.request is not None
    tg = w.tg
    await tg.press(CUSTOMER, Nav(screen=Screen.SUPPORT).pack())
    await tap(tg, CUSTOMER, fa.BTN_NEW_TICKET)
    await tap(tg, CUSTOMER, fa.CATEGORY_REQUEST)
    choices = labels(last_inline(tg).reply_markup)
    await tap(tg, CUSTOMER, next(c for c in choices if w.request.tracking_code in c))
    await tg.send_text(CUSTOMER, "پیام آزمایشی دربارهٔ همین درخواست.")
    await tg.send_document(CUSTOMER, PDF_BYTES, "t.pdf", unique_id="ticket-file")
    await tap(tg, CUSTOMER, fa.BTN_CONTINUE)
    await tap(tg, CUSTOMER, fa.BTN_SEND_TICKET)
    w.ticket = (await rows(w.session, SupportTicket))[-1]
    referred = await w.services.support.refer(w.session, w.members["operator"], w.tid)
    assert isinstance(referred, support.Sent), referred
    w.ticket = await w.session.get(SupportTicket, w.tid, populate_existing=True)
    w.ticket_attachment_id = (
        await w.session.scalars(select(Attachment.id).where(Attachment.ticket_id == w.tid))
    ).first() or 0
    assert w.ticket_attachment_id


async def _staff_answer(w: World) -> None:
    await _ticket(w)
    state = await w.services.support.start_answer(w.session, w.members["operator"], w.tid)
    assert not isinstance(state, support.NotFound | support.Closed)
    await w.services.inputs.save(w.session, state, step=2, data={"text": "پاسخ دفتر به این پیام."})
    await w.session.commit()
    w.input_id = state.id


async def _ticket_draft(w: World) -> None:
    customer = w.users["customer"]
    state = await w.services.support.start_new(w.session, customer)
    assert not isinstance(state, support.TooMany)
    chosen = await w.services.support.choose_category(w.session, customer, state.id, "bot")
    assert isinstance(chosen, support.Draft), chosen
    w.input_id = state.id


async def _draft_description(w: World) -> None:
    """The customer's form, open at step 4 (the description)."""
    await open_form(w.tg, CUSTOMER)
    for label in (fa.ROLE_BUYER, fa.CONTRACT_SALE, fa.DEADLINE_NO):
        await press(w.tg, CUSTOMER, label)
    w.draft_id = (await drafts(w.session))[-1].id


async def _draft_documents(w: World) -> None:
    """At step 5 (documents), with one document."""
    await fill_to_documents(w.tg, CUSTOMER)
    await w.tg.send_document(CUSTOMER, PDF_BYTES, "قرارداد.pdf", "doc1")
    await _found_draft(w)


async def _draft(w: World) -> None:
    """At the review step, with one document."""
    await fill_to_review(w.tg, CUSTOMER)
    await _found_draft(w)


async def _found_draft(w: World) -> None:
    w.draft_id = (await drafts(w.session))[-1].id
    w.draft_attachment_id = (
        await w.session.scalars(select(Attachment.id).where(Attachment.draft_id == w.draft_id))
    ).first() or 0
    assert w.draft_attachment_id


STATES: dict[str, Callable[[World], Awaitable[None]]] = {
    "base": _base,
    "submitted": _submitted,
    "question": _question,
    "answer_input": _answer_input,
    "offer": _offer,
    "phone": _phone,
    "agreement": _agreement,
    "payment": _payment,
    "in_progress": _in_progress,
    "delivered": _delivered,
    "ticket": _ticket,
    "staff_answer": _staff_answer,
    "ticket_draft": _ticket_draft,
    "draft": _draft,
    "draft_description": _draft_description,
    "draft_documents": _draft_documents,
}

Call = Callable[[World, str], Awaitable[object]]


@dataclass(frozen=True)
class Walk:
    """`call(world, caller)`; `refused(result)` is the function's own refusal."""

    state: str
    allowed: frozenset[str]
    call: Call
    refused: Callable[[Any], bool]


def walk(state: str, allowed: str, call: Call, refused: Callable[[Any], bool]) -> Walk:
    return Walk(state, frozenset(allowed.split()), call, refused)


def is_none(result: object) -> bool:
    return result is None


def is_false(result: object) -> bool:
    return result is False


def case_refused(result: object) -> bool:
    return isinstance(result, cases.NotFound | cases.Denied)


def ticket_refused(result: object) -> bool:
    return isinstance(result, support.NotFound)


def customer_refused(result: object) -> bool:
    return isinstance(result, customer_cases.NotFound)


def gone(result: object) -> bool:
    return isinstance(result, intake.Gone)


def pdf(name: str, unique_id: str) -> dict[str, Any]:
    return {
        "data": PDF_BYTES,
        "claimed_type": "application/pdf",
        "original_name": name,
        "file_unique_id": unique_id,
    }


def m(w: World, caller: str) -> StaffMember:
    return w.members[caller]


def u(w: World, caller: str) -> int:
    return w.users[caller]


async def _logged(w: World, caller: str, service: Any, attachment_id: int) -> str:
    """What the access log records when this caller reports having sent the file."""
    await service.log_view(w.session, m(w, caller), attachment_id, "sent")
    last = (await rows(w.session, DocumentAccessLog))[-1]
    return last.result


async def _ticket_queues(w: World, caller: str) -> list[int]:
    found: list[int] = []
    for name in support.STAFF_QUEUES:
        found += [t.id for t in await w.services.support.queue(w.session, m(w, caller), name)]
    return found


async def _cases_queues(w: World, caller: str) -> list[int]:
    found: list[int] = []
    for name in cases.QUEUES:
        found += [r.id for r in await w.services.cases.queue(w.session, m(w, caller), name)]
    return found


def _no_counts(result: object) -> bool:
    if isinstance(result, cases.Overview):
        return not any(result.counts.values()) and result.undelivered == 0
    if isinstance(result, support.StaffOverview):
        return result.open == result.answered == result.mine == 0
    raise TypeError(result)


# Staff functions: the roles that may get past the check; all others must be refused.
STAFF: dict[str, Walk] = {
    "backups.Backups.panel": walk(
        "base", "owner",
        lambda w, c: w.services.backups.panel(w.session, m(w, c)), is_none),
    "cases.Cases.overview": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.overview(w.session, m(w, c)), _no_counts),
    "cases.Cases.queue": walk(
        "submitted", "owner lawyer", _cases_queues, lambda r: r == []),
    "cases.Cases.actions": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.actions(w.session, m(w, c), w.request),  # type: ignore[arg-type]
        lambda r: r == frozenset()),
    "cases.Cases.view": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.view(w.session, m(w, c), w.rid), is_none),
    "cases.Cases.find": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.find(
            w.session, m(w, c), w.request.tracking_code),  # type: ignore[union-attr]
        is_none),
    "cases.Cases.document": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.document(w.session, m(w, c), w.attachment_id), is_none),
    "cases.Cases.log_view": walk(
        "submitted", "owner lawyer",
        lambda w, c: _logged(w, c, w.services.cases, w.attachment_id),
        lambda r: r == "denied"),
    "cases.Cases.check": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.check(w.session, m(w, c), w.rid, "ask"), case_refused),
    "cases.Cases.ask": walk(
        "submitted", "owner lawyer",
        lambda w, c: w.services.cases.ask(w.session, m(w, c), w.rid, "لطفاً سند مالکیت را بفرستید."),
        case_refused),
    "cases.Cases.quote": walk(
        "submitted", "lawyer",
        lambda w, c: w.services.cases.quote(
            w.session, m(w, c), w.rid, amount=15_000_000, scope="بررسی کامل قرارداد.",
            days=7, now=now()),
        case_refused),
    "cases.Cases.reject": walk(
        "submitted", "lawyer",
        lambda w, c: w.services.cases.reject(w.session, m(w, c), w.rid, "capacity"),
        case_refused),
    "cases.Cases.record_agreement": walk(
        "agreement", "owner lawyer",
        lambda w, c: w.services.cases.record_agreement(
            w.session, m(w, c), w.rid, signed_on=date.today(), payment_first=True, now=now()),
        case_refused),
    "cases.Cases.record_payment": walk(
        "payment", "owner lawyer",
        lambda w, c: w.services.cases.record_payment(w.session, m(w, c), w.rid, "پیگیری ۱۲۳"),
        case_refused),
    "cases.Cases.delivery_draft": walk(
        "in_progress", "lawyer",
        lambda w, c: w.services.cases.delivery_draft(w.session, m(w, c), w.rid), case_refused),
    "cases.Cases.delivery_note": walk(
        "in_progress", "lawyer",
        lambda w, c: w.services.cases.delivery_note(w.session, m(w, c), w.rid, "نتیجهٔ بررسی."),
        case_refused),
    "cases.Cases.delivery_room": walk(
        "in_progress", "lawyer",
        lambda w, c: w.services.cases.delivery_room(w.session, m(w, c), w.rid, "res-x"),
        case_refused),
    "cases.Cases.delivery_file": walk(
        "in_progress", "lawyer",
        lambda w, c: w.services.cases.delivery_file(
            w.session, m(w, c), w.rid, **pdf("r.pdf", "res-x")),
        case_refused),
    "cases.Cases.deliver": walk(
        "in_progress", "lawyer",
        lambda w, c: w.services.cases.deliver(w.session, m(w, c), w.rid, now()), case_refused),
    "cases.Cases.close": walk(
        "delivered", "lawyer",
        lambda w, c: w.services.cases.close(w.session, m(w, c), w.rid), case_refused),
    "cases.Cases.stop": walk(
        "in_progress", "owner lawyer",
        lambda w, c: w.services.cases.stop(w.session, m(w, c), w.rid, "office_unable"),
        case_refused),
    "lawyers.overview": walk(
        "base", "owner",
        lambda w, c: lawyers.overview(w.session, m(w, c), now()), lambda r: r == ([], [])),
    "lawyers.provider_detail": walk(
        "base", "owner",
        lambda w, c: lawyers.provider_detail(w.session, m(w, c), w.service.provider_id or 0, now()),
        is_none),
    "lawyers.service_detail": walk(
        "base", "owner",
        lambda w, c: lawyers.service_detail(w.session, m(w, c), w.service.id, now()), is_none),
    "lawyers.provider_of_licence": walk(
        "base", "owner",
        lambda w, c: lawyers.provider_of_licence(w.session, m(w, c), w.licence_id, now()),
        is_none),
    "lawyers.verify_licence": walk(
        "base", "owner",
        lambda w, c: lawyers.verify_licence(w.session, m(w, c), w.licence_id, now()),
        lambda r: r == "denied"),
    "lawyers.revoke_licence": walk(
        "base", "owner",
        lambda w, c: lawyers.revoke_licence(w.session, m(w, c), w.licence_id, now()),
        lambda r: r == "denied"),
    "lawyers.activate_service": walk(
        "base", "owner",
        lambda w, c: lawyers.activate_service(w.session, m(w, c), w.service.id, now()),
        lambda r: r == "denied"),
    "lawyers.deactivate_service": walk(
        "base", "owner",
        lambda w, c: lawyers.deactivate_service(w.session, m(w, c), w.service.id),
        lambda r: r == "denied"),
    "privacy.Privacy.panel": walk(
        "base", "owner",
        lambda w, c: w.services.privacy.panel(w.session, m(w, c)), is_none),
    "privacy.Privacy.access_log": walk(
        "submitted", "owner",
        lambda w, c: w.services.privacy.access_log(w.session, m(w, c), w.rid), is_none),
    "privacy.Privacy.open_cases": walk(
        "submitted", "owner",
        lambda w, c: w.services.privacy.open_cases(w.session, m(w, c)), is_none),
    "privacy.Privacy.case_code": walk(
        "submitted", "owner",
        lambda w, c: w.services.privacy.case_code(w.session, m(w, c), w.rid), is_none),
    "staff.case_scope": walk(
        "base", "owner lawyer",
        lambda w, c: staff.case_scope(w.session, m(w, c)), lambda r: r == set()),
    "staff.can_see": walk(
        "submitted", "owner lawyer",
        lambda w, c: staff.can_see(w.session, m(w, c), w.request),  # type: ignore[arg-type]
        is_false),
    "staff.is_lawyer_of": walk(
        "submitted", "lawyer",
        lambda w, c: staff.is_lawyer_of(w.session, m(w, c), w.request),  # type: ignore[arg-type]
        is_false),
    "staff.sees_cases": walk(
        "base", "owner lawyer admin", lambda w, c: _sync(staff.sees_cases(m(w, c))), is_false),
    "staff.is_owner": walk(
        "base", "owner", lambda w, c: _sync(staff.is_owner(m(w, c))), is_false),
    "staff.create_invite": walk(
        "base", "owner",
        lambda w, c: staff.create_invite(w.session, m(w, c), "OPERATOR", now()), is_none),
    "staff.team": walk(
        "base", "owner", lambda w, c: staff.team(w.session, m(w, c)), lambda r: r == []),
    "staff.member": walk(
        "base", "owner",
        lambda w, c: staff.member(w.session, m(w, c), w.members["operator"].id), is_none),
    "staff.deactivate": walk(
        "base", "owner",
        lambda w, c: staff.deactivate(w.session, m(w, c), w.members["editor"].id, now()),
        is_false),
    "support.Support.sees_tickets": walk(
        "base", "owner lawyer admin operator",
        lambda w, c: _sync(w.services.support.sees_tickets(m(w, c))), is_false),
    "support.Support.can_see": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.can_see(w.session, m(w, c), w.ticket),  # type: ignore[arg-type]
        is_false),
    "support.Support.overview": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.overview(w.session, m(w, c)), _no_counts),
    "support.Support.queue": walk(
        "ticket", "owner lawyer operator", _ticket_queues, lambda r: r == []),
    "support.Support.staff_view": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.staff_view(w.session, m(w, c), w.tid), is_none),
    "support.Support.find": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.find(
            w.session, m(w, c), w.ticket.ticket_code),  # type: ignore[union-attr]
        is_none),
    "support.Support.file": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.file(w.session, m(w, c), w.ticket_attachment_id),
        is_none),
    "support.Support.log_view": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: _logged(w, c, w.services.support, w.ticket_attachment_id),
        lambda r: r == "denied"),
    "support.Support.start_answer": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.start_answer(w.session, m(w, c), w.tid), ticket_refused),
    "support.Support.answer": walk(
        "staff_answer", "operator",
        lambda w, c: w.services.support.answer(w.session, m(w, c), w.input_id),
        # Someone else's input is refused as Stale, the same as a stale button.
        lambda r: isinstance(r, support.NotFound | support.Stale)),
    "support.Support.take": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.take(w.session, m(w, c), w.tid), ticket_refused),
    "support.Support.refer": walk(
        "ticket", "owner operator",
        lambda w, c: w.services.support.refer(w.session, m(w, c), w.tid), ticket_refused),
    "support.Support.close": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: w.services.support.close(w.session, m(w, c), w.tid, now()), ticket_refused),
}  # fmt: skip


async def _sync(value: object) -> object:
    return value


# A person's id with a record's id: only the customer who owns the record gets past.
# recipient_sees is keyed by a person's id but is a staff check: allowed are the staff who
# see the ticket.
PERSON: dict[str, Walk] = {
    "my_requests.detail": walk(
        "submitted", "customer",
        lambda w, c: my_requests.detail(w.session, u(w, c), w.rid), is_none),
    "customer_cases.CustomerCases.open_answer": walk(
        "question", "customer",
        lambda w, c: w.services.customer_cases.open_answer(w.session, u(w, c), w.info_id),
        customer_refused),
    "customer_cases.CustomerCases.answer_file": walk(
        "answer_input", "customer",
        lambda w, c: w.services.customer_cases.answer_file(
            w.session, u(w, c), w.input_id, **pdf("a.pdf", "ans-x")),
        customer_refused),
    "customer_cases.CustomerCases.send_answer": walk(
        "answer_input", "customer",
        lambda w, c: w.services.customer_cases.send_answer(w.session, u(w, c), w.input_id, now()),
        customer_refused),
    "customer_cases.CustomerCases.offer": walk(
        "offer", "customer",
        lambda w, c: w.services.customer_cases.offer(w.session, u(w, c), w.quote_id, now()),
        customer_refused),
    "customer_cases.CustomerCases.accept": walk(
        "offer", "customer",
        lambda w, c: w.services.customer_cases.accept(w.session, u(w, c), w.quote_id, now()),
        customer_refused),
    "customer_cases.CustomerCases.decline": walk(
        "offer", "customer",
        lambda w, c: w.services.customer_cases.decline(w.session, u(w, c), w.quote_id, now()),
        customer_refused),
    "customer_cases.CustomerCases.cancel": walk(
        "submitted", "customer",
        lambda w, c: w.services.customer_cases.cancel(w.session, u(w, c), w.rid, now()),
        customer_refused),
    "customer_cases.CustomerCases.result": walk(
        "delivered", "customer",
        lambda w, c: w.services.customer_cases.result(w.session, u(w, c), w.rid),
        customer_refused),
    "inputs.Inputs.owned": walk(
        "answer_input", "customer",
        lambda w, c: w.services.inputs.owned(w.session, u(w, c), w.input_id, lock=False),
        is_none),
    "intake.Intake.show": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.show(w.session, u(w, c), w.draft_id), gone),
    "intake.Intake.resume": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.resume(w.session, u(w, c), w.draft_id, now()), gone),
    "intake.Intake.leave": walk(
        "draft", "customer", lambda w, c: _left(w, c), lambda r: r is True),
    "intake.Intake.choose": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.choose(w.session, u(w, c), w.draft_id, 1, "x"), gone),
    "intake.Intake.back": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.back(w.session, u(w, c), w.draft_id, 2), gone),
    "intake.Intake.advance": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.advance(w.session, u(w, c), w.draft_id, 1), gone),
    "intake.Intake.describe": walk(
        "draft_description", "customer",
        lambda w, c: w.services.intake.describe(
            w.session, u(w, c), w.draft_id, "خریدار هستم و پیش از امضا بررسی می‌خواهم."),
        gone),
    "intake.Intake.add_document": walk(
        "draft_documents", "customer",
        lambda w, c: w.services.intake.add_document(
            w.session, u(w, c), w.draft_id, **pdf("d.pdf", "draft-x")),
        gone),
    "intake.Intake.remove_document": walk(
        "draft_documents", "customer",
        lambda w, c: w.services.intake.remove_document(
            w.session, u(w, c), w.draft_id, 5, w.draft_attachment_id),
        gone),
    "intake.Intake.discard": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.discard(w.session, u(w, c), w.draft_id), gone),
    "intake.Intake.restart": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.restart(w.session, u(w, c), w.draft_id, now()), gone),
    "intake.Intake.submit": walk(
        "draft", "customer",
        lambda w, c: w.services.intake.submit(w.session, u(w, c), w.draft_id, 1, now()), gone),
    "support.Support.own_ticket": walk(
        "ticket", "customer",
        lambda w, c: w.services.support.own_ticket(w.session, u(w, c), w.tid), ticket_refused),
    "support.Support.start_reply": walk(
        "ticket", "customer",
        lambda w, c: w.services.support.start_reply(w.session, u(w, c), w.tid), ticket_refused),
    "support.Support.close_own": walk(
        "ticket", "customer",
        lambda w, c: w.services.support.close_own(w.session, u(w, c), w.tid, now()),
        ticket_refused),
    "support.Support.choose_category": walk(
        "submitted", "customer", lambda w, c: _ticket_about_the_request(w, c), ticket_refused),
    "support.Support.current_draft": walk(
        "ticket_draft", "customer",
        lambda w, c: w.services.support.current_draft(w.session, u(w, c), w.input_id),
        ticket_refused),
    "support.Support.back_to_category": walk(
        "ticket_draft", "customer",
        lambda w, c: w.services.support.back_to_category(w.session, u(w, c), w.input_id),
        is_none),
    "support.Support.draft_file": walk(
        "ticket_draft", "customer",
        lambda w, c: w.services.support.draft_file(
            w.session, u(w, c), w.input_id, **pdf("s.pdf", "tk-x")),
        ticket_refused),
    "support.Support.review": walk(
        "ticket_draft", "customer",
        lambda w, c: w.services.support.review(w.session, u(w, c), w.input_id), ticket_refused),
    "support.Support.back_to_message": walk(
        "ticket_draft", "customer",
        lambda w, c: w.services.support.back_to_message(w.session, u(w, c), w.input_id),
        ticket_refused),
    "support.Support.send": walk(
        "ticket_draft", "customer",
        lambda w, c: w.services.support.send(w.session, u(w, c), w.input_id, now()),
        ticket_refused),
    "support.recipient_sees": walk(
        "ticket", "owner lawyer operator",
        lambda w, c: support.recipient_sees(w.session, u(w, c), w.tid), is_false),
}  # fmt: skip


async def _left(w: World, caller: str) -> bool:
    """leave() returns nothing: what shows is whether the customer's form is still open."""
    await w.services.intake.leave(w.session, u(w, caller), w.draft_id)
    return await w.services.intake.focused(w.session, u(w, "customer")) is not None


async def _ticket_about_the_request(w: World, caller: str) -> object:
    """Each person starts a ticket of their own and names the customer's request."""
    state = await w.services.support.start_new(w.session, u(w, caller))
    assert not isinstance(state, support.TooMany)
    return await w.services.support.choose_category(
        w.session, u(w, caller), state.id, "request", w.rid
    )


@dataclass(frozen=True)
class Own:
    """`call(world, caller)`; `reveals(world, result)`: the customer's state came back."""

    state: str
    call: Call
    reveals: Callable[[World, Any], bool]


async def _person(w: World, caller: str) -> User:
    user = await w.session.get(User, u(w, caller))
    assert user is not None
    return user


async def _deletion(w: World, caller: str) -> object:
    return await w.services.privacy.deletion(w.session, await _person(w, caller))


async def _erase(w: World, caller: str) -> bool:
    """Each person erases their own data: whether the customer's request text survived."""
    user = await _person(w, caller)
    expected = await w.services.privacy.deletion(w.session, user)
    if isinstance(expected, privacy.Confirm):
        await w.services.privacy.erase_person(w.session, user, expected, now())
    request = await w.session.get(ServiceRequest, w.rid, populate_existing=True)
    return request is not None and request.answers_enc is not None


OWN: dict[str, Own] = {
    "my_requests.list_for": Own(
        "submitted", lambda w, c: my_requests.list_for(w.session, u(w, c)),
        lambda w, r: w.rid in [x.id for x in r]),
    "support.Support.own_tickets": Own(
        "ticket", lambda w, c: w.services.support.own_tickets(w.session, u(w, c)),
        lambda w, r: w.tid in [x.id for x in r]),
    "support.Support.own_requests": Own(
        "submitted", lambda w, c: w.services.support.own_requests(w.session, u(w, c)),
        lambda w, r: w.rid in [x.id for x in r]),
    "support.Support.draft_text": Own(
        "ticket_draft", lambda w, c: w.services.support.draft_text(
            w.session, u(w, c), "متن پیام برای پشتیبانی."),
        lambda w, r: isinstance(r, support.Draft)),
    "support.Support.room_for_file": Own(
        "ticket_draft", lambda w, c: w.services.support.room_for_file(w.session, u(w, c), "x"),
        lambda w, r: isinstance(r, support.Draft)),
    "customer_cases.CustomerCases.current_answer": Own(
        "answer_input", lambda w, c: w.services.customer_cases.current_answer(w.session, u(w, c)),
        lambda w, r: r is not None),
    "customer_cases.CustomerCases.answer_text": Own(
        "answer_input",
        lambda w, c: w.services.customer_cases.answer_text(w.session, u(w, c), "پاسخ."),
        lambda w, r: isinstance(r, customer_cases.AnswerView)),
    "customer_cases.CustomerCases.answer_for_file": Own(
        "answer_input",
        lambda w, c: w.services.customer_cases.answer_for_file(w.session, u(w, c), "ans-y"),
        lambda w, r: isinstance(r, customer_cases.AnswerView)),
    "customer_cases.CustomerCases.phone_pending": Own(
        "phone", lambda w, c: w.services.customer_cases.phone_pending(w.session, u(w, c)),
        lambda w, r: r is True),
    "customer_cases.CustomerCases.save_phone": Own(
        "phone",
        lambda w, c: w.services.customer_cases.save_phone(w.session, u(w, c), "09121234567"),
        lambda w, r: r != "not_asked"),
    "customer_cases.CustomerCases.decline_phone": Own(
        "phone", lambda w, c: w.services.customer_cases.decline_phone(w.session, u(w, c)),
        lambda w, r: r is True),
    "intake.Intake.entry": Own(
        "draft", lambda w, c: w.services.intake.entry(w.session, u(w, c), now()),
        lambda w, r: isinstance(r, intake.Found)),
    "intake.Intake.latest_draft": Own(
        "draft", lambda w, c: w.services.intake.latest_draft(w.session, u(w, c)),
        lambda w, r: r is not None),
    "intake.Intake.focused": Own(
        "draft", lambda w, c: w.services.intake.focused(w.session, u(w, c)),
        lambda w, r: r is not None),
    "intake.Intake.unfocus": Own(
        "draft", lambda w, c: w.services.intake.unfocus(w.session, u(w, c)),
        lambda w, r: r is True),
    "inputs.Inputs.focused": Own(
        "answer_input", lambda w, c: w.services.inputs.focused(w.session, u(w, c)),
        lambda w, r: r is not None),
    "inputs.Inputs.current": Own(
        "answer_input", lambda w, c: w.services.inputs.current(w.session, u(w, c)),
        lambda w, r: r is not None),
    "inputs.Inputs.unfocus": Own(
        "answer_input", lambda w, c: w.services.inputs.unfocus(w.session, u(w, c)),
        lambda w, r: r is True),
    "privacy.Privacy.deletion": Own(
        "submitted", _deletion,
        lambda w, r: isinstance(r, privacy.Confirm) and r.pending > 0),
    "privacy.Privacy.erase_person": Own(
        "submitted", _erase, lambda w, r: r is False),
}  # fmt: skip

# No caller, or a caller-shaped argument that is not a check, each with its reason.
EXEMPT: dict[str, str] = {
    **dict.fromkeys(
        [
            "cases.question_context", "cases.answer_context", "cases.scope_context",
            "cases.phone_context", "cases.reference_context", "cases.note_context",
            "cases.agreement_date_ok", "documents.file_context", "documents.name_context",
            "documents.check", "intake.request_context", "intake.new_tracking_code",
            "intake.first_missing_step", "support.body_context", "support.new_ticket_code",
            "staff.token_hash", "uploads.type_from_name", "uploads.pdf_is_active",
            "uploads.type_from_content", "uploads.too_big", "catalog.validate_pdf",
            "catalog.validate_catalogue_text", "lawyers.has_forbidden_phrase",
            "lawyers.licence_state", "users.parse_source", "heartbeat.now_utc",
            "heartbeat.health_problems", "notifications.next_attempt",
        ],
        "pure: no database and no stored data",
    ),
    **dict.fromkeys(
        [
            "cases.expire_quote", "cases.expire_due", "backups.Backups.alerts",
            "notices.obsolete", "notices.content", "notifications.enqueue",
            "notifications.staff_recipient", "notifications.notify_staff",
            "notifications.schedule_deletion", "notifications.record_protected_message",
            "privacy.Privacy.sweep", "privacy.Privacy.sweep_due",
            "privacy.Privacy.record_offline_copy", "privacy.Privacy.daily_copy_due",
            "privacy.Privacy.owner_chats", "reminders.licence_reminders",
            "reminders.outage_notice", "heartbeat.on_startup", "heartbeat.telegram_reachable",
            "heartbeat.run", "heartbeat.telegram_ok_at",
        ],
        "worker or startup: no person calls it; recipients are chosen and re-checked inside",
    ),
    **dict.fromkeys(
        [
            "catalog.add_file", "lawyers.add_lawyer", "lawyers.add_licence",
            "lawyers.set_service", "legal_services.seed_sample", "staff.sync_owner",
            "container.retention_policy", "container.build_services", "container.backup_view",
        ],
        "server command or wiring: run by whoever controls the server, never by the bot",
    ),
    **dict.fromkeys(
        ["catalog.list_files", "catalog.get_file", "legal_services.current"],
        "public: the free files and the open service are shown to everyone",
    ),
    **dict.fromkeys(
        [
            "documents.DocumentStore.write", "documents.DocumentStore.original_name",
            "documents.DocumentStore.read", "documents.DocumentStore.delete",
            "inputs.Inputs.save", "inputs.Inputs.remove", "intake.Intake.can_accept_document",
            "catalog.finish_delivery", "lawyers.provider_view", "lawyers.gate_problems",
            "legal_services.lawyer_qualified", "legal_services.is_open", "staff.linked_member",
            "customer_cases.CustomerCases.cancel_locked",
        ],
        "takes a row or state that a checked function already returned to its caller",
    ),
    "users.ensure_user": "middleware: creates or loads the row of the update's own sender",
}  # fmt: skip

# Functions that take a caller-shaped argument and still are not walked, with the reason.
EXEMPT_WITH_CALLER: dict[str, str] = {
    "staff.active": "how a person's role is found: returns only the caller's own staff row",
    "staff.accept_invite": "the invite token is the credential (stored hashed, single use)",
    "catalog.start_delivery": "free files are public: any person may receive any active file",
    "intake.Intake.start": "starts the caller's own form; any person may start one",
    "support.Support.start_new": "starts or reuses the caller's own new-ticket draft",
    "inputs.Inputs.start": "plumbing: called only by services after their own check",
    "inputs.data_context": "pure: builds an encryption context string",
    "intake.draft_context": "pure: builds an encryption context string",
    "users.record_start": "middleware: acts on the sender's own user row",
    "users.set_blocked": "middleware: acts on the sender's own user row",
}
CALLER_PARAMS = {"member", "viewer", "owner", "staff", "reader", "user_id", "user"}


def public_functions() -> dict[str, Callable[..., Any]]:
    found: dict[str, Callable[..., Any]] = {}
    for info in pkgutil.iter_modules(app.services.__path__):
        module = importlib.import_module(f"app.services.{info.name}")
        for name, value in vars(module).items():
            if name.startswith("_") or getattr(value, "__module__", None) != module.__name__:
                continue
            if inspect.isfunction(value):
                found[f"{info.name}.{name}"] = value
            elif inspect.isclass(value):
                for attr, member in vars(value).items():
                    member = getattr(member, "__func__", member)
                    if not attr.startswith("_") and inspect.isfunction(member):
                        found[f"{info.name}.{value.__name__}.{attr}"] = member
    return found


def test_every_public_function_is_classified() -> None:
    found = public_functions()
    tables = [set(STAFF), set(PERSON), set(OWN), set(EXEMPT), set(EXEMPT_WITH_CALLER)]
    placed = set().union(*tables)
    assert sum(len(t) for t in tables) == len(placed), "a function is in two tables"
    assert set(found) - placed == set(), "new public function: walk it or give the reason"
    assert placed - set(found) == set(), "a table names a function that no longer exists"
    for name in EXEMPT:
        params = set(inspect.signature(found[name]).parameters)
        assert not params & CALLER_PARAMS, f"{name} takes a caller: walk it"
    for name in EXEMPT_WITH_CALLER:
        assert set(inspect.signature(found[name]).parameters) & CALLER_PARAMS, name


@pytest_asyncio.fixture
async def world(
    tg: FakeTelegram,
    session: AsyncSession,
    sessionmaker: async_sessionmaker[AsyncSession],
    cipher: Cipher,
    services: AppServices,
    make_service: MakeService,
) -> Callable[[str], Awaitable[World]]:
    async def build(state: str) -> World:
        service = await make_service()
        members = {
            "owner": await get_staff(session, OWNER_TG, "OWNER"),
            "lawyer": await get_staff(session, LAWYER_TG, "ADMIN"),
        }
        for name, (telegram_id, role) in OTHER_STAFF.items():
            if name == "former_owner":  # only one active OWNER is possible (database)
                user = await users_repo.touch(session, telegram_id)
                members[name] = StaffMember(user_id=user.id, role=role, is_active=False)
                session.add(members[name])
                await session.flush()
            else:
                members[name] = await get_staff(session, telegram_id, role)
        users = {name: member.user_id for name, member in members.items()}
        users["customer"] = (await users_repo.touch(session, CUSTOMER)).id
        users["stranger"] = (await users_repo.touch(session, OTHER_CUSTOMER)).id
        await session.commit()
        w = World(session, services, tg, sessionmaker, cipher, service, members, users)
        await _base(w)
        await STATES[state](w)
        return w

    return build


def _order(allowed: frozenset[str], everyone: tuple[str, ...]) -> list[tuple[str, bool]]:
    """Refused callers first (their calls must change nothing), then the allowed ones."""
    return [(c, False) for c in everyone if c not in allowed] + [
        (c, True) for c in everyone if c in allowed
    ]


@pytest.mark.parametrize("name", sorted(STAFF))
async def test_staff_functions_refuse_every_other_role(
    name: str, world: Callable[[str], Awaitable[World]]
) -> None:
    spec = STAFF[name]
    w = await world(spec.state)
    for caller, allowed in _order(spec.allowed, STAFF_CALLERS):
        result = await spec.call(w, caller)
        if allowed:
            assert not spec.refused(result), f"{name} refused {caller}, who is allowed"
        else:
            assert spec.refused(result), f"{name} let {caller} through: {result!r}"


@pytest.mark.parametrize("name", sorted(PERSON))
async def test_person_functions_refuse_everyone_but_the_owner_of_the_record(
    name: str, world: Callable[[str], Awaitable[World]]
) -> None:
    spec = PERSON[name]
    w = await world(spec.state)
    for caller, allowed in _order(spec.allowed, PERSONS):
        result = await spec.call(w, caller)
        if allowed:
            assert not spec.refused(result), f"{name} refused {caller}, who is allowed"
        else:
            assert spec.refused(result), f"{name} let {caller} through: {result!r}"


@pytest.mark.parametrize("name", sorted(OWN))
async def test_own_state_functions_show_nothing_of_the_customer(
    name: str, world: Callable[[str], Awaitable[World]]
) -> None:
    spec = OWN[name]
    w = await world(spec.state)
    for caller in PERSONS[1:]:
        result = await spec.call(w, caller)
        assert not spec.reveals(w, result), f"{name} gave {caller} the customer's: {result!r}"
    # The control: the same call by the customer does reach the customer's state.
    assert spec.reveals(w, await spec.call(w, "customer")), f"{name}: the control failed"
