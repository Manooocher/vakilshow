"""What a notification says, read from the database when it is sent.

The outbox row holds only ids. Rendering at send time means a notification never carries a
copy of case text in the outbox, and it shows the state of the case as it is then.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Cipher
from app.models import Notification
from app.repositories import cases as repo
from app.repositories import staff as staff_repo
from app.services.cases import question_context, scope_context

CUSTOMER_TEMPLATES = ("info_requested", "quote_offer", "quote_expired", "request_rejected")
STAFF_TEMPLATES = (
    "new_request",
    "info_answered",
    "quote_accepted",
    "quote_declined",
    "quote_expired_staff",
)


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
            question=cipher.decrypt_text(info.question_enc, question_context(request.id)),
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
            scope=cipher.decrypt_text(offer.scope_enc, scope_context(request.id)),
            expires_at=offer.expires_at,
        )
    request = await repo.get(session, int(params.get("request_id", 0)))
    if request is None or template not in (*CUSTOMER_TEMPLATES, *STAFF_TEMPLATES):
        return None
    reason = ""
    if template == "request_rejected":
        reason = await repo.last_reason(session, request.id) or ""
    return Content(template, request_id=request.id, code=request.tracking_code, reason=reason)
