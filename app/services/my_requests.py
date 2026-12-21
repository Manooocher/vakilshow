"""«درخواست‌های من»: a person sees only their own requests (AC-13)."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import LegalService, ServiceRequest
from app.repositories import cases as cases_repo
from app.repositories import requests as repo

# The customer may cancel until an offer is accepted (docs/ux/flows.md, برش ۴, م۱۶).
CANCELLABLE = (
    "pending_review",
    "needs_information",
    "awaiting_customer_acceptance",
    "quote_expired",
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RequestDetail:
    request: ServiceRequest
    service: LegalService
    documents: int
    open_question: int | None = None
    open_quote: int | None = None
    can_cancel: bool = False
    has_result: bool = False
    stop_reason: str | None = None


async def list_for(session: AsyncSession, user_id: int) -> Sequence[ServiceRequest]:
    return await repo.list_owned(session, user_id)


async def detail(session: AsyncSession, user_id: int, request_id: int) -> RequestDetail | None:
    """None both when the request does not exist and when it is someone else's, so the
    answer reveals nothing about other people's ids."""
    found = await repo.get_owned(session, user_id, request_id)
    if found is None:
        log_event(logger, "request.access_denied", user_id=user_id, request_id=request_id)
        return None
    request, service = found
    info = await cases_repo.latest_question(session, request.id)
    offer = await cases_repo.latest_quote(session, request.id)
    return RequestDetail(
        request,
        service,
        await repo.count_attachments(session, request.id),
        open_question=info.id
        if info is not None and info.status == "open" and request.status == "needs_information"
        else None,
        open_quote=offer.id
        if offer is not None
        and offer.status == "sent"
        and request.status == "awaiting_customer_acceptance"
        else None,
        can_cancel=request.status in CANCELLABLE,
        has_result=request.status in ("delivered", "closed") and request.erased_at is None,
        stop_reason=await cases_repo.last_reason(session, request.id)
        if request.status == "cancelled_by_office"
        else None,
    )
