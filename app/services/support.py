"""Support tickets (docs/ux/flows.md, برش ۴, ش۱-ش۱۴ and ت۱-ت۱۲).

A person writes to support about the bot, one of their requests, privacy, or something else.
Support is not legal advice, and no response time is promised.

Who sees what is decided here, on every read and write:
- the customer sees only their own tickets; another id gets the same answer as a missing one;
- OWNER and OPERATOR see every ticket; a lawyer (ADMIN) sees only tickets referred to them;
  CONTENT_EDITOR sees none.

A draft ticket holds the category and the files of the first message; the text being typed
lives in the person's pending input. Message text is encrypted. Files stay `pending` until
their message is sent.
"""

import logging
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.logging import log_event
from app.models import Attachment, ServiceRequest, StaffMember, SupportMessage, SupportTicket
from app.repositories import cases as cases_repo
from app.repositories import privacy as privacy_repo
from app.repositories import requests as requests_repo
from app.repositories import staff as staff_repo
from app.repositories import support as repo
from app.services import notifications
from app.services import staff as staff_service
from app.services.documents import DocumentStore, check
from app.services.inputs import TICKET, TICKET_ANSWER, TICKET_REPLY, Inputs, InputState
from app.services.intake import TRACKING_ALPHABET

logger = logging.getLogger(__name__)

CATEGORIES = ("request", "bot", "privacy", "other")
MIN_CUSTOMER_TEXT = 10
MIN_STAFF_TEXT = 2
MAX_TEXT = 2000
MAX_FILES = 3
MAX_OPEN = 3
MAX_MESSAGES = 30
SHOWN_MESSAGES = 10
SHOWN_TICKETS = 10
STAFF_QUEUES = ("open", "answered", "mine", "closed")
SEES_ALL = ("OWNER", "OPERATOR")
CAN_REFER = ("OWNER", "OPERATOR")


def body_context(ticket_id: int) -> str:
    return f"support_messages.body:{ticket_id}"


def new_ticket_code() -> str:
    return "S-" + "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(6))


# Outcomes
@dataclass(frozen=True)
class NotFound:
    pass


@dataclass(frozen=True)
class Closed:
    """The ticket was closed meanwhile."""

    ticket_id: int


@dataclass(frozen=True)
class TooMany:
    pass


@dataclass(frozen=True)
class Full:
    pass


@dataclass(frozen=True)
class Stale:
    pass


@dataclass(frozen=True)
class Impossible:
    """A referral with no request, or whose lawyer is not active."""


# Views
@dataclass(frozen=True)
class MessageView:
    from_staff: bool
    role: str  # the staff member's role, for staff messages
    created_at: datetime
    text: str


@dataclass(frozen=True)
class TicketView:
    ticket: SupportTicket
    request_code: str | None
    messages: Sequence[MessageView]
    files: Sequence[Attachment]
    assignee: StaffMember | None
    can_refer: bool = False
    undelivered: int = 0  # staff view only: notices that did not reach the customer


@dataclass(frozen=True)
class Draft:
    """A message being written: a new ticket (ش۴) or a reply in one (ش۱۰)."""

    input_id: int
    kind: str
    ticket_id: int
    category: str
    request_code: str | None
    text: str
    files: int


@dataclass(frozen=True)
class DraftRejected:
    reason: str  # too_short, too_long, too_big, bad_type, limit, duplicate
    draft: Draft


@dataclass(frozen=True)
class Sent:
    ticket: SupportTicket


@dataclass(frozen=True)
class StaffOverview:
    open: int
    answered: int
    mine: int


class Support:
    def __init__(self, cipher: Cipher, documents: DocumentStore, inputs: Inputs) -> None:
        self._cipher = cipher
        self._documents = documents
        self._inputs = inputs

    # Reading helpers
    def _text(self, message: SupportMessage) -> str:
        return self._cipher.erasable_text(message.body_enc, body_context(message.ticket_id))

    async def _view(
        self, session: AsyncSession, ticket: SupportTicket, *, member: StaffMember | None = None
    ) -> TicketView:
        request = (
            None if ticket.request_id is None else await cases_repo.get(session, ticket.request_id)
        )
        shown = []
        for message in await repo.messages(session, ticket.id, SHOWN_MESSAGES):
            sender = (
                None
                if message.sender_staff_id is None
                else await staff_repo.get(session, message.sender_staff_id)
            )
            shown.append(
                MessageView(
                    from_staff=message.sender_type == "staff",
                    role="" if sender is None else sender.role,
                    created_at=message.created_at,
                    text=self._text(message),
                )
            )
        assignee = (
            None
            if ticket.assigned_staff_id is None
            else await staff_repo.get(session, ticket.assigned_staff_id)
        )
        can_refer = (
            member is not None
            and member.role in CAN_REFER
            and ticket.status != "closed"
            and await self._referral_target(session, ticket) is not None
        )
        return TicketView(
            ticket=ticket,
            request_code=None if request is None else request.tracking_code,
            messages=shown,
            files=await repo.files(session, ticket.id),
            assignee=assignee,
            can_refer=can_refer,
            undelivered=0 if member is None else await repo.undelivered(session, ticket),
        )

    # Customer: reading
    async def own_tickets(self, session: AsyncSession, user_id: int) -> Sequence[SupportTicket]:
        found = await repo.of_user(session, user_id, SHOWN_TICKETS)
        await session.commit()
        return found

    async def _own(
        self, session: AsyncSession, user_id: int, ticket_id: int, *, lock: bool = False
    ) -> SupportTicket | None:
        ticket = await repo.get(session, ticket_id, lock=lock)
        if ticket is None or ticket.user_id != user_id or ticket.status == "draft":
            log_event(logger, "ticket.not_found_for_user", user_id=user_id, ticket_id=ticket_id)
            return None
        return ticket

    async def own_ticket(
        self, session: AsyncSession, user_id: int, ticket_id: int
    ) -> TicketView | NotFound:
        ticket = await self._own(session, user_id, ticket_id)
        if ticket is None:
            await session.commit()
            return NotFound()
        view = await self._view(session, ticket)
        await session.commit()
        return view

    async def own_requests(self, session: AsyncSession, user_id: int) -> list[ServiceRequest]:
        found = list(await requests_repo.list_owned(session, user_id))[:SHOWN_TICKETS]
        await session.commit()
        return found

    # Customer: a new ticket
    async def start_new(self, session: AsyncSession, user_id: int) -> InputState | TooMany:
        """«پیام تازه به پشتیبانی» (ش۲): the category step."""
        if await repo.open_count(session, user_id) >= MAX_OPEN:
            await session.commit()
            return TooMany()
        state = await self._inputs.start(session, user_id, TICKET, None)
        state = await self._inputs.save(session, state, step=1, focused=False)
        await session.commit()
        return state

    async def _ticket_input(
        self, session: AsyncSession, user_id: int, input_id: int | None, kinds: tuple[str, ...]
    ) -> InputState | None:
        if input_id is None:
            state = await self._inputs.focused(session, user_id)
        else:
            state = await self._inputs.owned(session, user_id, input_id, lock=True)
        if state is None or state.kind not in kinds:
            return None
        return state

    async def choose_category(
        self,
        session: AsyncSession,
        user_id: int,
        input_id: int,
        category: str,
        request_id: int | None = None,
    ) -> Draft | TooMany | NotFound:
        """A category (and for «request», which request): the draft ticket gets it and the
        message step opens (ش۴)."""
        state = await self._ticket_input(session, user_id, input_id, (TICKET,))
        if (
            state is None
            or category not in CATEGORIES
            or (category == "request") != (request_id is not None)
        ):
            await session.commit()
            return NotFound()
        if request_id is not None:
            owned = await requests_repo.get_owned(session, user_id, request_id)
            if owned is None:
                await session.commit()
                log_event(logger, "request.access_denied", user_id=user_id, request_id=request_id)
                return NotFound()
        if await repo.open_count(session, user_id) >= MAX_OPEN:
            await session.commit()
            return TooMany()
        draft = await repo.draft_of(session, user_id, lock=True)
        code = draft.ticket_code if draft is not None else await self._free_code(session)
        draft = await repo.upsert_draft(session, user_id, code, category, request_id)
        state = await self._inputs.save(session, state, step=2, focused=True)
        view = await self._draft_view(session, state, draft)
        await session.commit()
        return view

    async def _free_code(self, session: AsyncSession) -> str:
        while True:
            code = new_ticket_code()
            if not await repo.code_exists(session, code):
                return code

    async def _draft_view(
        self, session: AsyncSession, state: InputState, ticket: SupportTicket
    ) -> Draft:
        request = (
            None if ticket.request_id is None else await cases_repo.get(session, ticket.request_id)
        )
        return Draft(
            input_id=state.id,
            kind=state.kind,
            ticket_id=ticket.id,
            category=ticket.category,
            request_code=None if request is None else request.tracking_code,
            text=state.data.get("text", ""),
            files=await repo.unsent_files(session, ticket.id),
        )

    async def _draft_target(
        self, session: AsyncSession, state: InputState, *, lock: bool
    ) -> SupportTicket | Closed | None:
        """The ticket a message draft belongs to: the person's draft ticket, or for a reply
        the open ticket it answers."""
        if state.kind == TICKET:
            if state.step < 2:
                return None
            return await repo.draft_of(session, state.user_id, lock=lock)
        ticket = await self._own(session, state.user_id, state.target_id or 0, lock=lock)
        if ticket is None:
            return None
        if ticket.status == "closed":
            return Closed(ticket.id)
        return ticket

    async def current_draft(
        self, session: AsyncSession, user_id: int, input_id: int | None = None
    ) -> Draft | Closed | NotFound:
        state = await self._ticket_input(session, user_id, input_id, (TICKET, TICKET_REPLY))
        ticket = None if state is None else await self._draft_target(session, state, lock=False)
        if state is None or ticket is None:
            await session.commit()
            return NotFound()
        if isinstance(ticket, Closed):
            await session.commit()
            return ticket
        view = await self._draft_view(session, state, ticket)
        await session.commit()
        return view

    async def back_to_category(
        self, session: AsyncSession, user_id: int, input_id: int
    ) -> InputState | None:
        state = await self._ticket_input(session, user_id, input_id, (TICKET,))
        if state is None:
            await session.commit()
            return None
        state = await self._inputs.save(session, state, step=1, focused=False)
        await session.commit()
        return state

    async def draft_text(
        self, session: AsyncSession, user_id: int, text: str
    ) -> Draft | DraftRejected | Closed | NotFound:
        """Text typed while a message draft is focused replaces the earlier text."""
        state = await self._ticket_input(session, user_id, None, (TICKET, TICKET_REPLY))
        ticket = None if state is None else await self._draft_target(session, state, lock=True)
        if state is None or ticket is None:
            await session.commit()
            return NotFound()
        if isinstance(ticket, Closed):
            await session.commit()
            return ticket
        text = text.strip()
        if not MIN_CUSTOMER_TEXT <= len(text) <= MAX_TEXT:
            view = await self._draft_view(session, state, ticket)
            await session.commit()
            reason = "too_short" if len(text) < MIN_CUSTOMER_TEXT else "too_long"
            return DraftRejected(reason, view)
        state = await self._inputs.save(session, state, data={"text": text})
        view = await self._draft_view(session, state, ticket)
        await session.commit()
        log_event(logger, "ticket.text_saved", ticket_id=ticket.id)
        return view

    async def room_for_file(
        self, session: AsyncSession, user_id: int, file_unique_id: str
    ) -> Draft | DraftRejected | Closed | NotFound:
        """Cheap check before downloading a file for the focused message draft."""
        found = await self.current_draft(session, user_id)
        if not isinstance(found, Draft):
            return found
        duplicate = await repo.has_file(session, found.ticket_id, file_unique_id)
        await session.commit()
        if found.files >= MAX_FILES:
            return DraftRejected("limit", found)
        if duplicate:
            return DraftRejected("duplicate", found)
        return found

    async def draft_file(
        self,
        session: AsyncSession,
        user_id: int,
        input_id: int,
        *,
        data: bytes,
        claimed_type: str | None,
        original_name: str | None,
        file_unique_id: str,
    ) -> Draft | DraftRejected | Closed | NotFound:
        content_type, reason = check(data, claimed_type)
        attachment = None
        if not reason:
            attachment = await self._documents.write(
                data,
                content_type,
                owner_user_id=user_id,
                original_name=original_name,
                file_unique_id=file_unique_id,
            )
        try:
            result: Draft | DraftRejected | Closed | NotFound
            state = await self._ticket_input(session, user_id, input_id, (TICKET, TICKET_REPLY))
            ticket = None if state is None else await self._draft_target(session, state, lock=True)
            if state is None or ticket is None:
                result = NotFound()
            elif isinstance(ticket, Closed):
                result = ticket
            else:
                view = await self._draft_view(session, state, ticket)
                if attachment is None:
                    result = DraftRejected(reason, view)
                elif view.files >= MAX_FILES:
                    result = DraftRejected("limit", view)
                else:
                    attachment.ticket_id = ticket.id
                    if await repo.add_file(session, attachment):
                        log_event(
                            logger,
                            "ticket.file_accepted",
                            ticket_id=ticket.id,
                            attachment_id=attachment.id,
                        )
                        attachment = None
                        result = await self._draft_view(session, state, ticket)
                    else:
                        result = DraftRejected("duplicate", view)
            await session.commit()
        except BaseException:
            await session.rollback()
            if attachment is not None:
                await self._documents.delete(attachment.storage_key)
            raise
        if attachment is not None:
            await self._documents.delete(attachment.storage_key)
        if reason:
            log_event(logger, "attachment.rejected", reason=reason)
        return result

    async def review(
        self, session: AsyncSession, user_id: int, input_id: int
    ) -> Draft | Closed | NotFound:
        """«ادامه» (ش۷): the review step of a new ticket."""
        state = await self._ticket_input(session, user_id, input_id, (TICKET,))
        if state is None or state.step < 2:
            await session.commit()
            return NotFound()
        state = await self._inputs.save(session, state, step=3, focused=False)
        await session.commit()
        return await self.current_draft(session, user_id, input_id)

    async def back_to_message(
        self, session: AsyncSession, user_id: int, input_id: int
    ) -> Draft | Closed | NotFound:
        """From the review (ش۷) back to the message step (ش۴)."""
        state = await self._ticket_input(session, user_id, input_id, (TICKET,))
        if state is None or state.step < 2:
            await session.commit()
            return NotFound()
        await self._inputs.save(session, state, step=2, focused=True)
        await session.commit()
        return await self.current_draft(session, user_id, input_id)

    async def send(
        self, session: AsyncSession, user_id: int, input_id: int, now: datetime
    ) -> Sent | Draft | TooMany | Full | Closed | NotFound:
        """Send the message draft: a new ticket (draft → open) or a message in an open
        ticket (→ open). Returns the draft unchanged when it has no text."""
        state = await self._ticket_input(session, user_id, input_id, (TICKET, TICKET_REPLY))
        ticket = None if state is None else await self._draft_target(session, state, lock=True)
        if state is None or ticket is None:
            await session.commit()
            return NotFound()
        if isinstance(ticket, Closed):
            await session.commit()
            return ticket
        text = state.data.get("text", "")
        if len(text) < MIN_CUSTOMER_TEXT:
            view = await self._draft_view(session, state, ticket)
            await session.commit()
            return view
        new = ticket.status == "draft"
        if new and await repo.open_count(session, user_id) >= MAX_OPEN:
            await session.commit()
            return TooMany()
        if await repo.message_count(session, ticket.id) >= MAX_MESSAGES:
            await session.commit()
            return Full()
        message = await repo.add_message(
            session,
            SupportMessage(
                ticket_id=ticket.id,
                sender_type="customer",
                body_enc=self._cipher.encrypt_text(text, body_context(ticket.id)),
                idempotency_key=f"input:{state.id}",
            ),
        )
        if message is None:  # this draft was already sent
            await session.commit()
            return NotFound()
        await repo.attach_unsent_files(session, ticket.id, message.id)
        await repo.update_ticket(session, ticket.id, status="open")
        await self._inputs.remove(session, state)
        template = "ticket_new" if new else "ticket_customer_replied"
        for recipient in await self._staff_recipients(session, ticket):
            await notifications.enqueue(
                session, recipient, template, {"ticket_id": ticket.id}, f"tmsg:{message.id}"
            )
        await session.commit()
        await session.refresh(ticket)
        log_event(
            logger,
            "ticket.opened" if new else "ticket.customer_replied",
            ticket_id=ticket.id,
            message_id=message.id,
        )
        return Sent(ticket)

    async def start_reply(
        self, session: AsyncSession, user_id: int, ticket_id: int
    ) -> Draft | Full | Closed | NotFound:
        """«فرستادن پیام در این تیکت» (ش۱۰)."""
        ticket = await self._own(session, user_id, ticket_id)
        if ticket is None:
            await session.commit()
            return NotFound()
        if ticket.status == "closed":
            await session.commit()
            return Closed(ticket.id)
        if await repo.message_count(session, ticket.id) >= MAX_MESSAGES:
            await session.commit()
            return Full()
        state = await self._inputs.start(session, user_id, TICKET_REPLY, ticket.id)
        view = await self._draft_view(session, state, ticket)
        await session.commit()
        return view

    async def close_own(
        self, session: AsyncSession, user_id: int, ticket_id: int, now: datetime
    ) -> Sent | NotFound:
        ticket = await self._own(session, user_id, ticket_id, lock=True)
        if ticket is None:
            await session.commit()
            return NotFound()
        if ticket.status != "closed":
            await repo.update_ticket(session, ticket.id, status="closed", closed_at=now)
            log_event(logger, "ticket.closed", ticket_id=ticket.id, by="customer")
        await session.commit()
        await session.refresh(ticket)
        return Sent(ticket)

    # Staff
    async def _staff_recipients(self, session: AsyncSession, ticket: SupportTicket) -> list[int]:
        """Who hears about a new ticket or a new customer message: the assignee while
        active, else every active OPERATOR, else the OWNER."""
        if ticket.assigned_staff_id is not None:
            assignee = await staff_repo.get(session, ticket.assigned_staff_id)
            if assignee is not None and await self.can_see(session, assignee, ticket):
                return [assignee.user_id]
        operators = await repo.active_with_role(session, "OPERATOR")
        if operators:
            return [operator.user_id for operator in operators]
        owner = await staff_repo.active_owner(session)
        return [] if owner is None else [owner.user_id]

    @staticmethod
    def sees_tickets(member: StaffMember) -> bool:
        return member.is_active and member.role in (*SEES_ALL, "ADMIN")

    @staticmethod
    async def can_see(session: AsyncSession, member: StaffMember, ticket: SupportTicket) -> bool:
        """OWNER and OPERATOR see every ticket. A lawyer sees one referred to them, and only
        while its request's service is still theirs: a referral does not outlive the access
        that justified it (security review, slice 6, F1)."""
        if ticket.status == "draft" or not member.is_active:
            return False
        if member.role in SEES_ALL:
            return True
        if member.role != "ADMIN" or ticket.assigned_staff_id != member.id:
            return False
        if ticket.request_id is None:
            return False
        request = await cases_repo.get(session, ticket.request_id)
        return request is not None and await staff_service.can_see(session, member, request)

    async def _lawyer_services(self, session: AsyncSession, member: StaffMember) -> set[int] | None:
        """None for roles that see every ticket; else the services whose tickets they see."""
        if member.role in SEES_ALL:
            return None
        return await staff_service.case_scope(session, member) or set()

    async def _visible(
        self, session: AsyncSession, member: StaffMember, ticket_id: int, *, lock: bool = False
    ) -> SupportTicket | None:
        if lock:  # the member row first, like every case change (verifier F12)
            current = await staff_repo.get(session, member.id, lock=True)
            if current is None or not current.is_active:
                return None
        ticket = await repo.get(session, ticket_id, lock=lock)
        if ticket is None or not await self.can_see(session, member, ticket):
            log_event(logger, "ticket.access_denied", staff_id=member.id, ticket_id=ticket_id)
            return None
        return ticket

    async def overview(self, session: AsyncSession, member: StaffMember) -> StaffOverview:
        if not self.sees_tickets(member):
            await session.commit()
            return StaffOverview(open=0, answered=0, mine=0)
        only = member.role not in SEES_ALL
        services = await self._lawyer_services(session, member)

        async def count(statuses: Sequence[str], mine: bool) -> int:
            return await repo.staff_count(
                session,
                statuses=statuses,
                assigned_to=member.id,
                only_assigned=only or mine,
                services=services,
            )

        result = StaffOverview(
            open=await count(("open",), False),
            answered=await count(("answered",), False),
            mine=await count(repo.OPEN_STATUSES, True),
        )
        await session.commit()
        return result

    async def queue(
        self, session: AsyncSession, member: StaffMember, name: str
    ) -> Sequence[SupportTicket]:
        if not self.sees_tickets(member) or name not in STAFF_QUEUES:
            await session.commit()
            return []
        statuses = {
            "open": ("open",),
            "answered": ("answered",),
            "mine": repo.OPEN_STATUSES,
            "closed": ("closed",),
        }[name]
        found = await repo.staff_list(
            session,
            statuses=statuses,
            assigned_to=member.id,
            only_assigned=member.role not in SEES_ALL or name == "mine",
            newest_first=name == "closed",
            services=await self._lawyer_services(session, member),
        )
        await session.commit()
        return found

    async def staff_view(
        self, session: AsyncSession, member: StaffMember, ticket_id: int
    ) -> TicketView | None:
        ticket = await self._visible(session, member, ticket_id)
        await privacy_repo.add_access(
            session,
            actor="staff",
            staff_id=member.id,
            target_type="ticket",
            target_id=ticket_id,
            result="denied" if ticket is None else "shown",
        )
        if ticket is None:
            await session.commit()
            return None
        view = await self._view(session, ticket, member=member)
        await session.commit()
        log_event(logger, "ticket.viewed", staff_id=member.id, ticket_id=ticket.id)
        return view

    async def find(self, session: AsyncSession, member: StaffMember, code: str) -> int | None:
        ticket = await repo.by_code(session, code.strip().upper())
        await session.commit()
        if ticket is None or not await self.can_see(session, member, ticket):
            log_event(logger, "ticket.search_not_found", staff_id=member.id)
            return None
        return ticket.id

    async def file(
        self, session: AsyncSession, member: StaffMember, attachment_id: int
    ) -> tuple[Attachment, SupportTicket, int] | None:
        """A ticket file the member may see. A refusal is logged as `denied`."""
        attachment = await cases_repo.attachment(session, attachment_id)
        ticket = (
            None
            if attachment is None or attachment.ticket_id is None
            else await repo.get(session, attachment.ticket_id)
        )
        if (
            attachment is None
            or ticket is None
            or attachment.status != "accepted"
            or not await self.can_see(session, member, ticket)
        ):
            if attachment is not None:
                await cases_repo.log_document_access(session, attachment.id, member.id, "denied")
            await session.commit()
            log_event(
                logger, "document.access_denied", staff_id=member.id, attachment_id=attachment_id
            )
            return None
        files = await repo.files(session, ticket.id)
        number = next((i for i, f in enumerate(files, start=1) if f.id == attachment.id), 0)
        await session.commit()
        return attachment, ticket, number

    async def start_answer(
        self, session: AsyncSession, member: StaffMember, ticket_id: int
    ) -> InputState | Closed | NotFound:
        ticket = await self._visible(session, member, ticket_id)
        if ticket is None:
            await session.commit()
            return NotFound()
        if ticket.status == "closed":
            await session.commit()
            return Closed(ticket.id)
        state = await self._inputs.start(session, member.user_id, TICKET_ANSWER, ticket.id)
        state = await self._inputs.save(session, state, step=1, data={}, focused=True)
        await session.commit()
        return state

    async def answer(
        self, session: AsyncSession, member: StaffMember, input_id: int
    ) -> Sent | Closed | NotFound | Stale:
        """Send the staff reply drafted in this input: → answered; the customer gets it as a
        notice. An unassigned ticket is assigned to whoever answers. The input is locked and
        removed in the same transaction and the message carries input:{id} as a unique key,
        so a double tap or a redelivered update sends once (verifier slice 4, F-1)."""
        state = await self._inputs.owned(session, member.user_id, input_id, lock=True)
        if state is None or state.kind != TICKET_ANSWER or state.target_id is None:
            await session.commit()
            return Stale()
        text = str(state.data.get("text", "")).strip()
        if state.step != 2 or not MIN_STAFF_TEXT <= len(text) <= MAX_TEXT:
            await session.commit()
            return Stale()
        ticket = await self._visible(session, member, state.target_id, lock=True)
        if ticket is None:
            await self._inputs.remove(session, state)
            await session.commit()
            return NotFound()
        if ticket.status == "closed":
            await session.commit()
            return Closed(ticket.id)
        message = await repo.add_message(
            session,
            SupportMessage(
                ticket_id=ticket.id,
                sender_type="staff",
                sender_staff_id=member.id,
                body_enc=self._cipher.encrypt_text(text, body_context(ticket.id)),
                idempotency_key=f"input:{state.id}",
            ),
        )
        await self._inputs.remove(session, state)
        if message is None:
            await session.commit()
            return Stale()
        changes: dict[str, object] = {"status": "answered"}
        if not await self._has_active_assignee(session, ticket):
            changes["assigned_staff_id"] = member.id
        await repo.update_ticket(session, ticket.id, **changes)
        await notifications.enqueue(
            session,
            ticket.user_id,
            "support_reply",
            {"message_id": message.id},
            f"tmsg:{message.id}",
        )
        await session.commit()
        await session.refresh(ticket)
        log_event(logger, "ticket.answered", staff_id=member.id, ticket_id=ticket.id)
        return Sent(ticket)

    async def _has_active_assignee(self, session: AsyncSession, ticket: SupportTicket) -> bool:
        """A ticket whose assignee was deactivated can be taken again (verifier slice 4,
        F-10)."""
        if ticket.assigned_staff_id is None:
            return False
        assignee = await staff_repo.get(session, ticket.assigned_staff_id)
        return assignee is not None and assignee.is_active

    async def take(
        self, session: AsyncSession, member: StaffMember, ticket_id: int
    ) -> Sent | NotFound | Stale:
        ticket = await self._visible(session, member, ticket_id, lock=True)
        if ticket is None:
            await session.commit()
            return NotFound()
        if ticket.status == "closed" or await self._has_active_assignee(session, ticket):
            await session.commit()
            return Stale()
        await repo.update_ticket(session, ticket.id, assigned_staff_id=member.id)
        # Ticket history for the OWNER (verifier F-6 of slice 4); ids only.
        await staff_repo.audit(
            session,
            "ticket.taken",
            "ticket",
            ticket.id,
            actor_staff_id=member.id,
            details={"previous": ticket.assigned_staff_id or 0},
        )
        await session.commit()
        await session.refresh(ticket)
        log_event(logger, "ticket.taken", staff_id=member.id, ticket_id=ticket.id)
        return Sent(ticket)

    async def _referral_target(
        self, session: AsyncSession, ticket: SupportTicket
    ) -> StaffMember | None:
        """The active lawyer of the ticket's request, if any."""
        if ticket.request_id is None:
            return None
        request = await cases_repo.get(session, ticket.request_id)
        if request is None:
            return None
        service = await cases_repo.service_of(session, request)
        if service.provider_id is None:
            return None
        provider = await staff_repo.provider(session, service.provider_id)
        if provider is None or provider.staff_member_id is None:
            return None
        lawyer = await staff_repo.get(session, provider.staff_member_id)
        if lawyer is None or not lawyer.is_active or lawyer.id == ticket.assigned_staff_id:
            return None
        return lawyer

    async def refer(
        self, session: AsyncSession, member: StaffMember, ticket_id: int
    ) -> Sent | Impossible | NotFound:
        if member.role not in CAN_REFER:
            await session.commit()
            log_event(logger, "ticket.refer_denied", staff_id=member.id, ticket_id=ticket_id)
            return NotFound()
        ticket = await self._visible(session, member, ticket_id, lock=True)
        if ticket is None:
            await session.commit()
            return NotFound()
        lawyer = None if ticket.status == "closed" else await self._referral_target(session, ticket)
        if lawyer is None:
            await session.commit()
            return Impossible()
        await repo.update_ticket(session, ticket.id, assigned_staff_id=lawyer.id)
        await staff_repo.audit(
            session,
            "ticket.referred",
            "ticket",
            ticket.id,
            actor_staff_id=member.id,
            details={"to": lawyer.id},
        )
        await notifications.enqueue(
            session,
            lawyer.user_id,
            "ticket_referred",
            {"ticket_id": ticket.id},
            f"refer:{ticket.id}:v{ticket.version}",
        )
        await session.commit()
        await session.refresh(ticket)
        log_event(
            logger, "ticket.referred", staff_id=member.id, ticket_id=ticket.id, to_staff=lawyer.id
        )
        return Sent(ticket)

    async def close(
        self, session: AsyncSession, member: StaffMember, ticket_id: int, now: datetime
    ) -> Sent | NotFound | Stale:
        ticket = await self._visible(session, member, ticket_id, lock=True)
        if ticket is None:
            await session.commit()
            return NotFound()
        if ticket.status == "closed":
            await session.commit()
            return Stale()
        await repo.update_ticket(session, ticket.id, status="closed", closed_at=now)
        await staff_repo.audit(
            session, "ticket.closed", "ticket", ticket.id, actor_staff_id=member.id
        )
        await notifications.enqueue(
            session,
            ticket.user_id,
            "support_closed",
            {"ticket_id": ticket.id},
            f"tclose:{ticket.id}",
        )
        await session.commit()
        await session.refresh(ticket)
        log_event(logger, "ticket.closed", ticket_id=ticket.id, by="staff", staff_id=member.id)
        return Sent(ticket)

    async def log_view(
        self, session: AsyncSession, member: StaffMember, attachment_id: int, result: str
    ) -> None:
        """Record how sending a file that file() allowed went. A member who may not see the
        ticket (no longer, or never) is recorded as denied, whatever the caller reports."""
        attachment = await cases_repo.attachment(session, attachment_id)
        ticket = (
            None
            if attachment is None or attachment.ticket_id is None
            else await repo.get(session, attachment.ticket_id)
        )
        if ticket is None or not await self.can_see(session, member, ticket):
            result = "denied"
        await cases_repo.log_document_access(session, attachment_id, member.id, result)
        await session.commit()
        log_event(
            logger,
            "document.viewed" if result == "sent" else "document.view_failed",
            staff_id=member.id,
            attachment_id=attachment_id,
        )


async def recipient_sees(session: AsyncSession, user_id: int, ticket_id: int) -> bool:
    """Whether a staff notice about this ticket may still go to this person (used by the
    worker to retarget notices to someone who left)."""
    member = await staff_service.active(session, user_id)
    ticket = await repo.get(session, ticket_id)
    return (
        member is not None and ticket is not None and await Support.can_see(session, member, ticket)
    )
