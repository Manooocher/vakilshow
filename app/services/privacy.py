"""Slice 5: the person's deletion, automatic retention, the access log and the data of the
offline copy of open cases (docs/ux/flows.md, برش ۵; AC-21, AC-28)."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.crypto import Cipher
from app.logging import log_event
from app.models import RetentionRun, ServiceRequest, StaffMember, User
from app.repositories import privacy as repo
from app.repositories import staff as staff_repo
from app.services import staff as staff_service
from app.services.cases import phone_context
from app.services.customer_cases import CustomerCases
from app.services.documents import DocumentStore
from app.storage import FileStorage

logger = logging.getLogger(__name__)

# Files on disk without a row, and prepared files never sent, are removed after this long:
# a technical margin for a write in progress, not a retention period.
ORPHAN_AGE = timedelta(days=1)
RUN_INTERVAL = timedelta(days=1)
ACCESS_LIMIT = 20


@dataclass(frozen=True)
class RetentionPolicy:
    """Days from the environment (OD_D13). None: not decided, nothing is erased."""

    draft_days: int | None = None
    finished_days: int | None = None
    ticket_days: int | None = None


# The person's deletion: what the screens need


@dataclass(frozen=True)
class StaffRefused:
    pass


@dataclass(frozen=True)
class Blocked:
    codes: list[str]


@dataclass(frozen=True)
class Confirm:
    user_id: int
    pending: int


@dataclass(frozen=True)
class Changed:
    confirm: Confirm


@dataclass(frozen=True)
class Nothing:
    pass


@dataclass(frozen=True)
class Erased:
    cancelled: int


@dataclass
class SweepCounts:
    drafts: int = 0
    requests: int = 0
    tickets: int = 0
    inputs: int = 0
    files: int = 0
    keys: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PanelView:
    policy: RetentionPolicy
    last_run: RetentionRun | None
    totals: dict[str, int]
    people: int
    offline_configured: bool
    offline_last: tuple[datetime, int] | None


@dataclass(frozen=True)
class OfflineRow:
    code: str
    service: str
    status: str
    submitted_at: datetime
    updated_at: datetime
    lawyer: str | None
    phone: str | None


class Privacy:
    def __init__(
        self,
        cipher: Cipher,
        documents: DocumentStore,
        storage: FileStorage,
        customer_cases: CustomerCases,
        policy: RetentionPolicy,
        *,
        offline_password: str | None = None,
    ) -> None:
        self._cipher = cipher
        self._documents = documents
        self._storage = storage
        self._customer_cases = customer_cases
        self.policy = policy
        self.offline_password = offline_password

    async def _remove_files(self, keys: Sequence[str]) -> None:
        """After commit: a crash in between leaves files the orphan sweep removes."""
        for key in keys:
            await self._documents.delete(key)

    # The person's deletion

    async def _staff(self, session: AsyncSession, user: User) -> bool:
        return await staff_repo.active_for_user(session, user.id) is not None

    async def deletion(self, session: AsyncSession, user: User) -> StaffRefused | Blocked | Confirm:
        """What pressing «حذف اطلاعات من» shows."""
        result = await self._check(session, user, lock=False)
        await session.commit()
        return result

    async def _check(
        self, session: AsyncSession, user: User, *, lock: bool
    ) -> StaffRefused | Blocked | Confirm:
        if await self._staff(session, user):
            return StaffRefused()
        requests = (
            await repo.requests_of(session, user.id)
            if lock
            else await self._requests(session, user.id)
        )
        started = [r.tracking_code for r in requests if r.status in repo.WORK_STARTED]
        if started:
            return Blocked(started)
        return Confirm(user.id, sum(1 for r in requests if r.status in repo.PENDING))

    async def _requests(self, session: AsyncSession, user_id: int) -> Sequence[ServiceRequest]:
        stmt = select(ServiceRequest).where(ServiceRequest.user_id == user_id)
        return (await session.scalars(stmt)).all()

    async def erase_person(
        self,
        session: AsyncSession,
        user: User,
        expected: Confirm,
        now: datetime,
    ) -> Erased | Blocked | Changed | Nothing | StaffRefused:
        """Delete what we store about the person. `expected` is the confirm screen they saw:
        a button made for an account already deleted, or a changed number of pending
        requests, changes nothing."""
        if expected.user_id != user.id:
            await session.commit()
            return Nothing()
        locked = await session.get(User, user.id, with_for_update=True, populate_existing=True)
        if locked is None or locked.status == "deleted":
            await session.commit()
            return Nothing()
        check = await self._check(session, locked, lock=True)
        if not isinstance(check, Confirm):
            await session.commit()
            return check
        if check.pending != expected.pending:
            await session.commit()
            return Changed(check)
        if not await repo.record_erasure(session, "user", user.id, "person"):
            await session.commit()
            return Nothing()
        keys: list[str] = []
        cancelled = 0
        for request in await repo.requests_of(session, user.id):
            if request.status in repo.PENDING:
                cancelled += await self._customer_cases.cancel_locked(session, request, now)
            if request.erased_at is None:
                keys += await repo.erase_request_content(session, request.id)
                await repo.record_erasure(session, "request", request.id, "person")
        for ticket in await repo.tickets_of(session, user.id):
            if ticket.status == "draft":
                keys += await repo.delete_draft_ticket(session, ticket.id)
            elif ticket.erased_at is None:
                await repo.close_ticket(session, ticket.id)
                keys += await repo.erase_ticket_content(session, ticket.id)
            await repo.record_erasure(session, "ticket", ticket.id, "person")
        for draft_id in await repo.drafts_of(session, user.id):
            keys += await repo.delete_form_draft(session, draft_id)
            await repo.record_erasure(session, "draft", draft_id, "person")
        await repo.erase_user_rows(session, user.id)
        await session.commit()
        await self._remove_files(keys)
        log_event(logger, "privacy.person_erased", user_id=user.id, cancelled=cancelled)
        return Erased(cancelled)

    # Retention

    def _before(self, now: datetime, days: int | None) -> datetime | None:
        return None if days is None else now - timedelta(days=days)

    async def sweep(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        now: datetime,
        *,
        dry_run: bool = False,
    ) -> SweepCounts:
        """One run of the automatic clean-up. Each item is erased in its own transaction,
        re-checked under lock. dry_run counts what would go and changes nothing."""
        counts = SweepCounts()
        run_id = None
        if not dry_run:
            async with sessionmaker() as session:
                run_id = await repo.start_run(session, now)
                await session.commit()
        drafts_before = self._before(now, self.policy.draft_days)
        finished_before = self._before(now, self.policy.finished_days)
        tickets_before = self._before(now, self.policy.ticket_days)
        async with sessionmaker() as session:
            if drafts_before is not None:
                for draft_id in await repo.stale_drafts(session, drafts_before):
                    counts.drafts += await self._erase_draft(
                        session, draft_id, drafts_before, counts, dry_run=dry_run
                    )
                for ticket_id in await repo.stale_draft_tickets(session, drafts_before):
                    counts.drafts += await self._erase_ticket(
                        session, ticket_id, drafts_before, counts, dry_run=dry_run, draft=True
                    )
                for input_id in await repo.stale_inputs(session, drafts_before):
                    if dry_run:
                        counts.inputs += 1
                        continue
                    counts.inputs += await repo.delete_input(session, input_id, drafts_before)
                    await session.commit()
            if finished_before is not None:
                for request_id in await repo.finished_requests(session, finished_before):
                    counts.requests += await self._erase_request(
                        session, request_id, finished_before, counts, dry_run=dry_run
                    )
            if tickets_before is not None:
                for ticket_id in await repo.closed_tickets(session, tickets_before):
                    counts.tickets += await self._erase_ticket(
                        session, ticket_id, tickets_before, counts, dry_run=dry_run, draft=False
                    )
            await session.commit()
            counts.files += await self._sweep_files(session, now, dry_run=dry_run)
            if run_id is not None:
                await repo.finish_run(
                    session,
                    run_id,
                    drafts=counts.drafts,
                    requests=counts.requests,
                    tickets=counts.tickets,
                    inputs=counts.inputs,
                    files=counts.files,
                )
                await session.commit()
        if not dry_run:
            await self._remove_files(counts.keys)
        log_event(
            logger,
            "retention.dry_run" if dry_run else "retention.run",
            drafts=counts.drafts,
            requests=counts.requests,
            tickets=counts.tickets,
            inputs=counts.inputs,
            files=counts.files,
        )
        return counts

    async def _erase_draft(
        self,
        session: AsyncSession,
        draft_id: int,
        before: datetime,
        counts: SweepCounts,
        *,
        dry_run: bool,
    ) -> int:
        draft = await repo.lock_draft(session, draft_id)
        due = draft is not None and draft.updated_at < before
        if not due or dry_run:
            await session.rollback()
            return int(due)
        counts.keys += await repo.delete_form_draft(session, draft_id)
        await repo.record_erasure(session, "draft", draft_id, "retention")
        await session.commit()
        return 1

    async def _erase_request(
        self,
        session: AsyncSession,
        request_id: int,
        before: datetime,
        counts: SweepCounts,
        *,
        dry_run: bool,
    ) -> int:
        request = await repo.lock_request(session, request_id)
        due = (
            request is not None
            and request.status in repo.FINISHED
            and request.erased_at is None
            and request.updated_at < before
        )
        if not due or dry_run:
            await session.rollback()
            return int(due)
        counts.keys += await repo.erase_request_content(session, request_id)
        await repo.record_erasure(session, "request", request_id, "retention")
        await session.commit()
        return 1

    async def _erase_ticket(
        self,
        session: AsyncSession,
        ticket_id: int,
        before: datetime,
        counts: SweepCounts,
        *,
        dry_run: bool,
        draft: bool,
    ) -> int:
        ticket = await repo.lock_ticket(session, ticket_id)
        if ticket is None:
            due = False
        elif draft:
            due = await repo.draft_ticket_stale(session, ticket_id, before)
        else:
            due = (
                ticket.status == "closed"
                and ticket.erased_at is None
                and ticket.closed_at is not None
                and ticket.closed_at < before
            )
        if not due or dry_run:
            await session.rollback()
            return int(due)
        if draft:
            counts.keys += await repo.delete_draft_ticket(session, ticket_id)
        else:
            counts.keys += await repo.erase_ticket_content(session, ticket_id)
        await repo.record_erasure(session, "ticket", ticket_id, "retention")
        await session.commit()
        return 1

    async def _sweep_files(self, session: AsyncSession, now: datetime, *, dry_run: bool) -> int:
        """Files nobody can reach: prepared but never sent on a finished request, left
        behind by an erasure that crashed, or on disk without a row."""
        before = now - ORPHAN_AGE
        removed = 0
        if dry_run:
            stale = await repo.abandoned_pending_files(session, before)
            await session.rollback()
        else:
            stale = await repo.abandoned_pending_files(session, before)
            await session.commit()
        removed += len(stale)
        if not dry_run:
            await self._remove_files(stale)
        known = await repo.known_keys(session)
        deleted = await repo.deleted_keys(session)
        await session.commit()
        cutoff = before.timestamp()
        for name, modified in await asyncio.to_thread(self._storage.entries):
            key = name.removesuffix(".tmp")
            # A deleted row's file goes at once; a file without a row only once it is old
            # enough not to be an upload whose row is still being written.
            orphan = key not in known and (key in deleted or modified < cutoff)
            if not orphan:
                continue
            removed += 1
            if not dry_run:
                try:
                    await asyncio.to_thread(self._storage.delete_entry, name)
                except OSError:
                    log_event(logger, "retention.file_delete_failed", level=logging.ERROR)
        return removed

    async def sweep_due(self, session: AsyncSession, now: datetime) -> bool:
        last = await repo.last_run_started(session)
        await session.commit()
        return last is None or now - last >= RUN_INTERVAL

    # The OWNER's panel and the access log

    async def panel(self, session: AsyncSession, member: StaffMember) -> PanelView | None:
        if not staff_service.is_owner(member):
            await session.commit()
            return None
        last_copy = await repo.last_offline_copy(session, sent_only=True)
        view = PanelView(
            policy=self.policy,
            last_run=await repo.last_run(session),
            totals=await repo.run_totals(session),
            people=await repo.people_erased(session),
            offline_configured=self.offline_password is not None,
            offline_last=None
            if last_copy is None
            else (last_copy.created_at, last_copy.open_count),
        )
        await session.commit()
        return view

    async def access_log(
        self, session: AsyncSession, member: StaffMember, request_id: int | None = None
    ) -> list[repo.AccessRow] | None:
        """The latest views, for the OWNER only. None for anyone else."""
        if not staff_service.is_owner(member):
            await session.commit()
            log_event(logger, "access_log.denied", staff_id=member.id)
            return None
        rows = await repo.recent_access(session, ACCESS_LIMIT, request_id)
        await session.commit()
        return rows

    # Offline copy

    async def open_cases(
        self, session: AsyncSession, reader: StaffMember | Literal["bot", "server"]
    ) -> list[OfflineRow] | None:
        """Every open request with the minimum needed to reach the person in an outage. Only
        an active OWNER reads it, or the worker ("bot") and the server command ("server") that
        make the copy for the OWNERs. None, logged as a refused view, for anyone else."""
        if isinstance(reader, StaffMember) and not (reader.role == "OWNER" and reader.is_active):
            await repo.add_access(
                session,
                actor="staff",
                staff_id=reader.id,
                target_type="offline_copy",
                target_id=None,
                result="denied",
            )
            await session.commit()
            log_event(logger, "offline_copy.denied", staff_id=reader.id)
            return None
        cases = await repo.open_cases(session)
        phones = await repo.phones(session, [c.id for c in cases])
        rows = [
            OfflineRow(
                code=c.code,
                service=c.service,
                status=c.status,
                submitted_at=c.submitted_at,
                updated_at=c.updated_at,
                lawyer=c.lawyer,
                phone=None
                if c.id not in phones
                else self._cipher.decrypt_text(phones[c.id], phone_context(c.id)),
            )
            for c in cases
        ]
        await session.commit()
        return rows

    async def record_offline_copy(
        self,
        session: AsyncSession,
        *,
        trigger: str,
        staff_id: int | None,
        open_count: int,
        digest: str,
        sent: bool,
    ) -> None:
        copy_id = await repo.add_offline_copy(
            session,
            trigger=trigger,
            staff_id=staff_id,
            open_count=open_count,
            content_sha256=digest,
            status="sent" if sent else "failed",
        )
        actor = {"owner": "staff", "daily": "bot", "server": "server"}[trigger]
        await repo.add_access(
            session,
            actor=actor,
            staff_id=staff_id if actor == "staff" else None,
            target_type="offline_copy",
            target_id=copy_id,
        )
        await session.commit()
        log_event(logger, "offline_copy.made", trigger=trigger, sent=sent, count=open_count)

    async def daily_copy_due(self, session: AsyncSession, digest: str, now: datetime) -> bool:
        """Send when the list changed since the last copy that arrived, at most once a day
        while the last one arrived; a failed day is tried again the next hour."""
        last = await repo.last_offline_copy(session, sent_only=True)
        await session.commit()
        if last is None:
            return True
        return last.content_sha256 != digest and now - last.created_at >= RUN_INTERVAL

    async def case_code(
        self, session: AsyncSession, member: StaffMember, request_id: int
    ) -> str | None:
        """The tracking code for «دسترسی‌ها به این پرونده»; OWNER only."""
        request = (
            await session.get(ServiceRequest, request_id)
            if staff_service.is_owner(member)
            else None
        )
        await session.commit()
        return None if request is None else request.tracking_code

    async def owner_chats(self, session: AsyncSession) -> list[tuple[int, int]]:
        chats = await repo.active_owner_chats(session)
        await session.commit()
        return chats
