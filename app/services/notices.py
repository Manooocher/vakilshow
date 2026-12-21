"""What a notification says, read from the database when it is sent.

The outbox row holds only ids. Rendering at send time means a notification never carries a
copy of case text in the outbox, and it shows the state of the case as it is then.
"""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.models import Notification, User
from app.persian import tehran_today
from app.repositories import backups as backups_repo
from app.repositories import cases as repo
from app.repositories import staff as staff_repo
from app.repositories import support as support_repo
from app.services.cases import note_context, question_context, scope_context
from app.services.support import body_context

CUSTOMER_TEMPLATES = (
    "info_requested",
    "quote_offer",
    "quote_expired",
    "request_rejected",
    "agreement_recorded",
    "payment_recorded",
    "result_delivered",
    "request_closed",
    "office_stopped",
)
# Staff notices about a request: sent to the service's lawyer, else the OWNER.
STAFF_TEMPLATES = (
    "new_request",
    "info_answered",
    "quote_accepted",
    "quote_declined",
    "quote_expired_staff",
    "request_cancelled_staff",
)
# Staff notices about a ticket: sent to whoever may see it (app.services.support).
TICKET_STAFF_TEMPLATES = ("ticket_new", "ticket_customer_replied", "ticket_referred")
TICKET_CUSTOMER_TEMPLATES = ("support_reply", "support_closed")
OWNER_TEMPLATES = ("licence_expiring", "bot_was_down", "backup_failed", "backup_stale")
# Notices only the current OWNER may receive.
FOR_THE_OWNER = (*OWNER_TEMPLATES, "staff_joined")


@dataclass(frozen=True)
class Content:
    template: str
    request_id: int = 0
    code: str = ""
    info_id: int = 0
    question: str = ""
    quote_id: int = 0
    amount: int = 0
    scope: str = ""
    expires_at: datetime | None = None
    reason: str = ""
    role: str = ""
    staff_id: int = 0
    note: str = ""
    files: int = 0
    payment_first: bool = False
    ticket_id: int = 0
    text: str = ""
    name: str = ""
    day: date | None = None
    days: int = 0
    since: datetime | None = None
    until: datetime | None = None
    # Backups: the last good one (since, size, records, files) and the alert's hours.
    size: int = 0
    records: int = 0
    hours: int = 0


async def obsolete(session: AsyncSession, notification: Notification) -> bool:
    """An offer or a question that was withdrawn before the worker sent its notice (the
    person cancelled the request): sending it would invite an answer that cannot be given
    (verifier slice 4, F-2)."""
    params = notification.params
    recipient = await session.get(User, notification.recipient_user_id)
    if recipient is None or recipient.status == "deleted":
        return True  # the person deleted their data (slice 5)
    if notification.request_id is not None:
        request = await repo.get(session, notification.request_id)
        # Messages to the person about an erased request; staff still hear of it.
        if (
            request is not None
            and request.erased_at is not None
            and request.user_id == notification.recipient_user_id
        ):
            return True
    if notification.template_key == "support_reply":
        message = await support_repo.message(session, int(params.get("message_id", 0)))
        return message is not None and message.body_enc is None
    if notification.template_key == "quote_offer":
        offer = await repo.quote(session, int(params.get("quote_id", 0)))
        return offer is not None and offer.status != "sent"
    if notification.template_key in FOR_THE_OWNER:
        owner = await staff_repo.active_owner(session)
        if owner is None or owner.user_id != notification.recipient_user_id:
            return True  # no OWNER to tell (the worker retargets to the current one first)
    if notification.template_key == "backup_stale":
        # A backup succeeded after the warning was queued.
        last = await backups_repo.latest_ok(session)
        return (0 if last is None else last.id) != int(params.get("run_id", 0))
    if notification.template_key == "info_requested":
        info = await repo.question(session, int(params.get("info_id", 0)))
        return info is not None and info.status != "open"
    return False


async def content(
    session: AsyncSession, cipher: Cipher, notification: Notification
) -> Content | None:
    """None if what the notification refers to no longer exists."""
    template = notification.template_key
    params = notification.params
    if template == "staff_joined":
        member = await staff_repo.get(session, int(params.get("staff_id", 0)))
        if member is None:
            return None
        return Content(template, role=member.role, staff_id=member.id)
    if template == "info_requested":
        info = await repo.question(session, int(params.get("info_id", 0)))
        request = None if info is None else await repo.get(session, info.request_id)
        if info is None or request is None:
            return None
        return Content(
            template,
            request_id=request.id,
            code=request.tracking_code,
            info_id=info.id,
            question=cipher.erasable_text(info.question_enc, question_context(request.id)),
        )
    if template == "quote_offer":
        offer = await repo.quote(session, int(params.get("quote_id", 0)))
        request = None if offer is None else await repo.get(session, offer.request_id)
        if offer is None or request is None:
            return None
        return Content(
            template,
            request_id=request.id,
            code=request.tracking_code,
            quote_id=offer.id,
            amount=offer.amount,
            scope=cipher.erasable_text(offer.scope_enc, scope_context(request.id)),
            expires_at=offer.expires_at,
        )
    if template in (*TICKET_STAFF_TEMPLATES, *TICKET_CUSTOMER_TEMPLATES):
        return await _ticket_content(session, cipher, template, params)
    if template in OWNER_TEMPLATES:
        return await _owner_content(session, template, params, notification.created_at)
    request = await repo.get(session, int(params.get("request_id", 0)))
    if request is None or template not in (*CUSTOMER_TEMPLATES, *STAFF_TEMPLATES):
        return None
    content = Content(template, request_id=request.id, code=request.tracking_code)
    if template in ("request_rejected", "office_stopped"):
        content = replace(content, reason=await repo.last_reason(session, request.id) or "")
    if template == "agreement_recorded":
        signed = await repo.agreement(session, request.id)
        if signed is None:
            return None
        content = replace(content, payment_first=signed.payment_first)
    if template == "result_delivered":
        delivery = await repo.delivery(session, request.id)
        if delivery is None or delivery.delivered_at is None or delivery.note_enc is None:
            return None
        content = replace(
            content,
            note=cipher.decrypt_text(delivery.note_enc, note_context(request.id)),
            files=len(await repo.delivery_files(session, delivery.id)),
        )
    return content


async def _ticket_content(
    session: AsyncSession, cipher: Cipher, template: str, params: dict[str, int]
) -> Content | None:
    text = ""
    if template == "support_reply":
        message = await support_repo.message(session, int(params.get("message_id", 0)))
        if message is None:
            return None
        ticket_id = message.ticket_id
        text = cipher.erasable_text(message.body_enc, body_context(ticket_id))
    else:
        ticket_id = int(params.get("ticket_id", 0))
    ticket = await support_repo.get(session, ticket_id)
    if ticket is None:
        return None
    return Content(template, code=ticket.ticket_code, ticket_id=ticket.id, text=text)


async def _owner_content(
    session: AsyncSession, template: str, params: dict[str, int], created_at: datetime
) -> Content | None:
    if template in ("backup_failed", "backup_stale"):
        return await _backup_content(session, template, params)
    if template == "bot_was_down":
        return Content(
            template,
            since=datetime.fromtimestamp(params.get("since", 0), UTC),
            until=datetime.fromtimestamp(params.get("until", 0), UTC),
        )
    licence = await staff_repo.licence(session, int(params.get("licence_id", 0)), lock=False)
    if licence is None or licence.status != "verified":
        return None  # renewed or revoked meanwhile: nothing to remind
    provider = await staff_repo.provider(session, licence.provider_id)
    if provider is None:
        return None
    return Content(
        template,
        name=provider.display_name,
        day=licence.valid_until,
        days=(licence.valid_until - tehran_today(created_at)).days,
    )


async def _backup_content(
    session: AsyncSession, template: str, params: dict[str, int]
) -> Content | None:
    last = await backups_repo.latest_ok(session)
    good = Content(
        template,
        since=None if last is None else last.finished_at,
        size=0 if last is None else last.size_bytes or 0,
        records=0 if last is None else last.records or 0,
        files=0 if last is None else last.files or 0,
    )
    if template == "backup_stale":
        if (0 if last is None else last.id) != int(params.get("run_id", 0)):
            return None  # a backup succeeded since: nothing to warn about
        return replace(good, hours=int(params.get("hours", 0)))
    failed = await backups_repo.run(session, int(params.get("run_id", 0)))
    if failed is None or failed.status != "failed":
        return None
    return replace(good, until=failed.finished_at, reason=failed.reason or "other")
